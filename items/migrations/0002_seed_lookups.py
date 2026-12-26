"""Fills the Category and CampusLocation tables with the starting lists (same as database/seed.sql in the PHP project)."""
from django.db import migrations

CATEGORIES = ["Electronics", "Books & Stationery", "Clothing & Accessories", "Bags & Wallets",
              "ID Cards & Documents", "Keys", "Water Bottles & Lunch Boxes", "Sports Equipment", "Other"]
LOCATIONS = ["Main Library", "Cafeteria", "Administration Block", "Computer Labs", "Lecture Halls",
             "Sports Ground", "Parking Area", "Prayer Area", "Hostel", "Other"]


def add_lists(apps, schema_editor):
    Category = apps.get_model("items", "Category")
    CampusLocation = apps.get_model("items", "CampusLocation")
    for name in CATEGORIES:
        Category.objects.get_or_create(name=name)
    for name in LOCATIONS:
        CampusLocation.objects.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [("items", "0001_initial")]
    operations = [migrations.RunPython(add_lists, migrations.RunPython.noop)]
