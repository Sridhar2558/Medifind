from django.urls import path

from apps.analytics.views import (
    AdminDashboardKPIView,
    ShopAnalyticsView,
    UserSearchHistoryView,
)

urlpatterns = [
    path("search/history/", UserSearchHistoryView.as_view(), name="search-history"),
    path("shop/analytics/", ShopAnalyticsView.as_view(), name="shop-analytics"),
    path("admin/dashboard/kpis/", AdminDashboardKPIView.as_view(), name="admin-dashboard-kpis"),
]
