"""
moderation/views.py  -  reporting (for users) and the whole admin panel (for admins).
PHP: controllers/reports.php and controllers/admin.php
"""
from django.conf import settings
from django.contrib import messages
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.forms import StaffForm
from accounts.models import User
from core.decorators import admin_required, post_only, active_required
from core.utils import ActionError, first_name, form_token_consume, paginate
from items.models import Item
from messaging.models import Message

from . import services
from .forms import ReportForm
from .models import REPORT_REASONS, Report


# ===========================================================================
# User side: report a listing, a message or a user
# ===========================================================================
def _resolve_target(user, kind, obj_id):
    """What the logged-in user may report, or None (shown as 404). Nothing is trusted from the form."""
    if kind == "item":
        item = Item.objects.filter(pk=obj_id).first()
        if item is None or item.item_status not in Item.PUBLIC_STATUSES or item.reporter_id == user.pk:
            return None
        return {"item_id": item.pk, "message_id": None, "reported_user_id": item.reporter_id,
                "label": "Listing: " + item.title, "back": reverse("item_show", args=[item.pk])}
    if kind == "message":
        # only a message you RECEIVED and that is not removed
        m = Message.objects.filter(pk=obj_id, recipient=user).exclude(message_status="removed").first()
        if m is None:
            return None
        return {"item_id": m.item_id, "message_id": m.pk, "reported_user_id": m.sender_id,
                "label": 'Message: "' + m.message_text[:120] + '"',
                "back": reverse("message_thread", args=[m.item_id, m.sender_id])}
    if obj_id == user.pk:
        return None
    target = User.objects.filter(pk=obj_id).first()
    if target is None or not services.report_user_relation_ok(user, target):
        return None
    return {"item_id": None, "message_id": None, "reported_user_id": target.pk,
            "label": "User: " + first_name(target.full_name), "back": reverse("dashboard")}


@active_required
def report_create(request, kind, obj_id):
    """kind is 'item', 'message' or 'user' (set in urls.py)."""
    user = request.user
    target = _resolve_target(user, kind, obj_id)
    if target is None:
        raise Http404

    def page(form, status=200):
        return render(request, "reports/form.html", {
            "title": "Report", "target": target, "form": form, "reasons": REPORT_REASONS,
            "action": request.path}, status=status)

    if request.method != "POST":
        return page(ReportForm())

    if not form_token_consume(request):
        messages.warning(request, "That form was already submitted or has expired.")
        return redirect("dashboard")

    form = ReportForm(request.POST)
    status = 422
    if form.is_valid():
        if services.report_live_exists(user, target["reported_user_id"], target["item_id"], target["message_id"]):
            form.add_error(None, "You already reported this and it is still being reviewed.")
    if form.errors:
        return page(form, status)

    report = Report.objects.create(
        reporter=user, reported_user_id=target["reported_user_id"], item_id=target["item_id"],
        message_id=target["message_id"], reason=form.cleaned_data["reason"],
        details=form.cleaned_data["details"] or None)
    services.report_notify_admins(user.pk, target["item_id"],
                                  f"A new report (#{report.pk}) needs review. Open Admin, then Reports.")
    messages.success(request, "Thank you. Your report was sent to the moderators.")
    return redirect(target["back"])


# ===========================================================================
# Admin panel
# ===========================================================================
def _flash_result(request, action):
    """Runs a service function; shows its text in green, or the ActionError text in red. Returns True on success."""
    try:
        messages.success(request, action())
        return True
    except ActionError as error:
        messages.error(request, str(error))
        return False


@admin_required
def admin_dashboard(request):
    users = User.objects.aggregate(
        total=Count("id"),
        students=Count("id", filter=Q(role="student")),
        custodians=Count("id", filter=Q(role="custodian")),
        admins=Count("id", filter=Q(role="admin")),
        suspended=Count("id", filter=services.suspended_now_q()),
        pending=Count("id", filter=Q(account_status="pending")),
    )
    item_counts = dict(Item.objects.values_list("item_status").annotate(n=Count("id")).order_by())
    context = {
        "title": "Admin dashboard", "users": users, "item_counts": item_counts,
        "reports": Report.objects.filter(report_status__in=["open", "under_review"]).count(),
    }
    return render(request, "admin/dashboard.html", context)


