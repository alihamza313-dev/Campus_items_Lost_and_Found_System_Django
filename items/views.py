"""
items/views.py  -  browse/search, listing page, create, edit, close, mark recovered, "My listings".
PHP: controllers/browse.php and controllers/items.php
"""
from datetime import datetime

from django.conf import settings
from django.contrib import messages
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateformat import format as date_format

from claims.models import Claim
from claims.services import claim_eligibility
from core.decorators import login_required_flash, post_only, active_required
from core.utils import build_url, first_name, form_token_consume, paginate
from messaging.services import messaging_rule_error

from . import images as image_tools
from .forms import ItemForm
from .models import CampusLocation, Category, Item, ItemImage
from .services import (duplicate_identical, duplicate_similar, item_detail_get, item_detail_save,
                       search_items, search_words)


def _to_int(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _valid_date(text):
    """'2026-11-08' -> '2026-11-08', anything else -> ''"""
    try:
        datetime.strptime(text, "%Y-%m-%d")
        return text
    except ValueError:
        return ""


def _nice_date(text):
    """'2026-11-08' -> '8 Nov 2026'"""
    return date_format(datetime.strptime(text, "%Y-%m-%d").date(), "j M Y")


# ---------------------------------------------------------------------------
# Browse / search
# ---------------------------------------------------------------------------
@login_required_flash
def items_search(request):
    get = request.GET
    q = get.get("q", "").strip()[:100]
    item_type = get.get("type", "")
    status = get.get("status", "")
    f = {
        "q": q,
        "words": search_words(q),
        "type": item_type if item_type in ("lost", "found") else "",
        "status": status if status in Item.PUBLIC_STATUSES else "",
        "category_id": _to_int(get.get("category_id")),
        "location_id": _to_int(get.get("location_id")),
        "date_from": _valid_date(get.get("date_from", "")),
        "date_to": _valid_date(get.get("date_to", "")),
    }
    if f["date_from"] and f["date_to"] and f["date_from"] > f["date_to"]:
        f["date_from"], f["date_to"] = f["date_to"], f["date_from"]

    # base = the current filters. Used to build the links (tabs, "remove filter" chips, Previous/Next).
    base = {k: f[k] for k in ("q", "type", "status", "category_id", "location_id", "date_from", "date_to")}

    def without(*keys):
        return {k: v for k, v in base.items() if k not in keys}

    categories = Category.objects.filter(is_active=True)
    locations = CampusLocation.objects.filter(is_active=True)
    category_name = next((c.name for c in categories if c.pk == f["category_id"]), "")
    location_name = next((l.name for l in locations if l.pk == f["location_id"]), "")

    path = request.path
    chips = []   # the small "active filter" buttons
    if f["q"]:
        chips.append(("Keyword: " + f["q"], build_url(path, without("q"))))
    if category_name:
        chips.append(("Category: " + category_name, build_url(path, without("category_id"))))
    if location_name:
        chips.append(("Location: " + location_name, build_url(path, without("location_id"))))
    if f["status"]:
        chips.append(("Status: " + f["status"].replace("_", " ").capitalize(), build_url(path, without("status"))))
    if f["date_from"]:
        chips.append(("From " + _nice_date(f["date_from"]), build_url(path, without("date_from"))))
    if f["date_to"]:
        chips.append(("Until " + _nice_date(f["date_to"]), build_url(path, without("date_to"))))

    tabs = [{"label": label, "current": f["type"] == value, "url": build_url(path, {"type": value, **without("type")})}
            for value, label in (("", "All listings"), ("found", "Found items"), ("lost", "Lost items"))]

    context = {
        "title": "Browse listings",
        "f": f,
        "categories": categories,
        "locations": locations,
        "chips": chips,
        "tabs": tabs,
        "advanced_open": bool(category_name or location_name or f["status"] or f["date_from"] or f["date_to"]),
        **paginate(request, search_items(f), 12, base),
    }
    return render(request, "items/search.html", context)


# ---------------------------------------------------------------------------
# One listing
# ---------------------------------------------------------------------------
@login_required_flash
def item_show(request, pk):
    user = request.user
    item = get_object_or_404(Item.objects.select_related("category", "location", "reporter"), pk=pk)

    is_owner = item.reporter_id == user.pk
    is_staff = user.is_staff_role
    is_public = item.item_status in Item.PUBLIC_STATUSES

    # Closed/recovered/... listings are visible only to the poster and staff. Removed ones only to admins.
    if not is_public and not is_owner and not is_staff:
        raise Http404
    if item.item_status == "removed" and user.role != "admin":
        raise Http404

    context = {
        "title": item.title,
        "item": item,
        "images": list(item.images.all()),
        "poster": first_name(item.reporter.full_name),     # only the first name is public
        "is_owner": is_owner,
        "can_edit": is_owner and item.item_status == "open" and user.can_act(),
        "can_claim": claim_eligibility(user, item) is None,
        "can_message": not is_owner and messaging_rule_error(user, item, item.reporter) is None,
        "my_claim": None if is_owner else Claim.objects.filter(item=item, claimant=user).first(),
        "can_review": is_staff and user.can_act() and item.report_type == "found" and not is_owner,
        "can_report": (not is_owner and user.can_act() and is_public),
        "scripts": ["js/gallery.js"],
    }
    return render(request, "items/show.html", context)


# ---------------------------------------------------------------------------
# Create / edit form (shared page)
# ---------------------------------------------------------------------------
def _form_page(request, mode, form, item=None, images=(), warning=False, images_error=None, status=200):
    """Shows the create/edit form. Used for the first display and whenever there is an error."""
    if mode == "edit":
        item_type = item.report_type
    else:
        item_type = form["report_type"].value()
        item_type = item_type if item_type in ("lost", "found") else "lost"

    existing = len(images)
    context = {
        "title": "Edit listing" if mode == "edit" else "Report an item",
        "mode": mode,
        "form": form,
        "item": item,
        "images": images,
        "warning": warning,
        "images_error": images_error,
        "item_type": item_type,
        "categories": Category.objects.filter(is_active=True),
        "locations": CampusLocation.objects.filter(is_active=True),
        "today": timezone.localdate().isoformat(),
        "existing": existing,
        "slots_left": image_tools.MAX_COUNT - existing,
        "scripts": ["js/item-form.js"],
    }
    return render(request, "items/form.html", context, status=status)


def _save_images(item, uploads):
    """Re-encodes and saves each upload. Returns the created ItemImage rows (so files can be removed on failure)."""
    created = []
    for upload in uploads:
        name, data = image_tools.process_image(upload)
        row = ItemImage(item=item)
        row.image.save(name, ContentFile(data), save=True)
        created.append(row)
    return created


def _remove_files(rows):
    for row in rows:
        row.image.delete(save=False)


@active_required
def item_new(request):
    user = request.user

    if request.method != "POST":
        item_type = "found" if request.GET.get("type") == "found" else "lost"
        form = ItemForm(initial={"report_type": item_type, "incident_date": timezone.localdate().isoformat()})
        return _form_page(request, "create", form)

    # A second submit of the same form (double click) lands here
    if not form_token_consume(request):
        messages.warning(request, 'That form was already submitted or has expired. '
                                  'Check "My listings" to see whether your post went through.')
        return redirect("my_items")

    form = ItemForm(request.POST, mode="create")
    uploads = request.FILES.getlist("images")
    images_error = image_tools.validate_all(uploads, 0)

    status, warning = 422, False
    if form.is_valid() and not images_error:
        d = form.cleaned_data
        args = (user, d["report_type"], d["category_id"], d["location_id"], d["incident_date"])
        if duplicate_identical(*args, d["title"]):
            form.add_error(None, 'You already posted an identical listing in the last 24 hours. '
                                 'Check "My listings".')
        elif duplicate_similar(*args) and request.POST.get("confirm_duplicate") != "1":
            warning = True

    if form.errors or images_error or warning:
        if warning:
            status = 200
        return _form_page(request, "create", form, warning=warning, images_error=images_error, status=status)

    d = form.cleaned_data
    created_images = []
    try:
        with transaction.atomic():       # the listing, its private detail and its images are saved together
            item = Item.objects.create(
                reporter=user, report_type=d["report_type"], title=d["title"],
                category_id=d["category_id"], location_id=d["location_id"],
                description=d["description"], incident_date=d["incident_date"],
            )
            if d["report_type"] == "found" and d["hidden_detail"]:
                item_detail_save(item, user, d["hidden_detail"])
            created_images = _save_images(item, uploads)
    except Exception:
        _remove_files(created_images)    # the database step failed: remove the files again
        raise

    messages.success(request, "Your listing was posted.")
    return redirect("my_items")


@active_required
def item_edit(request, pk):
    user = request.user
    item = Item.objects.filter(pk=pk, reporter=user).first()
    if item is None:
        raise Http404                    # not yours or does not exist: same answer, nothing leaks

    if request.method != "POST":
        if item.item_status != "open":
            messages.error(request, "Only open listings can be edited.")
            return redirect("my_items")
        form = ItemForm(mode="edit", item_type=item.report_type, initial={
            "report_type": item.report_type,
            "title": item.title,
            "category_id": item.category_id,
            "location_id": item.location_id,
            "incident_date": item.incident_date.isoformat(),
            "description": item.description,
            "hidden_detail": item_detail_get(item) if item.report_type == "found" else "",
        })
        return _form_page(request, "edit", form, item=item, images=list(item.images.all()))

    # ---- POST ----
    if not form_token_consume(request):
        messages.warning(request, "That form was already submitted or has expired.")
        return redirect("my_items")
    if item.item_status != "open":
        messages.error(request, "This listing can no longer be edited. Only open listings can be changed.")
        return redirect("my_items")

    form = ItemForm(request.POST, mode="edit", item_type=item.report_type)
    uploads = request.FILES.getlist("images")
    existing = item.images.count()
    images_error = image_tools.validate_all(uploads, existing)

    if form.errors or images_error:
        return _form_page(request, "edit", form, item=item, images=list(item.images.all()),
                          images_error=images_error, status=422)

    d = form.cleaned_data
    created_images = []
    try:
        with transaction.atomic():
            # Lock the row and re-check "mine AND still open" inside the transaction.
            # If a claim arrived while the form was open, nothing is changed.
            locked = Item.objects.select_for_update().filter(pk=pk, reporter=user, item_status="open").first()
            if locked is None or locked.images.count() + len(uploads) > image_tools.MAX_COUNT:
                messages.error(request, "This listing could not be updated. It may no longer be open, "
                                        "or it already has too many images.")
                return redirect("my_items")

            locked.title = d["title"]
            locked.category_id = d["category_id"]
            locked.location_id = d["location_id"]
            locked.description = d["description"]
            locked.incident_date = d["incident_date"]
            locked.save()
            if locked.report_type == "found":
                item_detail_save(locked, user, d["hidden_detail"])
            created_images = _save_images(locked, uploads)
    except Exception:
        _remove_files(created_images)
        raise

    messages.success(request, "Listing updated.")
    return redirect("my_items")


# ---------------------------------------------------------------------------
# Close / mark recovered (poster only)
# ---------------------------------------------------------------------------
def _set_status_by_owner(request, pk, new_status, action, ok_message, lost_only):
    """
    One guarded UPDATE: the row only changes if it is the poster's AND still open (and lost, for "recovered").
    Zero updated rows means the request was out of date.
    """
    user = request.user
    with transaction.atomic():
        rows = Item.objects.filter(pk=pk, reporter=user, item_status="open")
        if lost_only:
            rows = rows.filter(report_type="lost")
        if rows.update(item_status=new_status) != 1:
            messages.error(request, "This listing could not be changed. It must be yours and still open.")
            return redirect("my_items")

    messages.success(request, ok_message)
    return redirect("my_items")


@active_required
@post_only
def item_close(request, pk):
    return _set_status_by_owner(request, pk, "closed", "item_closed", "Listing closed.", False)


@active_required
@post_only
def item_recovered(request, pk):
    return _set_status_by_owner(request, pk, "recovered", "item_recovered",
                                "Marked as recovered. Glad you got it back.", True)


# ---------------------------------------------------------------------------
# My listings
# ---------------------------------------------------------------------------
@login_required_flash
def my_items(request):
    rows = (Item.objects.filter(reporter=request.user)
            .select_related("category", "location")
            .annotate(image_count=Count("images"))
            .order_by("-created_at", "-id")[:100])
    return render(request, "items/mine.html", {"title": "My listings", "items": rows})
