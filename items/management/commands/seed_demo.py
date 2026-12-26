"""
python manage.py seed_demo   ->  creates demo users and a few listings so you can show the project in your viva.

For LOCAL demos only. Never run it on a public site.
Every demo user gets the same random password, which is printed once at the end
(or set your own with the DEMO_PASSWORD environment variable).
Demo emails: admin@, custodian@, ali@ and sara@ pucit.edu.pk
"""
import os
import secrets
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from items.models import CampusLocation, Category, Item


class Command(BaseCommand):
    help = "Creates demo users and listings."

    def handle(self, *args, **options):
        password = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(9)
        created_any = False
        people = [("admin@pucit.edu.pk", "Admin User", "admin"),
                  ("custodian@pucit.edu.pk", "Custodian User", "custodian"),
                  ("ali@pucit.edu.pk", "Ali Hamza", "student"),
                  ("sara@pucit.edu.pk", "Sara Khan", "student")]
        users = {}
        for email, name, role in people:
            user = User.objects.filter(university_email=email).first()
            if user is None:
                user = User.objects.create_user(email, name, password, role=role)
                created_any = True
            users[role if role != "student" else email.split("@")[0]] = user

        if Item.objects.exists():
            self.stdout.write("Listings already exist, skipping them.")
        else:
            cat = lambda n: Category.objects.get(name=n)
            loc = lambda n: CampusLocation.objects.get(name=n)
            today = timezone.localdate()
            samples = [
                ("found", "ali", "Black leather wallet", "Bags & Wallets", "Main Library",
                 "Black wallet found on a table on the second floor. Has a few cards inside.", "Student card with a blue sticker."),
                ("found", "sara", "Casio scientific calculator", "Electronics", "Lecture Halls",
                 "Grey Casio calculator left on a desk after the morning lecture.", ""),
                ("lost", "sara", "Blue water bottle", "Water Bottles & Lunch Boxes", "Cafeteria",
                 "Blue steel bottle with a small dent, lost near the cafeteria counter.", ""),
            ]
            for kind, owner, title, c, l, desc, hidden in samples:
                item = Item.objects.create(reporter=users[owner], report_type=kind, title=title, category=cat(c),
                                           location=loc(l), description=desc, incident_date=today - timedelta(days=1))
                if hidden:
                    from items.services import item_detail_save
                    item_detail_save(item, users[owner], hidden)

        if created_any:
            self.stdout.write(self.style.SUCCESS("Demo data ready. Password for the NEW demo users: " + password))
        else:
            self.stdout.write(self.style.SUCCESS("Demo data ready. Demo users already existed, so their passwords were not changed."))
