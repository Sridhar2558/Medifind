from django.contrib import admin

from apps.medicines.models import MedicineImage, MedicineMaster, TherapeuticCategory


class MedicineImageInline(admin.TabularInline):
    model = MedicineImage
    extra = 0


@admin.register(TherapeuticCategory)
class TherapeuticCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "parent", "sort_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(MedicineMaster)
class MedicineMasterAdmin(admin.ModelAdmin):
    list_display = ("name", "brand", "generic_name", "category", "schedule_type", "prescription_required", "is_active")
    list_filter = ("schedule_type", "prescription_required", "is_active", "category")
    search_fields = ("name", "generic_name", "brand", "composition", "manufacturer")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [MedicineImageInline]
