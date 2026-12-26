"""
messaging/models.py  -  PHP table: messages
"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Message(models.Model):
    """A private message between two users about one listing."""

    STATUSES = [("sent", "sent"), ("read", "read"), ("removed", "removed")]

    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sent_messages")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="received_messages")
    message_text = models.TextField()
    message_status = models.CharField(max_length=10, choices=STATUSES, default="sent")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [
            models.Index(fields=["item", "created_at"]),
            models.Index(fields=["recipient", "message_status"]),
        ]
