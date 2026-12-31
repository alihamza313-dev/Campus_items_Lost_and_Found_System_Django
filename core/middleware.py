"""
core/middleware.py  -  code that runs on EVERY request.
(PHP: app/bootstrap.php sent the security headers and started the session.)
"""
from django.contrib.auth import logout
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import render

class LogoutDeactivatedMiddleware:
    """If an admin deactivated the account (or it is not approved) while the user was logged in, log them out."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated and user.account_status in ("deactivated", "pending"):
            logout(request)
        return self.get_response(request)


class SecurityHeadersMiddleware:
    """Adds the same browser security headers that the PHP project added in bootstrap.php."""

    HEADERS = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "same-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        # Only our own scripts and styles may run. (This is why our HTML has no inline <script> or style="...")
        "Content-Security-Policy": (
            "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
            "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
        ),
    }

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        for name, value in self.HEADERS.items():
            response.headers.setdefault(name, value)      # setdefault: a view may set a stricter value itself
        # Pages are never cached (private data), but photos and CSS may be.
        if not request.path.startswith(("/static/", "/uploads/")):
            response.headers.setdefault("Cache-Control", "no-store")
        return response


class ErrorPagesMiddleware:
    """
    When a view does `raise Http404` or `raise PermissionDenied`, show OUR error page
    (templates/errors/404.html and 403.html) instead of Django's default page.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, Http404):
            return render(request, "errors/404.html", {"title": "404"}, status=404)
        if isinstance(exception, PermissionDenied):
            return render(request, "errors/403.html", {"title": "403"}, status=403)
        return None   # any other error: let Django handle it
