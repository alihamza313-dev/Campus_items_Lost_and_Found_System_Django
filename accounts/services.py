"""
accounts/services.py  -  small helpers for registration (password and email checks).   (PHP: app/services/auth.php)
"""
from django.conf import settings

def password_error(password):
    """Returns an error message, or None if the password is acceptable."""
    minimum = settings.PASSWORD_MIN_LENGTH
    if len(password) < minimum:
        return f"Password must be at least {minimum} characters."
    if len(password.encode("utf-8")) > 72:
        return "Password is too long (maximum 72 bytes)."
    return None


def valid_university_email(email):
    """Exact domain match: 'x@pucit.edu.pk' passes, 'x@pucit.edu.pk.evil.com' and 'x@evil-pucit.edu.pk' fail."""
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email

    if len(email) > 150:
        return False
    try:
        validate_email(email)
    except ValidationError:
        return False
    return email.rsplit("@", 1)[-1].lower() == settings.ALLOWED_EMAIL_DOMAIN
