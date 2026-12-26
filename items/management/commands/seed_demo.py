"""
python manage.py seed_demo   ->  creates demo users and a few listings so you can show the project in your viva.

Demo logins (password for all of them: Demo@12345):
  admin@pucit.edu.pk      (admin)
  custodian@pucit.edu.pk  (custodian)
  ali@pucit.edu.pk        (student)
  sara@pucit.edu.pk       (student)
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from items.models import CampusLocation, Category, Item

PASSWORD = "Demo@12345"


class Command(BaseCommand):
    help = "Creates demo users and listings."

    def handle(self, *args, **options):
        people = [("admin@pucit.edu.pk", "Admin User", "admin"),
                  ("custodian@pucit.edu.pk", "Custodian User", "custodian"),
                  ("ali@pucit.edu.pk", "Ali Hamza", "student"),
                  ("sara@pucit.edu.pk", "Sara Khan", "student")]
        users = {}
        for email, name, role in people:
            user = User.objects.filter(university_email=email).first()
            if user is None:
                user = User.objects.create_user(email, name, PASSWORD, role=role)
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

        self.stdout.write(self.style.SUCCESS("Demo data ready. Password for every demo user: " + PASSWORD))