# ---- users ----------------------------------------------------------------
@admin_required
def admin_users_list(request):
    get = request.GET
    role, status = get.get("role", ""), get.get("status", "")
    f = {
        "q": get.get("q", "").strip()[:100],
        "role": role if role in ("student", "custodian", "admin") else "",
        "status": status if status in ("pending", "active", "suspended", "deactivated") else "",
    }
    users = User.objects.all()
    if f["q"]:
        users = users.filter(Q(full_name__icontains=f["q"]) | Q(university_email__icontains=f["q"])
                             | Q(student_id__icontains=f["q"]))
    if f["role"]:
        users = users.filter(role=f["role"])
    if f["status"] == "suspended":
        users = users.filter(services.suspended_now_q())
    elif f["status"] == "pending":
        users = users.filter(account_status="pending")
    elif f["status"] == "active":
        users = users.filter(account_status="active")
    elif f["status"] == "deactivated":
        users = users.filter(account_status="deactivated")

    context = {"title": "Users", "f": f, **paginate(request, users.order_by("-id"), 25, f)}
    return render(request, "admin/users.html", context)


@admin_required
def admin_user_show(request, pk):
    target = User.objects.filter(pk=pk).first()
    if target is None:
        raise Http404
    return render(request, "admin/user.html", {"title": "User", "u": target})


@admin_required
@post_only
def admin_user_suspend(request, pk):
    try:
        days = int(request.POST.get("days", ""))
    except ValueError:
        days = -1
    _flash_result(request, lambda: services.admin_suspend_user(pk, request.user.pk, request.POST.get("reason", ""), days))
    return redirect("admin_user_show", pk=pk)


@admin_required
@post_only
def admin_user_reactivate(request, pk):
    _flash_result(request, lambda: services.admin_reactivate_user(pk, request.user.pk))
    return redirect("admin_user_show", pk=pk)


@admin_required
@post_only
def admin_user_approve(request, pk):
    _flash_result(request, lambda: services.admin_approve_user(pk, request.user.pk))
    return redirect("admin_user_show", pk=pk)


@admin_required
@post_only
def admin_user_reject(request, pk):
    _flash_result(request, lambda: services.admin_reject_user(pk, request.user.pk))
    return redirect("admin_user_show", pk=pk)


@admin_required
@post_only
def admin_user_role(request, pk):
    _flash_result(request, lambda: services.admin_change_role(pk, request.user.pk, request.POST.get("role", "")))
    return redirect("admin_user_show", pk=pk)


@admin_required
def admin_staff_new(request):
    if request.method != "POST":
        return render(request, "admin/staff_new.html", {"title": "Create custodian", "form": StaffForm()})

    form = StaffForm(request.POST)
    if form.is_valid():
        d = form.cleaned_data
        try:
            text, user = services.admin_create_custodian(request.user.pk, d["full_name"], d["email"], d["password"])
            messages.success(request, text)
            return redirect("admin_user_show", pk=user.pk)
        except ActionError as error:
            form.add_error("email", str(error))
    return render(request, "admin/staff_new.html", {"title": "Create custodian", "form": form}, status=422)


# ---- categories and locations ------------------------------------------------
@admin_required
def admin_lookups(request):
    sets = []
    for kind, label in (("categories", "Categories"), ("locations", "Campus locations")):
        rows = services.LOOKUPS[kind].objects.annotate(uses=Count("item")).order_by("id")
        sets.append({"kind": kind, "label": label, "rows": rows})
    return render(request, "admin/lookups.html", {"title": "Categories and locations", "sets": sets})


def _lookup_name(request):
    name = request.POST.get("name", "").strip()
    if not 2 <= len(name) <= 100:
        raise ActionError("Name must be 2 to 100 characters.")
    return name


@admin_required
@post_only
def admin_lookup_add(request, kind):
    if kind not in services.LOOKUPS:
        raise Http404
    _flash_result(request, lambda: services.lookup_add(kind, _lookup_name(request)))
    return redirect("admin_lookups")


@admin_required
@post_only
def admin_lookup_rename(request, kind, pk):
    if kind not in services.LOOKUPS:
        raise Http404
    _flash_result(request, lambda: services.lookup_rename(kind, pk, _lookup_name(request)))
    return redirect("admin_lookups")


