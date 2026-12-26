"""
claims/services.py  -  the business rules of claims and handovers.
PHP: app/services/claims.php, app/services/handovers.php, and the rules inside controllers/claims.php

HOW THESE FUNCTIONS WORK (explain this in your viva):
  * `with transaction.atomic():`  = "all or nothing". If any line inside raises an error, every database
    change made inside the block is undone (rolled back).
  * `select_for_update()`  = locks the row, so two custodians cannot approve two claims at the same moment.
    (SQLite ignores the lock because it only allows one writer at a time; MySQL really locks the row.)
  * `raise ActionError("text")`  = "a rule was broken". The view catches it and shows the text in red.
"""
from datetime import datetime, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Count, Min, Q
from django.utils import timezone

from accounts.models import User
from core.utils import ActionError, notify
from items.models import Item

from .models import Claim, Handover, PrivateEvidence

STALE = "This claim is out of date. Another decision was already made, so reload the page."


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _lock_item(item_id):
    return Item.objects.select_for_update().filter(pk=item_id).first()


def _lock_claim(claim_id):
    return Claim.objects.select_for_update().filter(pk=claim_id).first()


def _item_id_of(claim_id):
    """Plain read, used BEFORE a transaction starts. Raises 'Claim not found.' if there is no such claim."""
    item_id = Claim.objects.filter(pk=claim_id).values_list("item_id", flat=True).first()
    if item_id is None:
        raise ActionError("Claim not found.")
    return item_id


def staff_user_ids():
    """Active custodians and admins (they are notified about new claims)."""
    return list(User.objects.filter(role__in=["custodian", "admin"],
                                    account_status="active").values_list("pk", flat=True))


def item_reopen_if_idle(item_id):
    """claim_pending -> open when the last live claim is gone. Call inside the transaction, after locking the item."""
    if not Claim.objects.filter(item_id=item_id, claim_status__in=Claim.LIVE_STATUSES).exists():
        Item.objects.filter(pk=item_id, item_status="claim_pending").update(item_status="open")


# ---------------------------------------------------------------------------
# Who may claim?
# ---------------------------------------------------------------------------
def claim_eligibility(user, item):
    """Why this user may NOT claim this item (a text), or None if they may."""
    if not user.can_act():
        return "Your account is suspended, so you cannot claim items."
    if user.role != "student":
        return "Staff accounts review claims and cannot submit them."
    if item.report_type != "found":
        return "Only found items can be claimed. If you found a lost item, message the poster instead."
    if item.item_status not in Item.PUBLIC_STATUSES:
        return "This item is no longer open for claims."
    if item.reporter_id == user.pk:
        return "You cannot claim your own listing."
    if Claim.objects.filter(item=item, claimant=user).exists():
        return "You already submitted a claim for this item."
    return None


# ---------------------------------------------------------------------------
# Submit a claim
# ---------------------------------------------------------------------------
@transaction.atomic
def claim_create(item_id, claimant, details, proof_file, proof_description):
    """Saves the claim, its proof and the notifications in one transaction. Returns the new Claim."""
    item = _lock_item(item_id)
    if item is None or item.report_type != "found" or item.item_status not in Item.PUBLIC_STATUSES:
        raise ActionError("This item is not open for claims.")
    if item.reporter_id == claimant.pk:
        raise ActionError("You cannot claim your own listing.")

    try:
        with transaction.atomic():   # the unique rule (one claim per user per item) is the final guard
            claim = Claim.objects.create(item=item, claimant=claimant, ownership_details=details)
    except IntegrityError:
        raise ActionError("You have already submitted a claim for this item.")

    if proof_file:
        PrivateEvidence.objects.create(item=item, claim=claim, evidence_type="claim_proof", submitted_by=claimant,
                                       private_description=proof_description, file_reference=proof_file)

    if item.item_status == "open":
        if Item.objects.filter(pk=item.pk, item_status="open").update(item_status="claim_pending") != 1:
            raise ActionError("Item status changed unexpectedly.")


    notify(item.reporter_id, "claim_submitted", item, f'Someone submitted a claim on your found item "{item.title}".')
    for staff_id in staff_user_ids():
        if staff_id != claimant.pk and staff_id != item.reporter_id:
            notify(staff_id, "claim_submitted", item, f'New claim to review for "{item.title}".')
    return claim


