"""Root URL configuration for MediFind."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from apps.core.admin_site import configure_admin_site
from apps.core.views import health_check

configure_admin_site()

api_v1_patterns = [
    path("auth/", include("apps.accounts.urls")),
    path("", include("apps.medicines.urls")),
    path("", include("apps.shops.urls")),
    path("", include("apps.subscriptions.urls")),
    path("", include("apps.payments.urls")),
    path("", include("apps.reviews.urls")),
    path("", include("apps.favorites.urls")),
    path("", include("apps.analytics.urls")),
    path("", include("apps.notifications.urls")),
    path("", include("apps.core.urls")),
]

urlpatterns = [
    path("", include("apps.core.web_urls")),
    path("health/", health_check, name="health-check"),
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_v1_patterns)),
    # OpenAPI / Swagger / Redoc
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
