"""
core/context_processors.py  -  variables that are available in EVERY template.
(PHP: the top of app/views/layout/main.php calculated these for the menu.)
"""
from django.conf import settings


def site(request):
    context = {
        "APP_NAME": settings.APP_NAME,
        "ALLOWED_EMAIL_DOMAIN": settings.ALLOWED_EMAIL_DOMAIN,
        "PASSWORD_MIN_LENGTH": settings.PASSWORD_MIN_LENGTH,
        "unread_notes": 0,
        "unread_msgs": 0,
        "is_staff_user": False,
        "is_admin_user": False,
    }
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        # imported here (not at the top of the file) to avoid a circular import
        from core.models import Notification
        from messaging.models import Message

        context["unread_notes"] = Notification.objects.filter(user=user, is_read=False).count()
        context["unread_msgs"] = Message.objects.filter(recipient=user, message_status="sent").count()
        context["is_staff_user"] = user.role in ("custodian", "admin")
        context["is_admin_user"] = user.role == "admin"
    return context
