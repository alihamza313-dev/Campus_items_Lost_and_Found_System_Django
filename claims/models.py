"""
claims/models.py  -  PHP tables: claims, private_item_evidence, handovers
"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Claim(models.Model):
    """A student says: 'this found item is mine'. A custodian approves or rejects it."""

    STATUSES = [
        ("pending", "pending"), ("under_review", "under_review"), ("approved", "approved"),
        ("rejected", "rejected"), ("withdrawn", "withdrawn"),
    ]
    ACTIVE_STATUSES = ["pending", "under_review"]            # still waiting for a decision
    LIVE_STATUSES = ["pending", "under_review", "approved"]   # not finished yet

    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="claims")
    claimant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="claims")
    ownership_details = models.TextField()
    claim_status = models.CharField(max_length=15, choices=STATUSES, default="pending")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.PROTECT, related_name="+")
    review_reason = models.TextField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            # one claim per user per item (the database itself refuses a second one)
            models.UniqueConstraint(fields=["item", "claimant"], name="uq_claims_item_claimant"),
        ]
        indexes = [models.Index(fields=["item", "claim_status"])]

    def __str__(self):
        return f"Claim #{self.pk} on item {self.item_id}"


class PrivateEvidence(models.Model):
    """
    Private information that is never shown publicly:
      item_detail = the finder's secret detail about a found item (for example a serial number)
      claim_proof = the file/description a claimant attaches to a claim
    """

    TYPES = [("item_detail", "item_detail"), ("claim_proof", "claim_proof")]

    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="evidence")
    claim = models.ForeignKey(Claim, null=True, blank=True, on_delete=models.PROTECT, related_name="evidence")
    evidence_type = models.CharField(max_length=15, choices=TYPES)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    private_description = models.TextField()
    file_reference = models.CharField(max_length=255, null=True, blank=True)   # file name inside private_storage/evidence
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name_plural = "private evidence"


class Handover(models.Model):
    """The in-person pickup of an approved claim. A custodian schedules it and completes it."""

    STATUSES = [("scheduled", "scheduled"), ("completed", "completed"), ("cancelled", "cancelled")]

    claim = models.OneToOneField(Claim, on_delete=models.PROTECT, related_name="handover")   # one handover per claim
    custodian = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    handover_status = models.CharField(max_length=10, choices=STATUSES, default="scheduled")
    scheduled_at = models.DateTimeField()
    completed_at = models.DateTimeField(null=True, blank=True)
    notes = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
