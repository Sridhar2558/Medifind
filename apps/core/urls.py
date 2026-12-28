from django.urls import path

from apps.core.views import (
    AdminExportShopsCSVView,
    ContentPageListView,
    ReportIncorrectDataCreateListView,
)

urlpatterns = [
    path("cms/", ContentPageListView.as_view(), name="cms-list"),
    path("reports/", ReportIncorrectDataCreateListView.as_view(), name="reports-list-create"),
    path("admin/exports/shops.csv", AdminExportShopsCSVView.as_view(), name="admin-export-shops-csv"),
]
