from django.urls import path

from apps.medicines.views import (
    CategoryListView,
    MedicineCompareView,
    MedicineDetailView,
    MedicineSearchView,
    MedicineSuggestionsView,
)

urlpatterns = [
    path("categories/", CategoryListView.as_view(), name="categories-list"),
    path("medicines/search/", MedicineSearchView.as_view(), name="medicines-search"),
    path("medicines/suggestions/", MedicineSuggestionsView.as_view(), name="medicines-suggestions"),
    path("medicines/<int:pk>/", MedicineDetailView.as_view(), name="medicines-detail"),
    path("medicines/<int:pk>/compare/", MedicineCompareView.as_view(), name="medicines-compare"),
]
