from django.urls import path

from . import views

urlpatterns = [
    # reporting (users)
    path("items/<int:obj_id>/report", views.report_create, {"kind": "item"}, name="report_item"),
    path("messages/<int:obj_id>/report", views.report_create, {"kind": "message"}, name="report_message"),
    path("users/<int:obj_id>/report", views.report_create, {"kind": "user"}, name="report_user"),

    # admin panel
    path("admin", views.admin_dashboard, name="admin_dashboard"),
    path("admin/users", views.admin_users_list, name="admin_users_list"),
    path("admin/users/<int:pk>", views.admin_user_show, name="admin_user_show"),
    path("admin/users/<int:pk>/suspend", views.admin_user_suspend, name="admin_user_suspend"),
    path("admin/users/<int:pk>/approve", views.admin_user_approve, name="admin_user_approve"),
    path("admin/users/<int:pk>/reject", views.admin_user_reject, name="admin_user_reject"),
    path("admin/users/<int:pk>/reactivate", views.admin_user_reactivate, name="admin_user_reactivate"),
    path("admin/users/<int:pk>/role", views.admin_user_role, name="admin_user_role"),
    path("admin/staff/new", views.admin_staff_new, name="admin_staff_new"),

    path("admin/lookups", views.admin_lookups, name="admin_lookups"),
    path("admin/<str:kind>/new", views.admin_lookup_add, name="admin_lookup_add"),
    path("admin/<str:kind>/<int:pk>/rename", views.admin_lookup_rename, name="admin_lookup_rename"),
    path("admin/<str:kind>/<int:pk>/active", views.admin_lookup_active, name="admin_lookup_active"),

    path("admin/reports", views.admin_reports_list, name="admin_reports_list"),
    path("admin/reports/<int:pk>", views.admin_report_show, name="admin_report_show"),
    path("admin/reports/<int:pk>/review", views.admin_report_review, name="admin_report_review"),
    path("admin/reports/<int:pk>/dismiss", views.admin_report_dismiss, name="admin_report_dismiss"),
    path("admin/reports/<int:pk>/resolve", views.admin_report_resolve, name="admin_report_resolve"),
    path("admin/reports/<int:pk>/remove-item", views.admin_report_remove_item, name="admin_report_remove_item"),
    path("admin/reports/<int:pk>/remove-message", views.admin_report_remove_message, name="admin_report_remove_message"),
    path("admin/reports/<int:pk>/suspend", views.admin_report_suspend, name="admin_report_suspend"),
    path("admin/items", views.admin_items_list, name="admin_items_list"),
    path("admin/items/<int:pk>/remove", views.admin_item_remove, name="admin_item_remove"),
]
