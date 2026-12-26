"""
core/models.py  -  tables that every part of the project uses.

PHP table: notifications
"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    """A short alert shown on the "Alerts" page (claim approved, new message, ...)."""

    TYPES = [
        ("claim_submitted", "claim_submitted"), ("claim_approved", "claim_approved"),
        ("claim_rejected", "claim_rejected"), ("new_message", "new_message"),
        ("handover_scheduled", "handover_scheduled"), ("item_recovered", "item_recovered"),
        ("report_update", "report_update"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="notifications")
    related_item = models.ForeignKey("items.Item", null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="+")
    notification_type = models.CharField(max_length=30, choices=TYPES)
    notification_text = models.CharField(max_length=255)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "is_read", "created_at"])]

    def __str__(self):
        return self.notification_text
