"""
messaging/views.py  -  inbox and conversation page.   (PHP: controllers/messages.php)
"""
from django.conf import settings
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render

from accounts.models import User
from core.decorators import login_required_flash
from core.models import Notification
from core.utils import ActionError, first_name, form_token_consume
from items.models import Item

from .forms import MessageForm
from .models import Message
from .services import inbox, message_send, messaging_rule_error


@login_required_flash
def messages_inbox(request):
    return render(request, "messages/inbox.html", {"title": "Messages", "threads": inbox(request.user)})


def _thread_page(request, item, other, form=None, status=200):
    user = request.user
    thread = (Message.objects.filter(item=item)
              .filter(sender=user, recipient=other) | Message.objects.filter(item=item, sender=other, recipient=user))
    thread = list(thread.order_by("-id")[:200])[::-1]            # newest 200, shown oldest first
    rule_error = messaging_rule_error(user, item, other)

    if not thread and rule_error is not None:                    # nothing to read and not allowed to start one
        messages.error(request, rule_error)
        return redirect("item_show", pk=item.pk)

    label = first_name(other.full_name) + (" (staff)" if other.is_staff_role else "")
    context = {
        "title": "Conversation", "item": item, "messages_list": thread, "other": other, "other_name": label,
        "can_send": rule_error is None, "rule_error": rule_error, "form": form or MessageForm(),
        "item_is_public": item.item_status in Item.PUBLIC_STATUSES,
    }
    return render(request, "messages/thread.html", context, status=status)


@login_required_flash
def message_thread(request, item_id, other_id):
    user = request.user
    item = Item.objects.filter(pk=item_id).first()
    other = User.objects.filter(pk=other_id).first()
    if item is None or other is None or other.pk == user.pk:
        raise Http404

    if request.method != "POST":
        # Opening a conversation marks its messages and "new message" alerts as read
        Message.objects.filter(item=item, sender=other, recipient=user, message_status="sent").update(message_status="read")
        Notification.objects.filter(user=user, related_item=item, notification_type="new_message",
                                    is_read=False).update(is_read=True)
        return _thread_page(request, item, other)

    # ---- POST: send a message ----
    if not user.can_act():
        messages.error(request, "Your account is suspended, so you cannot do that.")
        return redirect("dashboard")
    back = redirect("message_thread", item_id=item_id, other_id=other_id)

    if not form_token_consume(request):                          # a double click lands here
        messages.warning(request, "That message was already sent or the form expired.")
        return back

    form = MessageForm(request.POST)
    if not form.is_valid():
        return _thread_page(request, item, other, form, 422)
    try:
        text = message_send(item_id, user.pk, other_id, form.cleaned_data["message_text"])
        messages.success(request, text)
    except ActionError as error:
        messages.error(request, str(error))
    return back
