"""
claims/views.py  -  claim form, my claims, claim page, staff review, private evidence, handovers.
PHP: controllers/claims.php and controllers/handovers.php
"""
import mimetypes
from pathlib import Path

from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core import ui
from core.decorators import login_required_flash, post_only, staff_required, active_required
from core.utils import ActionError, form_token_consume
from django.conf import settings
from items.models import Item

from . import evidence_files, services
from .forms import ClaimForm
from .models import Claim, Handover, PrivateEvidence


# ---------------------------------------------------------------------------
# Submit a claim
# ---------------------------------------------------------------------------
def _claim_page(request, item, form, proof_error=None, status=200):
    context = {"title": "Claim this item", "item": item, "form": form, "proof_error": proof_error}
    return render(request, "claims/form.html", context, status=status)


@active_required
def claim_form(request, item_id):
    user = request.user
    item = Item.objects.select_related("location").filter(pk=item_id).first()
    if item is None or item.item_status not in Item.PUBLIC_STATUSES:
        raise Http404

    if request.method != "POST":
        error = services.claim_eligibility(user, item)
        if error:
            messages.error(request, error)
            return redirect("item_show", pk=item_id)
        return _claim_page(request, item, ClaimForm())

    # ---- POST ----
    if not form_token_consume(request):
        messages.warning(request, 'That form was already submitted or has expired. '
                                  'Check "My claims" to see whether it went through.')
        return redirect("my_claims")

    error = services.claim_eligibility(user, item)
    if error:
        messages.error(request, error)
        return redirect("item_show", pk=item_id)

    form = ClaimForm(request.POST)
    proof = request.FILES.get("proof")
    proof_error = evidence_files.proof_validate(proof) if proof else None

    if not form.is_valid() or proof_error:
        return _claim_page(request, item, form, proof_error, 422)

    stored = None
    try:
        if proof:
            stored = evidence_files.proof_store(proof)
        description = form.cleaned_data["proof_description"] or "Proof file attached by the claimant"
        claim = services.claim_create(item_id, user, form.cleaned_data["ownership_details"], stored, description)
    except ActionError as error:
        if stored:
            evidence_files.proof_delete(stored)
        messages.error(request, str(error))
        return redirect("item_show", pk=item_id)
    except Exception:
        if stored:
            evidence_files.proof_delete(stored)
        raise

    messages.success(request, "Your claim was submitted. A custodian will review it.")
    return redirect("claim_show", pk=claim.pk)


# ---------------------------------------------------------------------------
# My claims, claim page, withdraw
# ---------------------------------------------------------------------------
@login_required_flash
def my_claims(request):
    claims = Claim.objects.filter(claimant=request.user).select_related("item").order_by("-created_at", "-id")[:100]
    return render(request, "claims/mine.html", {"title": "My claims", "claims": claims})


@login_required_flash
def claim_show(request, pk):
    user = request.user
    claim = get_object_or_404(Claim.objects.select_related("item", "claimant"), pk=pk)

    is_owner = claim.claimant_id == user.pk
    is_staff = user.is_staff_role and user.can_act()
    is_poster = claim.item.reporter_id == user.pk

    # The poster never sees claims on their own item, even if they are staff.
    if is_poster or (not is_owner and not is_staff):
        raise Http404

    handover = Handover.objects.filter(claim=claim).first()
    proof = claim.evidence.filter(evidence_type="claim_proof").order_by("id").first()
    context = {
        "title": "Claim details",
        "claim": claim,
        "item": claim.item,
        "is_owner": is_owner,
        "is_staff": is_staff,
        "proof_id": proof.pk if proof else None,
        "can_withdraw": is_owner and claim.claim_status in Claim.ACTIVE_STATUSES,
        "handover": handover,
        "steps": ui.claim_steps(claim.claim_status, handover),
    }
    return render(request, "claims/show.html", context)


@login_required_flash
@post_only
def claim_withdraw(request, pk):
    try:
        messages.success(request, services.claim_withdraw(pk, request.user))
        return redirect("my_claims")
    except ActionError as error:
        messages.error(request, str(error))
        return redirect("claim_show", pk=pk)


# ---------------------------------------------------------------------------
# Staff review
# ---------------------------------------------------------------------------
@staff_required
def review_queue(request):
    return render(request, "review/queue.html",
                  {"title": "Review claims", "items": services.review_queue(request.user)})


@staff_required
def review_item(request, pk):
    user = request.user
    item = Item.objects.select_related("category", "location", "reporter").filter(pk=pk).first()
    if item is None or item.report_type != "found":
        raise Http404
    if item.reporter_id == user.pk:
        messages.error(request, "You posted this item, so another staff member must review its claims.")
        return redirect("review_queue")

    # Opening the page marks pending claims as "under review"
    Claim.objects.filter(item=item, claim_status="pending").update(claim_status="under_review")

    claims = list(Claim.objects.filter(item=item).select_related("claimant").order_by("created_at", "id"))
    proofs = {}
    for ev in PrivateEvidence.objects.filter(claim__in=claims, evidence_type="claim_proof").order_by("-id"):
        proofs[ev.claim_id] = ev.pk                       # the lowest id wins (we loop from the highest)
    for claim in claims:
        claim.proof_id = proofs.get(claim.pk)
        claim.is_active = claim.claim_status in Claim.ACTIVE_STATUSES
        claim.is_mine = claim.claimant_id == user.pk

    detail = PrivateEvidence.objects.filter(item=item, evidence_type="item_detail").order_by("-id").first()
    context = {"title": "Review claims", "item": item, "claims": claims, "detail_id": detail.pk if detail else None}
    return render(request, "review/item.html", context)