# ---------------------------------------------------------------------------
# Withdraw
# ---------------------------------------------------------------------------
def claim_withdraw(claim_id, user):
    item_id = _item_id_of(claim_id)
    with transaction.atomic():
        _lock_item(item_id)                       # item first, then claim (always the same order)
        claim = _lock_claim(claim_id)
        if claim is None or claim.claimant_id != user.pk:
            raise ActionError("Claim not found.")

        changed = Claim.objects.filter(pk=claim_id, claimant=user, claim_status__in=Claim.ACTIVE_STATUSES
                                       ).update(claim_status="withdrawn")
        if changed != 1:
            raise ActionError("This claim can no longer be withdrawn.")

        item_reopen_if_idle(item_id)
    return "Your claim was withdrawn."


# ---------------------------------------------------------------------------
# Review: approve / reject
# ---------------------------------------------------------------------------
def _clean_reason(reason):
    reason = (reason or "").strip()
    if not 3 <= len(reason) <= 1000:
        raise ActionError("Write a reason of 3 to 1000 characters.")
    return reason


def _load_reviewer(reviewer_id):
    """Re-reads the reviewer from the database: must be an active custodian or admin."""
    reviewer = User.objects.filter(pk=reviewer_id).first()
    if reviewer is None or not reviewer.is_staff_role or not reviewer.can_act():
        raise ActionError("Only active custodians and admins can review claims.")
    return reviewer


def _review_guard(reviewer, item, claim, item_id):
    """Checks shared by approve and reject. Runs AFTER the item and claim are locked."""
    if (item is None or claim is None or claim.item_id != item_id or item.report_type != "found"
            or item.item_status not in Item.PUBLIC_STATUSES
            or claim.claim_status not in Claim.ACTIVE_STATUSES):
        raise ActionError(STALE)
    if item.reporter_id == reviewer.pk:
        raise ActionError("You posted this item, so you cannot review its claims.")
    if claim.claimant_id == reviewer.pk:
        raise ActionError("You cannot review your own claim.")


def claim_reject(claim_id, reviewer_id, reason):
    reason = _clean_reason(reason)
    reviewer = _load_reviewer(reviewer_id)
    item_id = _item_id_of(claim_id)

    with transaction.atomic():
        item = _lock_item(item_id)
        claim = _lock_claim(claim_id)
        _review_guard(reviewer, item, claim, item_id)

        changed = Claim.objects.filter(pk=claim_id, claim_status__in=Claim.ACTIVE_STATUSES).update(
            claim_status="rejected", reviewed_by=reviewer, review_reason=reason, reviewed_at=timezone.now())
        if changed != 1:
            raise ActionError(STALE)

        notify(claim.claimant_id, "claim_rejected", item,
               f'Your claim on "{item.title}" was rejected. Open the claim to read the reason.')
        item_reopen_if_idle(item_id)
    return "Claim rejected."


def claim_approve(claim_id, reviewer_id, reason, high_value):
    """
    Approves ONE claim. The numbered comments are the steps from the project documentation.
    Two reviewers acting at the same time cannot both succeed: the second one waits at the item lock,
    then finds that the claim has already changed.
    """
    reason = _clean_reason(reason)
    reviewer = _load_reviewer(reviewer_id)
    item_id = _item_id_of(claim_id)

    with transaction.atomic():                                   # 1. begin
        item = _lock_item(item_id)                               # 1. lock the item
        claim = _lock_claim(claim_id)
        _review_guard(reviewer, item, claim, item_id)            # 2. found item, open/claim_pending, reviewer is
                                                                 #    neither the claimant nor the poster
        others = list(Claim.objects.select_for_update()
                      .filter(item_id=item_id, claim_status__in=Claim.ACTIVE_STATUSES).exclude(pk=claim_id))

        changed = Claim.objects.filter(pk=claim_id, claim_status__in=Claim.ACTIVE_STATUSES).update(   # 3. approve
            claim_status="approved", reviewed_by=reviewer, review_reason=reason, reviewed_at=timezone.now())
        if changed != 1:                                         # 3. exactly one row must change
            raise ActionError(STALE)

        for other in others:                                     # 4. reject every other active claim
            Claim.objects.filter(pk=other.pk).update(
                claim_status="rejected",
                reviewed_by=None if other.claimant_id == reviewer.pk else reviewer,
                review_reason="another claim approved", reviewed_at=timezone.now())

        changed = Item.objects.filter(pk=item_id, item_status__in=Item.PUBLIC_STATUSES).update(    # 5. item status
            item_status="ready_for_handover", is_high_value=bool(high_value))
        if changed != 1:
            raise ActionError(STALE)

        notify(claim.claimant_id, "claim_approved", item,
               f'Your claim on "{item.title}" was approved. A custodian will arrange the handover.')
        for other in others:
            notify(other.claimant_id, "claim_rejected", item,
                   f'Your claim on "{item.title}" was rejected because another claim was approved.')
    return "Claim approved. The other claims on this item were rejected."          # 5. commit (end of block)


