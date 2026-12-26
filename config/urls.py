"""
Main URL list. Each app has its own urls.py, and we include them here.
These URLs are exactly the same as the routes in the PHP project (app/routes.php).
"""
from django.conf import settings
from django.urls import include, path, re_path
from django.views.static import serve

from core import views as core_views

urlpatterns = [
    path("", include("core.urls")),
    path("", include("accounts.urls")),
    path("", include("items.urls")),
    path("", include("claims.urls")),
    path("", include("messaging.urls")),
    path("", include("moderation.urls")),
]

# Public listing photos are served at /uploads/... (works with DEBUG on or off).
# Private proof files are NOT here. They are only served by a view that checks permissions.
urlpatterns += [re_path(r"^uploads/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT})]

# Anything that matched nothing above gets our "404 page not found" page.
urlpatterns += [re_path(r"^.*$", core_views.page_not_found)]