def _decide(request, pk, decision):
    item_id = Claim.objects.filter(pk=pk).values_list("item_id", flat=True).first()
    if item_id is None:
        raise Http404
    reason = request.POST.get("reason", "")
    try:
        if decision == "approve":
            text = services.claim_approve(pk, request.user.pk, reason, request.POST.get("high_value") == "1")
        else:
            text = services.claim_reject(pk, request.user.pk, reason)
        messages.success(request, text)
    except ActionError as error:
        messages.error(request, str(error))
    return redirect("review_item", pk=item_id)


@staff_required
@post_only
def claim_approve(request, pk):
    return _decide(request, pk, "approve")


@staff_required
@post_only
def claim_reject(request, pk):
    return _decide(request, pk, "reject")


# ---------------------------------------------------------------------------
# Private evidence (page and file)
# ---------------------------------------------------------------------------
@login_required_flash
def evidence_show(request, pk):
    user = request.user
    ev = PrivateEvidence.objects.select_related("item", "claim").filter(pk=pk).first()
    if ev is None or not services.evidence_user_may_view(user, ev):
        raise Http404                   # same answer for "missing" and "not yours"

    # Write the log BEFORE showing anything. If this fails, nothing is displayed.

    if user.is_staff_role:
        back = (f"/review/items/{ev.item_id}", "Back to claim review")
    elif ev.evidence_type == "claim_proof":
        back = (f"/claims/{ev.claim_id}", "Back to your claim")
    else:
        back = (f"/items/{ev.item_id}/edit", "Back to your listing")

    return render(request, "evidence/show.html",
                  {"title": "Private evidence", "ev": ev, "back_url": back[0], "back_label": back[1]})


@login_required_flash
def evidence_file(request, pk):
    user = request.user
    ev = PrivateEvidence.objects.select_related("item", "claim").filter(pk=pk).first()
    if ev is None or not ev.file_reference or not services.evidence_user_may_view(user, ev):
        raise Http404

    path = evidence_files.evidence_dir() / Path(ev.file_reference).name   # Path(..).name blocks "../" tricks
    if not path.is_file():
        raise Http404
    mime = mimetypes.guess_type(path.name)[0]
    if mime not in ("image/jpeg", "image/png", "image/webp", "application/pdf"):
        raise Http404


    response = FileResponse(open(path, "rb"), content_type=mime)
    disposition = "attachment" if mime == "application/pdf" else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="evidence-{pk}{path.suffix}"'
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response["Cache-Control"] = "private, no-store"
    return response


# ---------------------------------------------------------------------------
# Custodian dashboard and handovers
# ---------------------------------------------------------------------------
@staff_required
def custodian_dashboard(request):
    user = request.user
    context = {"title": "Custodian dashboard", "queue": services.review_queue(user),
               "handovers": services.handovers_dashboard(user)}
    return render(request, "custodian/dashboard.html", context)


@staff_required
def handover_page(request, pk):
    user = request.user
    claim = Claim.objects.select_related("item", "claimant").filter(pk=pk).first()
    if (claim is None or claim.item.report_type != "found" or claim.claim_status != "approved"
            or claim.item.reporter_id == user.pk or claim.claimant_id == user.pk):
        raise Http404

    claims_filed = Claim.objects.filter(item=claim.item).count()
    context = {
        "title": "Handover",
        "claim": claim,
        "item": claim.item,
        "claims_filed": claims_filed,
        "handover": Handover.objects.filter(claim=claim).first(),
        "needs_notes": claim.item.is_high_value or claims_filed > 1,
        "min_when": timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
    }
    return render(request, "handovers/show.html", context)


def _handover_done(request, pk, action, success_url):
    """Runs a handover service function, shows its message, then redirects (to the page named in success_url)."""
    try:
        messages.success(request, action())
        return redirect(success_url, pk=pk) if success_url == "handover_page" else redirect(success_url)
    except ActionError as error:
        messages.error(request, str(error))
        return redirect("handover_page", pk=pk)


@staff_required
@post_only
def handover_schedule(request, pk):
    when = request.POST.get("scheduled_at", "").strip()
    return _handover_done(request, pk, lambda: services.handover_schedule(pk, request.user.pk, when),
                          "handover_page")


@staff_required
@post_only
def handover_complete(request, pk):
    id_verified = request.POST.get("id_verified") == "1"
    notes = request.POST.get("notes", "")
    return _handover_done(request, pk, lambda: services.handover_complete(pk, request.user.pk, id_verified, notes),
                          "custodian_dashboard")


@staff_required
@post_only
def handover_revoke(request, pk):
    reason = request.POST.get("reason", "")
    return _handover_done(request, pk, lambda: services.handover_revoke(pk, request.user.pk, reason),
                          "custodian_dashboard")
