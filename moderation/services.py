"""
moderation/services.py  -  reports, removing content, suspending users, roles, categories/locations.
PHP: app/services/reports.php, moderation.php, admin_users.php and models/admin.php, models/report.php
"""
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import User
from claims.models import Claim, Handover
from claims.services import STALE, item_reopen_if_idle
from core.utils import ActionError, notify
from items.models import CampusLocation, Category, Item
from messaging.models import Message

from .models import Report

# "Suspended right now": status is suspended AND (no end date OR end date in the future)
def suspended_now_q():
    return Q(account_status="suspended") & (Q(suspended_until__isnull=True) | Q(suspended_until__gt=timezone.now()))


# ---------------------------------------------------------------------------
# Admin transaction start: lock the active admins and check the actor is one of them
# ---------------------------------------------------------------------------
def lock_admins(actor_id, item_ids=()):
    """Call INSIDE `with transaction.atomic():`. Items are locked first (same order everywhere), then admins."""
    for item_id in item_ids:
        Item.objects.select_for_update().filter(pk=item_id).first()
    admins = list(User.objects.select_for_update()
                  .filter(role="admin", account_status="active")
                  .order_by("pk").values_list("pk", flat=True))
    if actor_id not in admins:
        raise ActionError("Only active admins can do that.")
    return admins


def _is_last_admin(admins, target):
    return target.role == "admin" and target.pk in admins and len(admins) == 1


def _reason(text, maximum=255):
    text = (text or "").strip()
    if not 3 <= len(text) <= maximum:
        raise ActionError(f"Write a reason of 3 to {maximum} characters.")
    return text


# ---------------------------------------------------------------------------
# Reports: user side
# ---------------------------------------------------------------------------
def report_notify_admins(reporter_id, item_id, text):
    for admin_id in User.objects.filter(role="admin",
                                        account_status="active").values_list("pk", flat=True):
        if admin_id != reporter_id:
            notify(admin_id, "report_update", item_id, text)


def report_user_relation_ok(me, target):
    """You may report a user only if you exchanged messages with them or they have a public listing."""
    if Message.objects.filter(Q(sender=me, recipient=target) | Q(sender=target, recipient=me)).exists():
        return True
    return Item.objects.filter(reporter=target, item_status__in=Item.PUBLIC_STATUSES).exists()


def report_live_exists(reporter, reported_user_id, item_id, message_id):
    return Report.objects.filter(reporter=reporter, reported_user_id=reported_user_id, item_id=item_id,
                                 message_id=message_id, report_status__in=["open", "under_review"]).exists()


# ---------------------------------------------------------------------------
# Reports: admin side
# ---------------------------------------------------------------------------
def report_close_in_tx(report_id, actor_id, status, notes, expect=None):
    """
    Moves a report from under_review to resolved/dismissed. Call INSIDE a transaction where the admin
    was already checked (lock_admins). `expect` pins the report to the target we act on, e.g. {'item_id': 5}.
    """
    report = Report.objects.select_for_update().select_related("item", "message").filter(pk=report_id).first()
    if report is None:
        raise ActionError("Report not found.")
    if report.report_status != "under_review":
        raise ActionError("Start the review of this report first, or it was already handled.")
    for field, value in (expect or {}).items():
        if getattr(report, field) != value:
            raise ActionError("That action does not match this report.")
    if report.involves(actor_id):
        raise ActionError("This report is about you, so another admin must handle it.")

    changed = Report.objects.filter(pk=report_id, report_status="under_review").update(
        report_status=status, moderator_id=actor_id, resolution_notes=notes, resolved_at=timezone.now())
    if changed != 1:
        raise ActionError("This report is out of date. Reload the page.")

    notify(report.reporter_id, "report_update", report.item_id,
           f"Your report was {status}. Thank you for helping keep the platform safe.")


def report_start_review(report_id, actor_id):
    with transaction.atomic():
        lock_admins(actor_id)
        report = Report.objects.select_for_update().select_related("item", "message").filter(pk=report_id).first()
        if report is None:
            raise ActionError("Report not found.")
        if report.involves(actor_id):
            raise ActionError("This report is about you, so another admin must handle it.")
        changed = Report.objects.filter(pk=report_id, report_status="open").update(
            report_status="under_review", moderator_id=actor_id)
        if changed != 1:
            raise ActionError("This report was already taken. Reload the page.")
    return "Review started."


