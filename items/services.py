"""
items/services.py  -  the "business rules" for listings: search, duplicate detection, private detail.
PHP: app/models/item.php, app/models/item_search.php
"""
import re
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from claims.models import PrivateEvidence

from .models import Item


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
def search_words(text):
    """'Black  wallet!' -> ['black', 'wallet'] (letters and digits only, max 5 different words)."""
    words = []
    for word in re.findall(r"[^\W_]+", text.lower()):
        if word not in words:
            words.append(word)
    return words[:5]


def search_items(filters):
    """
    The browse page query. `filters` is a dict made in the view.
    Only PUBLIC listings (open / claim_pending) are ever returned, even if someone changes the URL.
    """
    items = Item.objects.filter(item_status__in=Item.PUBLIC_STATUSES)

    if filters["status"]:
        items = items.filter(item_status=filters["status"])
    if filters["type"]:
        items = items.filter(report_type=filters["type"])
    if filters["category_id"] > 0:
        items = items.filter(category_id=filters["category_id"])
    if filters["location_id"] > 0:
        items = items.filter(location_id=filters["location_id"])
    if filters["date_from"]:
        items = items.filter(incident_date__gte=filters["date_from"])
    if filters["date_to"]:
        items = items.filter(incident_date__lte=filters["date_to"])

    # Every word must appear in the title or in the description (AND).
    for word in filters["words"]:
        items = items.filter(Q(title__icontains=word) | Q(description__icontains=word))

    return (items.select_related("category", "location")
                 .prefetch_related("images")
                 .order_by("-created_at", "-id"))


# ---------------------------------------------------------------------------
# Duplicate detection: stops people posting the same listing twice
# ---------------------------------------------------------------------------
def duplicate_similar(user, item_type, category_id, location_id, date):
    """Same type, category, location and date as the user's own listing in the last 3 days -> warn."""
    return Item.objects.filter(
        reporter=user, report_type=item_type, category_id=category_id, location_id=location_id,
        incident_date=date, created_at__gte=timezone.now() - timedelta(days=3),
    ).exists()


def duplicate_identical(user, item_type, category_id, location_id, date, title):
    """The same plus the same title within 24 hours -> block."""
    return Item.objects.filter(
        reporter=user, report_type=item_type, category_id=category_id, location_id=location_id,
        incident_date=date, title__iexact=title, created_at__gte=timezone.now() - timedelta(hours=24),
    ).exists()


# ---------------------------------------------------------------------------
# The finder's private detail (for example a serial number). Stored as PrivateEvidence of type "item_detail".
# ---------------------------------------------------------------------------
def item_detail_get(item):
    """Only call this after you have confirmed that the viewer is the poster."""
    row = (PrivateEvidence.objects.filter(item=item, evidence_type="item_detail").order_by("-id").first())
    return row.private_description if row else ""


def item_detail_save(item, user, text):
    """Creates or updates the single 'item_detail' row."""
    row = PrivateEvidence.objects.filter(item=item, evidence_type="item_detail").first()
    if row:
        row.private_description = text
        row.save(update_fields=["private_description"])
    elif text:
        PrivateEvidence.objects.create(item=item, claim=None, evidence_type="item_detail",
                                       submitted_by=user, private_description=text)
