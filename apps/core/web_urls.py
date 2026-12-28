from django.urls import path

from apps.core import web_views

urlpatterns = [
    path("", web_views.home_view, name="web-home"),
    path("search/", web_views.search_view, name="web-search"),
    path("medicines/<int:pk>/compare/", web_views.medicine_compare_view, name="web-medicine-compare"),
    path("shops/<int:pk>/", web_views.shop_detail_view, name="web-shop-detail"),
    path("plans/", web_views.subscription_plans_view, name="web-plans"),
    path("login/", web_views.login_view, name="web-login"),
    path("register/", web_views.register_view, name="web-register"),
    path("logout/", web_views.logout_view, name="web-logout"),
    path("portal/", web_views.shopkeeper_dashboard_view, name="web-shopkeeper-dashboard"),
    path("portal/toggle-open/", web_views.shopkeeper_toggle_open_view, name="web-shop-toggle"),
        path("portal/register-shop/", web_views.shop_register_view, name="web-shop-register"),
            path("admin-portal/", web_views.admin_portal_view, name="web-admin-portal"),
    path("admin-portal/shops/<int:pk>/action/", web_views.admin_portal_shop_action_view, name="web-admin-shop-action"),
    path("admin-portal/broadcast/", web_views.admin_portal_broadcast_view, name="web-admin-broadcast"),
    path("medicines/nearby-cards/", web_views.nearby_medicine_cards_view, name="web-nearby-medicine-cards"),

        # --- Super Admin portal ---
    path("admin-portal/", web_views.admin_portal_view, name="web-admin-portal"),
    path("admin-portal/shops/<int:pk>/action/", web_views.admin_portal_shop_action_view, name="web-admin-shop-action"),
    path("admin-portal/broadcast/", web_views.admin_portal_broadcast_view, name="web-admin-broadcast"),

    path("admin-portal/users/", web_views.admin_portal_users_view, name="web-admin-users"),
    path("admin-portal/users/<int:pk>/action/", web_views.admin_portal_user_action_view, name="web-admin-user-action"),

    path("admin-portal/shops/", web_views.admin_portal_shops_view, name="web-admin-shops"),
    path("admin-portal/medicines/", web_views.admin_portal_medicines_view, name="web-admin-medicines"),
    path("admin-portal/medicines/<int:pk>/toggle/", web_views.admin_portal_medicine_toggle_view, name="web-admin-medicine-toggle"),
    path("admin-portal/reviews/", web_views.admin_portal_reviews_view, name="web-admin-reviews"),
    path("admin-portal/reviews/<int:pk>/toggle/", web_views.admin_portal_review_toggle_view, name="web-admin-review-toggle"),
    path("admin-portal/subscriptions/", web_views.admin_portal_subscriptions_view, name="web-admin-subscriptions"),
    path("admin-portal/subscriptions/<int:shop_pk>/<int:plan_pk>/grant/", web_views.admin_portal_manual_override_view, name="web-admin-manual-override"),
    path("admin-portal/analytics/", web_views.admin_portal_analytics_view, name="web-admin-analytics"),
    path("admin-portal/cms/", web_views.admin_portal_cms_view, name="web-admin-cms"),
    path("admin-portal/audit/", web_views.admin_portal_audit_view, name="web-admin-audit"),
    path("admin-portal/reports/<int:pk>/action/", web_views.admin_portal_report_action_view, name="web-admin-report-action"),
        path("admin-portal/payments/<str:txn_id>/invoice/", web_views.admin_portal_invoice_view, name="web-admin-invoice"),
            path("admin-portal/reports/", web_views.admin_portal_reports_view, name="web-admin-reports"),
                path("admin-portal/plans/create/", web_views.admin_portal_plan_create_view, name="web-admin-plan-create"),
    path("admin-portal/plans/<int:pk>/toggle/", web_views.admin_portal_plan_toggle_view, name="web-admin-plan-toggle"),
    path("admin-portal/subscriptions/<int:pk>/cancel/", web_views.admin_portal_subscription_cancel_view, name="web-admin-subscription-cancel"),
        # --- Customer medicine browsing (public) ---
    path("categories/", web_views.categories_view, name="web-categories"),
    path("categories/<slug:slug>/", web_views.category_detail_view, name="web-category-detail"),
    path("medicines/<int:pk>/", web_views.medicine_detail_view, name="web-medicine-detail"),
    path("medicines/suggestions/", web_views.medicine_suggestions_view, name="web-medicine-suggestions"),

    # --- Shopkeeper: add from catalog ---
    path("portal/add-medicine/", web_views.shopkeeper_add_medicine_view, name="web-shopkeeper-add-medicine"),
    path("portal/add-medicine/action/", web_views.shopkeeper_add_medicine_action_view, name="web-shopkeeper-add-medicine-action"),

    # --- Super Admin: medicines & categories CRUD ---
    path("admin-portal/medicines/", web_views.admin_portal_medicines_view, name="web-admin-medicines"),
    path("admin-portal/medicines/create/", web_views.admin_portal_medicine_create_view, name="web-admin-medicine-create"),
    path("admin-portal/medicines/<int:pk>/edit/", web_views.admin_portal_medicine_edit_view, name="web-admin-medicine-edit"),
    path("admin-portal/medicines/<int:pk>/toggle/", web_views.admin_portal_medicine_toggle_view, name="web-admin-medicine-toggle"),
    path("admin-portal/categories/", web_views.admin_portal_categories_view, name="web-admin-categories"),
    path("admin-portal/categories/create/", web_views.admin_portal_category_create_view, name="web-admin-category-create"),
    path("admin-portal/categories/<int:pk>/toggle/", web_views.admin_portal_category_toggle_view, name="web-admin-category-toggle"),
        path("portal/add-medicine/", web_views.shopkeeper_add_medicine_view, name="web-shopkeeper-add-medicine"),
    path("portal/add-medicine/bulk/", web_views.shopkeeper_bulk_import_medicines_view, name="web-shopkeeper-bulk-import-medicines"),
    path("shops/<int:shop_id>/products/", web_views.shop_products_view, name="web-shop-products"),
    path("medicines/<int:pk>/", web_views.medicine_detail_view, name="web-medicine-detail"),
    path("portal/add-medicine/template/", web_views.shopkeeper_medicine_template_download_view, name="web-shopkeeper-medicine-template"),

]