# ---------------------------------------------------------------------------
# Review queue and handover list
# ---------------------------------------------------------------------------
def review_queue(reviewer):
    """Found items with claims waiting for a decision, oldest waiting first. The reviewer's own items are left out."""
    waiting = Q(claims__claim_status__in=Claim.ACTIVE_STATUSES)
    return (Item.objects.filter(report_type="found").exclude(reporter=reviewer)
            .annotate(active_claims=Count("claims", filter=waiting), oldest=Min("claims__created_at", filter=waiting))
            .filter(active_claims__gt=0).order_by("oldest")[:100])


def handovers_dashboard(staff):
    """Approved claims whose item is waiting for pickup. Unscheduled ones first."""
    claims = list(Claim.objects.filter(claim_status="approved", item__item_status="ready_for_handover")
                  .exclude(item__reporter=staff).exclude(claimant=staff)
                  .select_related("item", "claimant", "handover"))
    counts = dict(Claim.objects.filter(item_id__in=[c.item_id for c in claims])
                  .values("item_id").annotate(n=Count("id")).values_list("item_id", "n"))

    rows = []
    for claim in claims:
        handover = Handover.objects.filter(claim=claim).first()
        rows.append({"claim": claim, "item": claim.item, "handover": handover,
                     "claims_filed": counts.get(claim.item_id, 1)})

    far_future = timezone.now() + timedelta(days=36500)
    # unscheduled first, then by scheduled time, then by decision time
    rows.sort(key=lambda r: (r["handover"] is not None,
                             r["handover"].scheduled_at if r["handover"] else far_future,
                             r["claim"].reviewed_at or far_future))
    return rows[:100]


# ---------------------------------------------------------------------------
# Handovers: schedule, complete, revoke
# ---------------------------------------------------------------------------
def handover_parse_datetime(raw):
    """'2026-11-10T14:30' (from a datetime-local input) -> an aware datetime, or None if invalid / out of range."""
    try:
        when = timezone.make_aware(datetime.strptime(raw, "%Y-%m-%dT%H:%M"))
    except ValueError:
        return None
    now = timezone.now()
    if when <= now or when > now + timedelta(days=60):
        return None
    return when


def _handover_context(claim_id, actor_id):
    """
    Call this INSIDE `with transaction.atomic():`.
    Re-reads the actor, locks the item then the claim, and checks the rules shared by all handover actions.
    Returns (item, claim).
    """
    actor = User.objects.filter(pk=actor_id).first()
    if actor is None or not actor.is_staff_role or not actor.can_act():
        raise ActionError("Only active custodians and admins can manage handovers.")
    item_id = _item_id_of(claim_id)

    item = _lock_item(item_id)
    claim = _lock_claim(claim_id)
    if (item is None or claim is None or claim.item_id != item_id or item.report_type != "found"
            or item.item_status != "ready_for_handover" or claim.claim_status != "approved"):
        raise ActionError("This claim is not waiting for a handover. "
                          "Another action may already have changed it, so reload the page.")
    if item.reporter_id == actor_id:
        raise ActionError("You posted this item, so another staff member must handle its handover.")
    if claim.claimant_id == actor_id:
        raise ActionError("You cannot manage a handover for your own claim.")
    return item, claim


def _local(moment):
    """A date/time as text in the local time zone: '2026-11-10 14:30'."""
    return timezone.localtime(moment).strftime("%Y-%m-%d %H:%M")


def _lock_handover(claim_id):
    return Handover.objects.select_for_update().filter(claim_id=claim_id).first()


