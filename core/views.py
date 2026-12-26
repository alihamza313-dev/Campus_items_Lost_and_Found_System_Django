"""
core/views.py  -  home page, help page, notifications, and error pages.
PHP: controllers/home.php and controllers/notifications.php
"""
from django.conf import settings
from django.contrib import messages
from django.db import connection
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse

from .decorators import login_required_flash, post_only
from .models import Notification


# ---------------------------------------------------------------------------
# Public pages
# ---------------------------------------------------------------------------
def home_index(request):
    # Logged-in people land on their dashboard, guests see the landing page.
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "pages/home.html", {"title": "Find what you lost. Return what you found."})


def help_index(request):
    return render(request, "pages/help.html", {"title": "How it works"})


def health_check(request):
    """A small page for developers. Only available when DEBUG is on."""
    if not settings.DEBUG:
        raise Http404
    import django
    context = {
        "title": "Health check",
        "django_version": django.get_version(),
        "database": connection.vendor,
        "tables": len(connection.introspection.table_names()),
    }
    return render(request, "pages/health.html", context)


# ---------------------------------------------------------------------------
# Error pages
# ---------------------------------------------------------------------------
def page_not_found(request):
    """Used for any URL that matches no route. A trailing slash is removed first ('/items/' -> '/items')."""
    path = request.path
    if path != "/" and path.endswith("/"):
        query = request.META.get("QUERY_STRING")
        return redirect(path.rstrip("/") + ("?" + query if query else ""))
    return render(request, "errors/404.html", {"title": "404"}, status=404)


def csrf_failure(request, reason=""):
    """Shown when the hidden CSRF token of a form is missing or wrong."""
    return render(request, "errors/403.html", {"title": "403"}, status=403)


# ---------------------------------------------------------------------------
# Notifications ("Alerts" in the menu)
# ---------------------------------------------------------------------------
def notification_link(note, user_id):
    """Where a notification should lead. Chosen so that the destination is always allowed for that user."""
    kind = note.notification_type
    if kind == "new_message":
        return reverse("messages_inbox")
    if note.related_item_id is None:
        return None
    if note.related_item.reporter_id == user_id:
        return reverse("item_show", args=[note.related_item_id])    # the poster can always open their own listing
    if kind in ("claim_approved", "claim_rejected", "handover_scheduled", "item_recovered"):
        return reverse("my_claims")
    if kind == "claim_submitted":
        return reverse("review_item", args=[note.related_item_id])
    return None


@login_required_flash
def notifications_index(request):
    notes = Notification.objects.filter(user=request.user).select_related("related_item")[:50]
    rows = [{"note": n, "link": notification_link(n, request.user.pk), "unread": not n.is_read} for n in notes]
    return render(request, "notifications/index.html", {"title": "Notifications", "rows": rows})


@login_required_flash
@post_only
def notification_read_submit(request, pk):
    # The user=request.user filter means nobody can mark someone else's notification
    Notification.objects.filter(pk=pk, user=request.user).update(is_read=True)
    return redirect("notifications_index")


@login_required_flash
@post_only
def notifications_read_all_submit(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    messages.success(request, "All notifications marked as read.")
    return redirect("notifications_index")
