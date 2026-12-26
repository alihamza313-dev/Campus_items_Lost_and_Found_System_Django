from django.urls import path

from . import views

urlpatterns = [
    path("items", views.items_search, name="items_search"),
    path("items/new", views.item_new, name="item_new"),
    path("items/<int:pk>", views.item_show, name="item_show"),
    path("items/<int:pk>/edit", views.item_edit, name="item_edit"),
    path("items/<int:pk>/close", views.item_close, name="item_close"),
    path("items/<int:pk>/recovered", views.item_recovered, name="item_recovered"),
    path("my/items", views.my_items, name="my_items"),
]
