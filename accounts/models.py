"""
accounts/models.py  -  PHP table: users

A "model" is a Python class that Django turns into a database table.
Each attribute (CharField, DateTimeField ...) becomes a column.
"""
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    """Knows how to create users. We log in with the university email instead of a username."""

    def create_user(self, university_email, full_name, password, **extra):
        user = self.model(university_email=university_email.strip().lower(), full_name=full_name, **extra)
        user.set_password(password)     # Django hashes the password (we never store the real one)
        user.save(using=self._db)
        return user


class User(AbstractBaseUser):
    ROLES = [("student", "student"), ("custodian", "custodian"), ("admin", "admin")]
    ACCOUNT_STATUS = [("pending", "pending"), ("active", "active"), ("suspended", "suspended"), ("deactivated", "deactivated")]

    student_id = models.CharField(max_length=20, null=True, blank=True, unique=True)   # roll number (optional)
    full_name = models.CharField(max_length=100)
    university_email = models.CharField(max_length=150, unique=True)
    phone = models.CharField(max_length=20, null=True, blank=True)
    role = models.CharField(max_length=10, choices=ROLES, default="student")
    account_status = models.CharField(max_length=12, choices=ACCOUNT_STATUS, default="active")
    suspended_until = models.DateTimeField(null=True, blank=True)
    suspension_reason = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    # (the password hash is stored in the "password" column that AbstractBaseUser already gives us)

    objects = UserManager()

    USERNAME_FIELD = "university_email"   # this is the field used to log in
    REQUIRED_FIELDS = ["full_name"]

    def __str__(self):
        return f"{self.full_name} <{self.university_email}>"

    # ---- helper properties, used in views and templates -------------------------------------------
    @property
    def is_suspended(self):
        """True while a suspension is running. An expired suspension counts as lifted."""
        if self.account_status != "suspended":
            return False
        return self.suspended_until is None or self.suspended_until > timezone.now()

    @property
    def is_staff_role(self):
        """Custodians and admins are 'staff'."""
        return self.role in ("custodian", "admin")

    def can_act(self):
        """Approved, not deactivated and not suspended: may post, claim, message and report."""
        return self.account_status in ("active", "suspended") and not self.is_suspended
