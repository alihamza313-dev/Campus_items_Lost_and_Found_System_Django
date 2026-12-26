"""
moderation/models.py  -  PHP table: reports
"""
from django.conf import settings
from django.db import models
from django.utils import timezone

REPORT_REASONS = {
    "spam": "Spam",
    "fake_listing": "Fake or misleading",
    "harassment": "Harassment",
    "inappropriate": "Inappropriate content",
    "other": "Something else",
}


class Report(models.Model):
    """A user reports a listing, a message or another user to the moderators (admins)."""

    STATUSES = [("open", "open"), ("under_review", "under_review"), ("resolved", "resolved"), ("dismissed", "dismissed")]

    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reports_made")
    reported_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                      related_name="reports_about")
    item = models.ForeignKey("items.Item", null=True, blank=True, on_delete=models.PROTECT, related_name="reports")
    message = models.ForeignKey("messaging.Message", null=True, blank=True, on_delete=models.PROTECT,
                                related_name="reports")
    reason = models.CharField(max_length=15, choices=[(k, k) for k in REPORT_REASONS])
    details = models.TextField(null=True, blank=True)
    report_status = models.CharField(max_length=15, choices=STATUSES, default="open")
    moderator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                  related_name="+")
    resolution_notes = models.TextField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    @property
    def kind(self):
        """What the report is about: 'message', 'item' or 'user'."""
        if self.message_id is not None:
            return "message"
        if self.item_id is not None:
            return "item"
        return "user"

    def involves(self, user_id):
        """True if this admin is a subject of the report (reported user, listing poster or message sender)."""
        ids = [self.reported_user_id,
               self.item.reporter_id if self.item_id else None,
               self.message.sender_id if self.message_id else None]
        return user_id in [i for i in ids if i is not None]
