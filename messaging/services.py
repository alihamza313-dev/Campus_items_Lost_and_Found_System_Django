"""
messaging/services.py  -  who may message whom, and sending.   (PHP: app/services/messages.php)
"""
from django.db import transaction
from django.db.models import Q

from accounts.models import User
from claims.models import Claim
from core.utils import ActionError, first_name, notify
from items.models import Item

from .models import Message


def participant_kind(item, user):
    """'poster', 'staff', 'claimant' or None: this person's role in a FOUND-item conversation."""
    if item.reporter_id == user.pk:
        return "poster"
    if user.is_staff_role and user.can_act():
        return "staff"
    if Claim.objects.filter(item=item, claimant=user, claim_status__in=Claim.LIVE_STATUSES).exists():
        return "claimant"
    return None


def messaging_rule_error(sender, item, recipient):
    """Returns an error text, or None if `sender` may message `recipient` about `item`."""
    if not sender.can_act():
        return "Your account is suspended, so you cannot send messages."
    if recipient.pk == sender.pk:
        return "You cannot message yourself."
    if item.item_status in ("recovered", "closed", "removed"):
        return "Messaging is closed because this listing is finished."
    if recipient.account_status == "deactivated":
        return "That user cannot receive messages."

    if item.report_type == "lost":
        if recipient.pk == item.reporter_id:
            return None                                  # any user may message the poster
        if sender.pk == item.reporter_id and Message.objects.filter(
                item=item, sender=recipient, recipient=sender).exclude(message_status="removed").exists():
            return None                                  # the poster may reply to someone who wrote first
        if sender.pk == item.reporter_id:
            return "You can only reply to people who have already messaged you about this item."
        return "On a lost-item listing you can only message the person who posted it."

    # Found item: only the finder, people with a live claim, and staff.
    a, b = participant_kind(item, sender), participant_kind(item, recipient)
    if a is None or b is None or (a == "claimant" and b == "claimant"):
        return "On a found item, only the finder, people with an active claim and custodians can message each other."
    return None


def message_send(item_id, sender_id, recipient_id, text):
    """Sends one message. The rule is checked again after the item row is locked."""
    sender = User.objects.filter(pk=sender_id).first()
    recipient = User.objects.filter(pk=recipient_id).first()
    if sender is None or recipient is None:
        raise ActionError("Account not found.")
    with transaction.atomic():
        item = Item.objects.select_for_update().filter(pk=item_id).first()
        if item is None:
            raise ActionError("Listing not found.")
        error = messaging_rule_error(sender, item, recipient)
        if error:
            raise ActionError(error)
        Message.objects.create(item=item, sender=sender, recipient=recipient, message_text=text)
        notify(recipient, "new_message", item,
               f'New message from {first_name(sender.full_name)} about "{item.title}".')
    return "Message sent."


def inbox(user):
    """One row per conversation (listing + other person), newest first."""
    msgs = (Message.objects.filter(Q(sender=user) | Q(recipient=user))
            .select_related("item", "sender", "recipient").order_by("-created_at", "-id"))
    threads = {}
    for m in msgs:
        other = m.recipient if m.sender_id == user.pk else m.sender
        key = (m.item_id, other.pk)
        row = threads.setdefault(key, {"item": m.item, "other": other, "last_at": m.created_at, "unread": 0})
        if m.recipient_id == user.pk and m.message_status == "sent":
            row["unread"] += 1
    return list(threads.values())[:100]
