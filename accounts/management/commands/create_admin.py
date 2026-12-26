"""
Run:  python manage.py create_admin
Creates the FIRST admin (or promotes an existing user).      (PHP: scripts/create_admin.php)

Admins cannot register on the website. Only this command (or another admin) can create them.
"""
from getpass import getpass

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User
from accounts.services import password_error


class Command(BaseCommand):
    help = "Create the first admin account (or promote an existing user to admin)"

    def handle(self, *args, **options):
        email = input("Admin email: ").strip().lower()
        if "@" not in email or len(email) > 150:
            raise CommandError("Invalid email.")

        existing = User.objects.filter(university_email=email).first()

        with transaction.atomic():
            if existing:
                if existing.role == "admin":
                    raise CommandError("That user is already an admin.")
                answer = input(f"User exists as {existing.role}. Promote to admin? (yes/no): ").strip().lower()
                if answer != "yes":
                    raise CommandError("Cancelled.")
                existing.role = "admin"
                existing.save(update_fields=["role"])
                user = existing
            else:
                name = input("Full name: ").strip()
                if not 2 <= len(name) <= 100:
                    raise CommandError("Name must be 2 to 100 characters.")
                password = getpass("Password (hidden): ")
                error = password_error(password)
                if error:
                    raise CommandError(error)
                if password != getpass("Repeat password: "):
                    raise CommandError("Passwords do not match.")
                user = User.objects.create_user(email, name, password, role="admin")


        self.stdout.write(self.style.SUCCESS(f"Done. {email} is now an admin (user id {user.pk})."))
