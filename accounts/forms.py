"""
accounts/forms.py  -  validation of the forms in this app.

A Django "Form" class lists the fields and the rules. form.is_valid() runs all the rules,
and form.errors then contains the messages we show under each field.
The error messages are the same ones as in the PHP project.
"""
import re

from django import forms
from django.conf import settings

from .models import User
from .services import password_error, valid_university_email


def _name_error(value):
    if not 2 <= len(value) <= 100:
        raise forms.ValidationError("Enter your full name (2 to 100 characters).")
    return value


def _phone_error(value):
    if value and not re.fullmatch(r"\+?[0-9 \-]{7,20}", value):
        raise forms.ValidationError("Enter a valid phone number or leave it empty.")
    return value


class RegisterForm(forms.Form):
    full_name = forms.CharField(required=False)
    email = forms.CharField(required=False)
    student_id = forms.CharField(required=False)
    phone = forms.CharField(required=False)
    password = forms.CharField(required=False, strip=False)           # strip=False: spaces in passwords are kept
    password_confirm = forms.CharField(required=False, strip=False)

    def clean_full_name(self):
        return _name_error(self.cleaned_data["full_name"])

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if not valid_university_email(email):
            raise forms.ValidationError(f"Use your university email ending in @{settings.ALLOWED_EMAIL_DOMAIN}.")
        if User.objects.filter(university_email=email).exists():
            raise forms.ValidationError("This email is already registered.")
        return email

    def clean_student_id(self):
        value = self.cleaned_data["student_id"]
        if value:
            if not re.fullmatch(r"[A-Za-z0-9\-]{3,20}", value):
                raise forms.ValidationError("Roll number may contain letters, digits and dashes only (3 to 20 characters).")
            if User.objects.filter(student_id=value).exists():
                raise forms.ValidationError("This roll number is already registered.")
        return value

    def clean_phone(self):
        return _phone_error(self.cleaned_data["phone"])

    def clean(self):
        data = super().clean()
        password = data.get("password", "")
        error = password_error(password)
        if error:
            self.add_error("password", error)
        elif password != data.get("password_confirm", ""):
            self.add_error("password_confirm", "Passwords do not match.")
        return data


class ProfileForm(forms.Form):
    full_name = forms.CharField(required=False)
    phone = forms.CharField(required=False)

    def clean_full_name(self):
        return _name_error(self.cleaned_data["full_name"])

    def clean_phone(self):
        return _phone_error(self.cleaned_data["phone"])


class PasswordChangeForm(forms.Form):
    current_password = forms.CharField(required=False, strip=False)
    new_password = forms.CharField(required=False, strip=False)
    confirm_password = forms.CharField(required=False, strip=False)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_current_password(self):
        if not self.user.check_password(self.cleaned_data["current_password"]):
            raise forms.ValidationError("Current password is incorrect.")
        return self.cleaned_data["current_password"]

    def clean(self):
        data = super().clean()
        new = data.get("new_password", "")
        error = password_error(new)
        if error:
            self.add_error("new_password", error)
        elif new != data.get("confirm_password", ""):
            self.add_error("confirm_password", "Passwords do not match.")
        return data


class StaffForm(forms.Form):
    """Admin creates a custodian account."""
    full_name = forms.CharField(required=False)
    email = forms.CharField(required=False)
    password = forms.CharField(required=False, strip=False)
    password_confirm = forms.CharField(required=False, strip=False)

    def clean_full_name(self):
        if not 2 <= len(self.cleaned_data["full_name"]) <= 100:
            raise forms.ValidationError("Enter the full name (2 to 100 characters).")
        return self.cleaned_data["full_name"]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if not valid_university_email(email):
            raise forms.ValidationError(f"Use a university email ending in @{settings.ALLOWED_EMAIL_DOMAIN}.")
        return email

    def clean(self):
        data = super().clean()
        password = data.get("password", "")
        error = password_error(password)
        if error:
            self.add_error("password", error)
        elif password != data.get("password_confirm", ""):
            self.add_error("password_confirm", "Passwords do not match.")
        return data