@admin_required
@post_only
def admin_lookup_active(request, kind, pk):
    if kind not in services.LOOKUPS:
        raise Http404
    _flash_result(request, lambda: services.lookup_set_active(kind, pk, request.POST.get("active") == "1"))
    return redirect("admin_lookups")

# ---- reports ---------------------------------------------------------------------
@admin_required
def admin_reports_list(request):
    status = request.GET.get("status", "")
    f = {"status": status if status in ("open", "under_review", "resolved", "dismissed") else ""}
    reports = Report.objects.select_related("reporter", "reported_user", "item")
    if f["status"]:
        reports = reports.filter(report_status=f["status"]).order_by("-id")
    else:                                   # the work queue, oldest first
        reports = reports.filter(report_status__in=["open", "under_review"]).order_by("id")
    context = {"title": "Reports", "f": f, "reasons": REPORT_REASONS, **paginate(request, reports, 25, f)}
    return render(request, "admin/reports.html", context)


def _report_or_404(pk):
    report = (Report.objects.select_related("reporter", "reported_user", "item", "message", "moderator")
              .filter(pk=pk).first())
    if report is None:
        raise Http404
    return report


@admin_required
def admin_report_show(request, pk):
    report = _report_or_404(pk)
    context = {"title": f"Report #{pk}", "r": report, "kind": report.kind, "reasons": REPORT_REASONS,
               "can_act": not report.involves(request.user.pk)}
    return render(request, "admin/report.html", context)


def _back_to_report(request, pk, action):
    _flash_result(request, action)
    return redirect("admin_report_show", pk=pk)


@admin_required
@post_only
def admin_report_review(request, pk):
    return _back_to_report(request, pk, lambda: services.report_start_review(pk, request.user.pk))


@admin_required
@post_only
def admin_report_dismiss(request, pk):
    return _back_to_report(request, pk, lambda: services.report_finish(pk, request.user.pk, "dismissed", request.POST.get("notes", "")))


@admin_required
@post_only
def admin_report_resolve(request, pk):
    return _back_to_report(request, pk, lambda: services.report_finish(pk, request.user.pk, "resolved", request.POST.get("notes", "")))


@admin_required
@post_only
def admin_report_remove_item(request, pk):
    """The target always comes from the STORED report, never from the form."""
    report = _report_or_404(pk)
    if report.kind != "item":
        messages.error(request, "This report is not about a listing.")
        return redirect("admin_report_show", pk=pk)
    return _back_to_report(request, pk, lambda: services.moderate_remove_item(
        report.item_id, request.user.pk, request.POST.get("reason", ""), pk))


@admin_required
@post_only
def admin_report_remove_message(request, pk):
    report = _report_or_404(pk)
    if report.kind != "message":
        messages.error(request, "This report is not about a message.")
        return redirect("admin_report_show", pk=pk)
    return _back_to_report(request, pk, lambda: services.moderate_remove_message(
        report.message_id, request.user.pk, request.POST.get("reason", ""), pk))


@admin_required
@post_only
def admin_report_suspend(request, pk):
    report = _report_or_404(pk)
    if report.reported_user_id is None:
        messages.error(request, "This report has no user to suspend.")
        return redirect("admin_report_show", pk=pk)
    try:
        days = int(request.POST.get("days", ""))
    except ValueError:
        days = -1
    return _back_to_report(request, pk, lambda: services.admin_suspend_user(
        report.reported_user_id, request.user.pk, request.POST.get("reason", ""), days, pk))


# ---- all listings --------------------------------------------------------------------
@admin_required
def admin_items_list(request):
    status = request.GET.get("status", "")
    f = {"q": request.GET.get("q", "").strip()[:100],
         "status": status if status in dict(Item.STATUSES) else ""}
    items = Item.objects.select_related("reporter")
    if f["status"]:
        items = items.filter(item_status=f["status"])
    if f["q"]:
        items = items.filter(title__icontains=f["q"])
    context = {"title": "Listings", "f": f, "statuses": [s for s, _ in Item.STATUSES],
               **paginate(request, items.order_by("-id"), 25, f)}
    return render(request, "admin/items.html", context)


@admin_required
@post_only
def admin_item_remove(request, pk):
    _flash_result(request, lambda: services.moderate_remove_item(pk, request.user.pk, request.POST.get("reason", "")))
    return redirect("admin_items_list")
