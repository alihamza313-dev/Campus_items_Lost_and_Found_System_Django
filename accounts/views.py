"""
accounts/views.py  -  register, login, logout, dashboard, profile.
PHP: controllers/auth.php and controllers/account.php

A "view" is a Python function that receives the request and returns a response (usually a rendered HTML page).
We use ONE view for a page that has a form: GET shows the empty form, POST handles the submitted form.
"""
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render

from claims.models import Claim
from core.decorators import login_required_flash, post_only
from core.models import Notification
from core.utils import first_name
from items.models import Item
from messaging.models import Message

from .forms import PasswordChangeForm, ProfileForm, RegisterForm
from .models import User

AUTH_BACKEND = "django.contrib.auth.backends.ModelBackend"


# ---------------------------------------------------------------------------
# Register
# ---------------------------------------------------------------------------
def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method != "POST":
        return render(request, "auth/register.html", {"title": "Register", "form": RegisterForm()})

    form = RegisterForm(request.POST)
    if form.is_valid():
        data = form.cleaned_data
        try:
            user = User.objects.create_user(
                data["email"], data["full_name"], data["password"],
                student_id=data["student_id"] or None,
                phone=data["phone"] or None,
                account_status="pending",          # an admin must approve it first
            )
        except IntegrityError:               # two people registered the same email at the same instant
            form.add_error("email", "This email or roll number is already registered.")
            return render(request, "auth/register.html", {"title": "Register", "form": form}, status=422)

        messages.success(request, "Account created. An administrator must approve it before you can log in.")
        return redirect("login")

    return render(request, "auth/register.html", {"title": "Register", "form": form}, status=422)


# ---------------------------------------------------------------------------
# Login / logout
# ---------------------------------------------------------------------------
def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    def show(error=None, email="", status=200):
        context = {"title": "Log in", "error": error, "email": email}
        return render(request, "auth/login.html", context, status=status)

    if request.method != "POST":
        return show()

    email = request.POST.get("email", "").strip().lower()
    password = request.POST.get("password", "")

    user = User.objects.filter(university_email=email).first()

    # Always check a password, even for unknown emails, so the response time does not reveal which emails exist.
    if user is None:
        User().set_password(password)
        valid = False
    else:
        valid = user.check_password(password)

    if user is None or not valid or user.account_status == "deactivated":
        return show("Invalid email or password.", email, 401)

    # New accounts wait here until an admin approves them (see Admin > Users).
    if user.account_status == "pending":
        return show("Your account is waiting for admin approval. Please try again later.", email, 403)

    login(request, user, backend=AUTH_BACKEND)   # also creates a NEW session id (prevents session fixation)
    return redirect("dashboard")


@post_only
def logout_view(request):
    logout(request)
    messages.success(request, "You have been logged out.")
    return redirect("home_index")


# ---------------------------------------------------------------------------
# Dashboard ("Home" after login)
# ---------------------------------------------------------------------------
@login_required_flash
def dashboard(request):
    user = request.user
    claims = Claim.objects.filter(claimant=user).select_related("item").order_by("-created_at", "-id")[:100]
    active_claims = [c for c in claims if c.claim_status in ("pending", "under_review", "approved")]
    unread_msgs = Message.objects.filter(recipient=user, message_status="sent").count()
    unread_notes = Notification.objects.filter(user=user, is_read=False).count()

    # The "Needs your attention" list: each entry is (css kind, text, link name, link label)
    todo = []
    for c in active_claims:
        if c.claim_status == "approved":
            text = f'Your claim on "{c.item.title}" was approved. Bring your student ID to collect it.'
        else:
            text = f'Your claim on "{c.item.title}" is {c.claim_status.replace("_", " ")}.'
        todo.append({"kind": "ok" if c.claim_status == "approved" else "warn", "text": text,
                     "url_name": "claim_show", "url_arg": c.pk, "label": "View claim"})
    if unread_msgs > 0:
        todo.append({"kind": "warn", "text": f"{unread_msgs} unread message{'' if unread_msgs == 1 else 's'}.",
                     "url_name": "messages_inbox", "label": "Read"})
    if unread_notes > 0:
        todo.append({"kind": "warn", "text": f"{unread_notes} unread alert{'' if unread_notes == 1 else 's'}.",
                     "url_name": "notifications_index", "label": "Read"})

    my_items = Item.objects.filter(reporter=user)
    context = {
        "title": "Home",
        "first_name": first_name(user.full_name),
        "can_act": user.can_act(),
        "todo": todo,
        "latest": Item.objects.filter(item_status__in=Item.PUBLIC_STATUSES)
                              .select_related("location").order_by("-created_at", "-id")[:5],
        "stats": {"total": my_items.count(), "open": my_items.filter(item_status="open").count(),
                  "claims": len(active_claims)},
    }
    return render(request, "account/dashboard.html", context)


# ---------------------------------------------------------------------------
# Profile and password
# ---------------------------------------------------------------------------
def _profile_page(request, form, pw_form, status=200):
    context = {"title": "Profile", "form": form, "pw_form": pw_form}
    return render(request, "account/profile.html", context, status=status)


@login_required_flash
def profile(request):
    user = request.user
    if request.method != "POST":
        form = ProfileForm(initial={"full_name": user.full_name, "phone": user.phone or ""})
        return _profile_page(request, form, PasswordChangeForm(user=user))

    form = ProfileForm(request.POST)
    if not form.is_valid():
        return _profile_page(request, form, PasswordChangeForm(user=user), 422)

    user.full_name = form.cleaned_data["full_name"]
    user.phone = form.cleaned_data["phone"] or None
    user.save(update_fields=["full_name", "phone"])
    messages.success(request, "Profile updated.")
    return redirect("profile")


@login_required_flash
@post_only
def password_update(request):
    user = request.user
    pw_form = PasswordChangeForm(request.POST, user=user)
    if not pw_form.is_valid():
        form = ProfileForm(initial={"full_name": user.full_name, "phone": user.phone or ""})
        return _profile_page(request, form, pw_form, 422)

    user.set_password(pw_form.cleaned_data["new_password"])
    user.save(update_fields=["password"])
    update_session_auth_hash(request, user)    # keeps the user logged in after the password change
    messages.success(request, "Password changed.")
    return redirect("profile")
