"""
items/models.py  -  PHP tables: categories, campus_locations, items, item_images
"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Category(models.Model):
    """For example 'Electronics', 'Keys'. Admins can add, rename and deactivate categories."""
    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["id"]

    def __str__(self):
        return self.name


class CampusLocation(models.Model):
    """For example 'Main Library', 'Cafeteria'."""
    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class Item(models.Model):
    """A lost or found listing."""

    REPORT_TYPES = [("lost", "lost"), ("found", "found")]
    STATUSES = [
        ("open", "open"), ("claim_pending", "claim_pending"), ("ready_for_handover", "ready_for_handover"),
        ("recovered", "recovered"), ("closed", "closed"), ("removed", "removed"),
    ]
    # Only these two statuses are visible to everybody. The others are visible to the poster and staff only.
    PUBLIC_STATUSES = ["open", "claim_pending"]

    # on_delete=PROTECT: a user/category/location that is in use can never be deleted (like ON DELETE RESTRICT)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="items")
    report_type = models.CharField(max_length=5, choices=REPORT_TYPES)
    title = models.CharField(max_length=120)
    category = models.ForeignKey(Category, on_delete=models.PROTECT)
    location = models.ForeignKey(CampusLocation, on_delete=models.PROTECT)
    description = models.TextField()
    incident_date = models.DateField()
    item_status = models.CharField(max_length=20, choices=STATUSES, default="open")
    is_high_value = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [
            models.Index(fields=["item_status", "report_type", "incident_date"]),
            models.Index(fields=["reporter", "created_at"]),
        ]

    def __str__(self):
        return self.title


class ItemImage(models.Model):
    """A photo of a listing (maximum 4 per listing). Files are saved in media/items/."""
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="images")
    image = models.ImageField(upload_to="items/")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]
