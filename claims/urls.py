from django.urls import path

from . import views

urlpatterns = [
    path("items/<int:item_id>/claim", views.claim_form, name="claim_form"),
    path("my/claims", views.my_claims, name="my_claims"),
    path("claims/<int:pk>", views.claim_show, name="claim_show"),
    path("claims/<int:pk>/withdraw", views.claim_withdraw, name="claim_withdraw"),
    path("claims/<int:pk>/approve", views.claim_approve, name="claim_approve"),
    path("claims/<int:pk>/reject", views.claim_reject, name="claim_reject"),

    path("review", views.review_queue, name="review_queue"),
    path("review/items/<int:pk>", views.review_item, name="review_item"),

    path("evidence/<int:pk>", views.evidence_show, name="evidence_show"),
    path("evidence/<int:pk>/file", views.evidence_file, name="evidence_file"),

    path("custodian", views.custodian_dashboard, name="custodian_dashboard"),
    path("claims/<int:pk>/handover", views.handover_page, name="handover_page"),
    path("claims/<int:pk>/handover/schedule", views.handover_schedule, name="handover_schedule"),
    path("claims/<int:pk>/handover/complete", views.handover_complete, name="handover_complete"),
    path("claims/<int:pk>/handover/revoke", views.handover_revoke, name="handover_revoke"),
]