def report_finish(report_id, actor_id, status, notes):
    """Dismiss, or resolve without further action."""
    notes = (notes or "").strip()
    if status not in ("resolved", "dismissed"):
        raise ActionError("Invalid decision.")
    if not 3 <= len(notes) <= 1000:
        raise ActionError("Write notes of 3 to 1000 characters.")
    with transaction.atomic():
        lock_admins(actor_id)
        report_close_in_tx(report_id, actor_id, status, notes)
    return f"Report {status}."


# ---------------------------------------------------------------------------
# Remove a listing / a message
# ---------------------------------------------------------------------------
def moderate_remove_item(item_id, actor_id, reason, report_id=None):
    """
    Removes a listing. Live claims are rejected, a scheduled handover is cancelled, everyone affected is
    notified, and (optionally) the report is resolved: all in ONE transaction.
    """
    reason = _reason(reason)
    with transaction.atomic():
        lock_admins(actor_id, [item_id])
        item = Item.objects.select_for_update().filter(pk=item_id).first()
        if item is None:
            raise ActionError("Listing not found.")
        if item.item_status == "removed":
            raise ActionError("This listing is already removed.")

        for claim in Claim.objects.select_for_update().filter(item=item, claim_status__in=Claim.LIVE_STATUSES).order_by("pk"):
            if claim.claim_status == "approved":
                handover = Handover.objects.select_for_update().filter(claim=claim).first()
                if handover is not None and handover.handover_status == "scheduled":
                    Handover.objects.filter(pk=handover.pk).update(handover_status="cancelled")
            Claim.objects.filter(pk=claim.pk).update(
                claim_status="rejected", reviewed_by_id=None if claim.claimant_id == actor_id else actor_id,
                review_reason="listing removed by a moderator", reviewed_at=timezone.now())
            notify(claim.claimant_id, "claim_rejected", item,
                   f'Your claim on "{item.title}" was closed because the listing was removed.')

        old_status = item.item_status
        Item.objects.filter(pk=item_id).update(item_status="removed")
        if item.reporter_id != actor_id:
            notify(item.reporter_id, "report_update", item, f'Your listing "{item.title}" was removed by a moderator.')

        if report_id is not None:
            report_close_in_tx(report_id, actor_id, "resolved", "Listing removed: " + reason, {"item_id": item_id})
    return "Listing removed." + (" The report was resolved." if report_id is not None else "")


def moderate_remove_message(message_id, actor_id, reason, report_id=None):
    reason = _reason(reason)
    item_id = Message.objects.filter(pk=message_id).values_list("item_id", flat=True).first()
    if item_id is None:
        raise ActionError("Message not found.")
    with transaction.atomic():
        lock_admins(actor_id, [item_id])
        message = Message.objects.select_for_update().filter(pk=message_id).first()
        if message is None:
            raise ActionError("Message not found.")
        if Message.objects.filter(pk=message_id, message_status__in=["sent", "read"]).update(message_status="removed") != 1:
            raise ActionError("This message was already removed.")
        if message.sender_id != actor_id:
            notify(message.sender_id, "report_update", message.item_id, "One of your messages was removed by a moderator.")
        if report_id is not None:
            report_close_in_tx(report_id, actor_id, "resolved", "Message removed: " + reason, {"message_id": message_id})
    return "Message removed." + (" The report was resolved." if report_id is not None else "")


# ---------------------------------------------------------------------------
# Users: suspend, reactivate, change role, create custodian
# ---------------------------------------------------------------------------
def admin_suspend_user(target_id, actor_id, reason, days, report_id=None):
    reason = _reason(reason)
    if days not in (0, 7, 30, 90):
        raise ActionError("Choose how long the suspension lasts.")

    # Plain read BEFORE the transaction: which items have this user's pending claims? They are locked first.
    item_ids = sorted(set(Claim.objects.filter(claimant_id=target_id, claim_status__in=Claim.ACTIVE_STATUSES)
                          .values_list("item_id", flat=True)))
    with transaction.atomic():
        admins = lock_admins(actor_id, item_ids)
        target = User.objects.select_for_update().filter(pk=target_id).first()
        if target is None:
            raise ActionError("User not found.")
        if target.account_status != "active":
            raise ActionError("Only active accounts can be suspended. Reactivate first to change an existing suspension.")
        if _is_last_admin(admins, target):
            raise ActionError("The last active admin cannot be suspended.")

        until = None if days == 0 else timezone.now() + timedelta(days=days)
        User.objects.filter(pk=target_id, account_status="active").update(
            account_status="suspended", suspended_until=until, suspension_reason=reason)

        # Withdraw the pending claims. If a new one appeared on an item we did not lock, stop and let the admin retry.
        claims = list(Claim.objects.select_for_update()
                      .filter(claimant_id=target_id, claim_status__in=Claim.ACTIVE_STATUSES).order_by("pk"))
        if any(c.item_id not in item_ids for c in claims):
            raise ActionError("The user filed a new claim just now. Please try again.")
        for claim in claims:
            Claim.objects.filter(pk=claim.pk).update(claim_status="withdrawn")
        for item_id in item_ids:
            item_reopen_if_idle(item_id)

        if report_id is not None:
            report_close_in_tx(report_id, actor_id, "resolved", "User suspended: " + reason, {"reported_user_id": target_id})
    return f"Account suspended. Pending claims withdrawn: {len(claims)}."


