from django.contrib import admin
from django.template.response import TemplateResponse

from apps.analytics.services import get_platform_kpis


def configure_admin_site():
    """Patch Django Admin index view to inject live MediFind KPI cards."""
    original_index = admin.site.index

    def medifind_admin_index(request, extra_context=None):
        extra_context = extra_context or {}
        if request.user.is_superuser or getattr(request.user, "role", "") == "admin":
            extra_context["medifind_kpis"] = get_platform_kpis()
        return original_index(request, extra_context=extra_context)

    admin.site.index = medifind_admin_index
    admin.site.site_header = "MediFind Super Admin"
    admin.site.site_title = "MediFind Admin"
    admin.site.index_title = "Platform Operations & Subscription Dashboard"
