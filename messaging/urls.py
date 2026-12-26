from django.urls import path

from . import views

urlpatterns = [
    path("messages", views.messages_inbox, name="messages_inbox"),
    path("messages/<int:item_id>/<int:other_id>", views.message_thread, name="message_thread"),
]