def admin_reactivate_user(target_id, actor_id):
    with transaction.atomic():
        lock_admins(actor_id)
        if User.objects.select_for_update().filter(pk=target_id).first() is None:
            raise ActionError("User not found.")
        changed = User.objects.filter(pk=target_id, account_status="suspended").update(
            account_status="active", suspended_until=None, suspension_reason=None)
        if changed != 1:
            raise ActionError("This account is not suspended.")
    return "Account reactivated."


def admin_approve_user(target_id, actor_id):
    """A new registration is waiting. Approving it lets the person log in."""
    with transaction.atomic():
        lock_admins(actor_id)
        changed = User.objects.filter(pk=target_id, account_status="pending").update(account_status="active")
        if changed != 1:
            raise ActionError("This account is not waiting for approval.")
    return "Account approved. The user can log in now."


def admin_reject_user(target_id, actor_id):
    """Rejecting keeps the row (so the email cannot be reused to sneak in) but blocks login."""
    with transaction.atomic():
        lock_admins(actor_id)
        changed = User.objects.filter(pk=target_id, account_status="pending").update(account_status="deactivated")
        if changed != 1:
            raise ActionError("This account is not waiting for approval.")
    return "Registration rejected."


def admin_change_role(target_id, actor_id, new_role):
    if new_role not in ("student", "custodian", "admin"):
        raise ActionError("Choose a valid role.")
    with transaction.atomic():
        admins = lock_admins(actor_id)
        target = User.objects.select_for_update().filter(pk=target_id).first()
        if target is None:
            raise ActionError("User not found.")
        if target.account_status in ("deactivated", "pending"):
            raise ActionError("Only approved accounts can change role.")
        if target.role == new_role:
            raise ActionError("That user already has this role.")
        if new_role != "admin" and _is_last_admin(admins, target):
            raise ActionError("The last active admin cannot be demoted.")
        old = target.role
        if User.objects.filter(pk=target_id, role=old).update(role=new_role) != 1:
            raise ActionError("This account changed while you were working. Reload the page.")
    return f"Role changed to {new_role}."


def admin_create_custodian(actor_id, name, email, password):
    """Returns (message, new_user)."""
    try:
        with transaction.atomic():
            lock_admins(actor_id)
            user = User.objects.create_user(email, name, password, role="custodian")
    except IntegrityError:
        raise ActionError("This email is already registered.")
    return f"Custodian account created for {email}. They can log in now.", user


# ---------------------------------------------------------------------------
# Categories and locations
# ---------------------------------------------------------------------------
LOOKUPS = {"categories": Category, "locations": CampusLocation}


def lookup_add(kind, name):
    try:
        with transaction.atomic():
            LOOKUPS[kind].objects.create(name=name)
    except IntegrityError:
        raise ActionError("That name already exists.")
    return "Added."


def lookup_rename(kind, pk, name):
    row = LOOKUPS[kind].objects.filter(pk=pk).first()
    if row is None:
        raise ActionError("Not found.")
    row.name = name
    try:
        with transaction.atomic():
            row.save(update_fields=["name"])
    except IntegrityError:
        raise ActionError("That name already exists.")
    return "Renamed."


def lookup_set_active(kind, pk, active):
    model = LOOKUPS[kind]
    row = model.objects.filter(pk=pk).first()
    if row is None:
        raise ActionError("Not found.")
    if not active and not model.objects.filter(is_active=True).exclude(pk=pk).exists():
        raise ActionError("At least one must stay active, or nobody could post listings.")
    model.objects.filter(pk=pk).update(is_active=active)
    return "Activated." if active else "Deactivated. Existing listings keep it."
