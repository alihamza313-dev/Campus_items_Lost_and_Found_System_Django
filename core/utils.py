"""
core/utils.py  -  small helper functions used by many apps.

PHP equivalents:
  notify()         -> app/services/notify.php
  form_token_*()   -> app/services/forms.php
  ActionError      -> replaces the ['ok' => false, 'message' => ...] arrays of the PHP services
"""
import secrets
import time
from urllib.parse import urlencode

from django.core.paginator import Paginator

from .models import Notification


# ---------------------------------------------------------------------------
# ActionError
# ---------------------------------------------------------------------------
class ActionError(Exception):
    """
    Raised when a business rule is broken ("This claim is out of date", "Write a reason", ...).
    The text of the error is shown to the user as a red flash message.
    Raising it inside `with transaction.atomic():` automatically ROLLS BACK all database changes.
    """


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def pk_of(obj):
    """Accepts a model object OR an id and returns the id (or None)."""
    return getattr(obj, "pk", obj)


def first_name(full_name):
    """'Ali Hamza' -> 'Ali'"""
    parts = str(full_name or "").split()
    return parts[0] if parts else ""


def clean_text(value):
    """Reads a text value safely and removes spaces at both ends (like post_str() in PHP)."""
    return value.strip() if isinstance(value, str) else ""


def build_url(path, params):
    """Builds '/items?type=found&page=2' and drops empty values so URLs stay short (page_url() in PHP)."""
    clean = {k: v for k, v in params.items() if v not in ("", 0, None)}
    return path + ("?" + urlencode(clean) if clean else "")


def paginate(request, queryset, per_page, params):
    """
    Splits a list into pages. Returns a dict the templates use:
      page_obj (the rows of this page), total, page, pages, prev_url, next_url
    `params` = the current filters (without page) so the Previous/Next links keep them.
    """
    paginator = Paginator(queryset, per_page)
    page_obj = paginator.get_page(request.GET.get("page"))  # a wrong page number becomes the first/last page
    return {
        "page_obj": page_obj,
        "total": paginator.count,
        "page": page_obj.number,
        "pages": paginator.num_pages,
        "prev_url": build_url(request.path, {**params, "page": page_obj.number - 1}) if page_obj.has_previous() else None,
        "next_url": build_url(request.path, {**params, "page": page_obj.number + 1}) if page_obj.has_next() else None,
    }


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
def notify(user, notification_type, item, text):
    """Creates one notification. `user` and `item` can be objects or ids (item can be None)."""
    allowed = [t[0] for t in Notification.TYPES]
    if notification_type not in allowed:
        raise ValueError(f"Unknown notification type: {notification_type}")
    Notification.objects.create(
        user_id=pk_of(user),
        related_item_id=pk_of(item),
        notification_type=notification_type,
        notification_text=text[:255],
    )


# ---------------------------------------------------------------------------
# Single-use form tokens: stops a double click from submitting a form twice
# ---------------------------------------------------------------------------
def form_token_issue(request):
    """Creates a one-time token and remembers it in the session."""
    tokens = request.session.get("form_tokens", {})
    token = secrets.token_hex(16)
    tokens[token] = int(time.time())
    if len(tokens) > 20:                                      # keep the session small
        newest = sorted(tokens.items(), key=lambda kv: kv[1])[-20:]
        tokens = dict(newest)
    request.session["form_tokens"] = tokens
    return token


def form_token_consume(request):
    """True exactly once per token. The token is deleted whether or not it was valid."""
    sent = request.POST.get("form_token", "")
    tokens = request.session.get("form_tokens", {})
    if sent not in tokens:
        return False
    age = time.time() - tokens.pop(sent)
    request.session["form_tokens"] = tokens
    return age <= 7200                                        # a form is valid for 2 hours