def handover_schedule(claim_id, actor_id, raw_when):
    """Schedule or reschedule the pickup."""
    when = handover_parse_datetime(raw_when)
    if when is None:
        raise ActionError("Choose a date and time in the future, within the next 60 days.")

    with transaction.atomic():
        item, claim = _handover_context(claim_id, actor_id)
        handover = _lock_handover(claim_id)

        if handover is None:
            handover = Handover.objects.create(claim=claim, custodian_id=actor_id, scheduled_at=when)
            message = "Handover scheduled."
        elif handover.handover_status == "scheduled":
            old = handover.scheduled_at
            handover.scheduled_at = when
            handover.custodian_id = actor_id
            handover.save(update_fields=["scheduled_at", "custodian"])
            message = "Handover rescheduled."
        else:
            raise ActionError("This handover is already finished and cannot be changed.")

        notify(claim.claimant_id, "handover_scheduled", item,
               f'Handover for "{item.title}" is set for {_local(when)}. Bring your student ID.')
    return message


def handover_complete(claim_id, actor_id, id_verified, notes):
    notes = (notes or "").strip()
    if not id_verified:
        raise ActionError("Tick the box to confirm you checked the claimant's ID in person.")
    if len(notes) > 255:
        raise ActionError("ID-check notes can be at most 255 characters.")

    with transaction.atomic():
        item, claim = _handover_context(claim_id, actor_id)
        handover = _lock_handover(claim_id)
        if handover is None or handover.handover_status != "scheduled":
            raise ActionError("Schedule the handover before completing it.")

        # High-value or disputed items need written ID-check notes.
        if (item.is_high_value or Claim.objects.filter(item=item).count() > 1) and len(notes) < 5:
            raise ActionError("This item is high value or had several claims, so written ID-check notes "
                              "are required (at least 5 characters).")

        changed = Handover.objects.filter(pk=handover.pk, handover_status="scheduled").update(
            handover_status="completed", completed_at=timezone.now(), notes=notes or None)
        if changed != 1:
            raise ActionError("This handover is out of date. Reload the page.")

        if Item.objects.filter(pk=item.pk, item_status="ready_for_handover").update(item_status="recovered") != 1:
            raise ActionError("This item is out of date. Reload the page.")

        notify(claim.claimant_id, "item_recovered", item, f'"{item.title}" was handed over to you. Case closed.')
        notify(item.reporter_id, "item_recovered", item,
               f'Your found item "{item.title}" was returned to its owner. Thank you!')
    return "Handover completed. The item is marked as recovered."


def handover_revoke(claim_id, actor_id, reason):
    """Takes the approval back (for example a no-show). Any scheduled handover is cancelled and the item reopens."""
    reason = (reason or "").strip()
    if not 3 <= len(reason) <= 1000:
        raise ActionError("Write a reason of 3 to 1000 characters.")

    with transaction.atomic():
        item, claim = _handover_context(claim_id, actor_id)
        handover = _lock_handover(claim_id)
        if handover is not None and handover.handover_status == "scheduled":
            Handover.objects.filter(pk=handover.pk, handover_status="scheduled").update(handover_status="cancelled")

        changed = Claim.objects.filter(pk=claim_id, claim_status="approved").update(
            claim_status="rejected", reviewed_by_id=actor_id, review_reason="Approval revoked: " + reason,
            reviewed_at=timezone.now())
        if changed != 1:
            raise ActionError(STALE)

        if Item.objects.filter(pk=item.pk, item_status="ready_for_handover").update(item_status="open") != 1:
            raise ActionError(STALE)

        notify(claim.claimant_id, "claim_rejected", item,
               f'The approval of your claim on "{item.title}" was withdrawn. Open the claim to read the reason.')
    return "Approval revoked. The item is open again."


# ---------------------------------------------------------------------------
# Private evidence: who may look at it?
# ---------------------------------------------------------------------------
def evidence_user_may_view(user, evidence):
    """The exact viewing rules. Everything that is not allowed here is denied."""
    is_staff = user.is_staff_role and user.can_act()
    is_poster = evidence.item.reporter_id == user.pk
    my_claim = Claim.objects.filter(item_id=evidence.item_id, claimant=user).first()

    if evidence.evidence_type == "item_detail":
        # The finder's hidden detail: the poster, custodians and admins. Never a claimant.
        if my_claim is not None:
            return False
        return is_poster or is_staff

    # Claim proof: its claimant, custodians and admins. Never the poster, never another claimant.
    if is_poster:
        return False
    if my_claim is not None and evidence.claim.claimant_id != user.pk:
        return False
    return evidence.claim.claimant_id == user.pk or is_staff
