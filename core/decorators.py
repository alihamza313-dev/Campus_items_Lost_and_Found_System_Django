"""
core/decorators.py  -  "gatekeepers" you put above a view with @name.

PHP equivalents (app/services/auth.php):
  require_login()    -> @login_required_flash
  (account must be active)  -> @active_required
  require_role()     -> @role_required('admin')
  require_staff()    -> @staff_required
  require_admin()    -> @admin_required
  (and the "POST only" routes in routes.php -> @post_only)

A decorator wraps a view: it first checks the rule, and only if the rule passes the real view runs.
"""
from functools import wraps

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect


def login_required_flash(view):
    """The visitor must be logged in, otherwise: flash message + go to the login page."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.error(request, "Please log in to continue.")
            return redirect("login")
        return view(request, *args, **kwargs)
    return wrapper


def active_required(view):
    """Logged in AND account active (not suspended) (user.can_act()). Used for posting, claiming, messaging..."""
    @wraps(view)
    @login_required_flash
    def wrapper(request, *args, **kwargs):
        if not request.user.can_act():
            messages.error(request, "Your account is suspended, so you cannot do that.")
            return redirect("dashboard")
        return view(request, *args, **kwargs)
    return wrapper


def role_required(*roles):
    """Logged in AND the user's role is one of `roles`, otherwise a 403 page."""
    def decorator(view):
        @wraps(view)
        @login_required_flash
        def wrapper(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def staff_required(view):
    """Custodians and admins who are not suspended."""
    @wraps(view)
    @role_required("custodian", "admin")
    def wrapper(request, *args, **kwargs):
        if not request.user.can_act():
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def admin_required(view):
    """Admins who are not suspended."""
    @wraps(view)
    @role_required("admin")
    def wrapper(request, *args, **kwargs):
        if not request.user.can_act():
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def post_only(view):
    """Some URLs only accept form submissions (POST). Anything else shows the 404 page, like the PHP router."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.method != "POST":
            raise Http404
        return view(request, *args, **kwargs)
    return wrapper
