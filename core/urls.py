from django.urls import path

from . import views

urlpatterns = [
    path("", views.home_index, name="home_index"),
    path("help", views.help_index, name="help_index"),
    path("health", views.health_check, name="health_check"),

    path("notifications", views.notifications_index, name="notifications_index"),
    path("notifications/read-all", views.notifications_read_all_submit, name="notifications_read_all_submit"),
    path("notifications/<int:pk>/read", views.notification_read_submit, name="notification_read_submit"),
]
