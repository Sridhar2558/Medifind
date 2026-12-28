"""Idempotent management command to seed MediFind plans, catalog, sample shops, and CMS pages."""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import User
from apps.core.models import ContentPage
from apps.medicines.models import MedicineMaster, TherapeuticCategory
from apps.reviews.models import Review
from apps.shops.models import MedicalShop, ShopInventory, ShopOffer
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.services import activate_subscription, assign_free_trial


PLANS = [
    {
        "slug": "free-trial",
        "name": "Free Trial",
        "description": "14-day free trial for newly approved medical shops.",
        "price": Decimal("0.00"),
        "duration_days": 14,
        "billing_cycle": SubscriptionPlan.BillingCycle.TRIAL,
        "max_products": 50,
        "max_staff": 0,
        "max_offer_banners": 0,
        "search_priority_boost": 0,
        "features": ["basic_listing"],
        "support_level": "Standard support",
        "sort_order": 0,
    },
    {
        "slug": "basic",
        "name": "Basic",
        "description": "Up to 500 products, search listing, and 1 offer banner.",
        "price": Decimal("499.00"),
        "duration_days": 30,
        "billing_cycle": SubscriptionPlan.BillingCycle.MONTHLY,
        "max_products": 500,
        "max_staff": 0,
        "max_offer_banners": 1,
        "search_priority_boost": 0,
        "features": ["basic_listing", "offer_banner"],
        "support_level": "Email support",
        "sort_order": 1,
    },
    {
        "slug": "standard",
        "name": "Standard",
        "description": "Unlimited products, priority search listing, Verified badge, analytics, 2 staff.",
        "price": Decimal("999.00"),
        "duration_days": 30,
        "billing_cycle": SubscriptionPlan.BillingCycle.MONTHLY,
        "max_products": None,
        "max_staff": 2,
        "max_offer_banners": 3,
        "search_priority_boost": 1,
        "features": ["basic_listing", "offer_banner", "priority_listing", "verified_badge", "analytics"],
        "support_level": "Chat support",
        "sort_order": 2,
    },
    {
        "slug": "premium",
        "name": "Premium",
        "description": "Top-of-search placement, homepage banner, bulk import, demand insights, 5 staff.",
        "price": Decimal("1999.00"),
        "duration_days": 30,
        "billing_cycle": SubscriptionPlan.BillingCycle.MONTHLY,
        "max_products": None,
        "max_staff": 5,
        "max_offer_banners": 10,
        "search_priority_boost": 2,
        "features": [
            "basic_listing",
            "offer_banner",
            "priority_listing",
            "verified_badge",
            "analytics",
            "top_placement",
            "homepage_banner",
            "bulk_import",
            "demand_insights",
        ],
        "support_level": "Dedicated manager",
        "sort_order": 3,
    },
    {
        "slug": "enterprise",
        "name": "Enterprise",
        "description": "Custom multi-branch setup, API access, SLA, and unlimited staff.",
        "price": Decimal("4999.00"),
        "duration_days": 30,
        "billing_cycle": SubscriptionPlan.BillingCycle.CUSTOM,
        "max_products": None,
        "max_staff": None,
        "max_offer_banners": None,
        "search_priority_boost": 2,
        "features": [
            "basic_listing",
            "offer_banner",
            "priority_listing",
            "verified_badge",
            "analytics",
            "top_placement",
            "homepage_banner",
            "bulk_import",
            "demand_insights",
            "multi_branch",
            "api_access",
            "sla",
        ],
        "support_level": "24/7 SLA & Dedicated manager",
        "sort_order": 4,
    },
]

CATEGORIES = [
    ("Pain Relief & Fever", "Analgesics and antipyretics"),
    ("Antibiotics", "Bacterial infection treatments"),
    ("Diabetes Care", "Blood glucose management"),
    ("Cardiac & BP", "Cardiovascular and blood pressure medications"),
    ("Vitamins & Supplements", "Daily nutrition and immunity"),
    ("Cold & Allergy", "Antihistamines and decongestants"),
]

MEDICINES = [
    ("Dolo 650", "Paracetamol", "Micro Labs", "Paracetamol (650mg)", "Pain Relief & Fever", "Tablet", "650mg", "Strip of 15", "OTC"),
    ("Crocin Advance", "Paracetamol", "GSK", "Paracetamol (500mg)", "Pain Relief & Fever", "Tablet", "500mg", "Strip of 20", "OTC"),
    ("Augmentin 625 Duo", "Amoxicillin + Clavulanic Acid", "GSK", "Amoxycillin (500mg) + Clavulanic Acid (125mg)", "Antibiotics", "Tablet", "625mg", "Strip of 10", "H"),
    ("Azithral 500", "Azithromycin", "Alembic", "Azithromycin (500mg)", "Antibiotics", "Tablet", "500mg", "Strip of 5", "H"),
    ("Glycomet 500 SR", "Metformin", "USV", "Metformin (500mg)", "Diabetes Care", "Tablet SR", "500mg", "Strip of 20", "H"),
    ("Shelcal 500", "Calcium + Vitamin D3", "Torrent", "Elemental Calcium (500mg) + Vitamin D3 (250IU)", "Vitamins & Supplements", "Tablet", "500mg", "Strip of 15", "OTC"),
    ("Allegra 120", "Fexofenadine", "Sanofi", "Fexofenadine (120mg)", "Cold & Allergy", "Tablet", "120mg", "Strip of 10", "H"),
    ("Telma 40", "Telmisartan", "Glenmark", "Telmisartan (40mg)", "Cardiac & BP", "Tablet", "40mg", "Strip of 15", "H"),
]


class Command(BaseCommand):
    help = "Seed MediFind subscription plans, medicine catalog, demo shops, users, and CMS pages."

    def handle(self, *args, **options):
        # 1. Subscription Plans
        plan_map = {}
        for p in PLANS:
            obj, _ = SubscriptionPlan.objects.update_or_create(slug=p["slug"], defaults=p)
            plan_map[obj.slug] = obj
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(plan_map)} subscription plans."))

        # 2. Categories & Medicines
        cat_map = {}
        for idx, (cname, cdesc) in enumerate(CATEGORIES):
            cat, _ = TherapeuticCategory.objects.get_or_create(
                name=cname, defaults={"description": cdesc, "sort_order": idx}
            )
            cat_map[cname] = cat

        med_map = {}
        for name, generic, brand, comp, cname, form, strength, pack, sched in MEDICINES:
            med, _ = MedicineMaster.objects.get_or_create(
                name=name,
                brand=brand,
                defaults={
                    "generic_name": generic,
                    "composition": comp,
                    "category": cat_map[cname],
                    "dosage_form": form,
                    "strength": strength,
                    "pack_size": pack,
                    "schedule_type": sched,
                    "prescription_required": sched != "OTC",
                    "description": f"{name} ({generic}) — {comp}. {pack}.",
                },
            )
            med_map[name] = med
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(med_map)} master medicines."))

        # 3. Demo users
        admin_user, created = User.objects.get_or_create(
            email="admin@medifind.in",
            defaults={
                "full_name": "MediFind Super Admin",
                "phone": "+919000000001",
                "role": User.Role.ADMIN,
                "is_staff": True,
                "is_superuser": True,
                "is_verified": True,
            },
        )
        if created:
            admin_user.set_password("Admin@12345")
            admin_user.save()

        owner1, c1 = User.objects.get_or_create(
            email="apollo.owner@medifind.in",
            defaults={"full_name": "Rajesh Sharma", "phone": "+919000000010", "role": User.Role.SHOPKEEPER, "is_verified": True},
        )
        if c1:
            owner1.set_password("Shop@12345")
            owner1.save()

        owner2, c2 = User.objects.get_or_create(
            email="wellness.owner@medifind.in",
            defaults={"full_name": "Priya Patel", "phone": "+919000000011", "role": User.Role.SHOPKEEPER, "is_verified": True},
        )
        if c2:
            owner2.set_password("Shop@12345")
            owner2.save()

        customer, cc = User.objects.get_or_create(
            email="customer@medifind.in",
            defaults={
                "full_name": "Amit Verma",
                "phone": "+919000000020",
                "role": User.Role.USER,
                "is_verified": True,
                "city": "Bengaluru",
                "pincode": "560038",
                "last_lat": 12.9716,
                "last_lng": 77.5946,
            },
        )
        if cc:
            customer.set_password("User@12345")
            customer.save()

        # 4. Demo approved shops (Bengaluru coordinates)
        shop1, _ = MedicalShop.objects.get_or_create(
            license_no="KA-BLR-2026-001",
            defaults={
                "owner": owner1,
                "name": "Sri Lakshmi Medicals",
                "address": "100 Feet Road, Indiranagar, Bengaluru",
                "city": "Bengaluru",
                "state": "Karnataka",
                "pincode": "560038",
                "lat": 12.9784,
                "lng": 77.6408,
                "phone": "+918041234567",
                "whatsapp": "+919000000010",
                "status": MedicalShop.Status.APPROVED,
                "verified_by": admin_user,
                "verified_at": timezone.now(),
            },
        )
        activate_subscription(shop1, plan_map["premium"], payment_id="seed_premium_1")

        shop2, _ = MedicalShop.objects.get_or_create(
            license_no="KA-BLR-2026-002",
            defaults={
                "owner": owner2,
                "name": "Wellness Care Pharmacy",
                "address": "MG Road, Bengaluru",
                "city": "Bengaluru",
                "state": "Karnataka",
                "pincode": "560001",
                "lat": 12.9756,
                "lng": 77.6066,
                "phone": "+918041234999",
                "status": MedicalShop.Status.APPROVED,
                "verified_by": admin_user,
                "verified_at": timezone.now(),
            },
        )
        assign_free_trial(shop2)

        # 5. Inventory & offers
        for mname, p1, m1, p2, m2 in [
            ("Dolo 650", "28.00", "34.00", "30.00", "34.00"),
            ("Crocin Advance", "18.00", "22.00", "20.00", "22.00"),
            ("Augmentin 625 Duo", "185.00", "223.00", "195.00", "223.00"),
            ("Azithral 500", "105.00", "132.00", "115.00", "132.00"),
            ("Shelcal 500", "118.00", "144.00", "125.00", "144.00"),
        ]:
            ShopInventory.objects.get_or_create(
                shop=shop1,
                medicine=med_map[mname],
                defaults={
                    "price": Decimal(p1),
                    "mrp": Decimal(m1),
                    "stock_status": ShopInventory.StockStatus.IN_STOCK,
                    "stock_qty": 40,
                    "offer_text": "Flat discount on counter purchase",
                },
            )
            ShopInventory.objects.get_or_create(
                shop=shop2,
                medicine=med_map[mname],
                defaults={
                    "price": Decimal(p2),
                    "mrp": Decimal(m2),
                    "stock_status": ShopInventory.StockStatus.IN_STOCK,
                    "stock_qty": 15,
                },
            )

        ShopOffer.objects.get_or_create(
            shop=shop1,
            title="5% extra off on purchases above ₹500",
            defaults={
                "description": "Valid on walk-in purchases at our Indiranagar branch.",
                "discount_pct": Decimal("5.00"),
                "min_order_value": Decimal("500.00"),
                "is_banner": True,
            },
        )
        Review.objects.get_or_create(
            user=customer,
            shop=shop1,
            defaults={"rating": 5, "comment": "Accurate pricing and friendly pharmacist!"},
        )

        # 6. CMS Pages
        for ptype, title, body in [
            ("faq", "Can I buy medicines online on MediFind?", "No. MediFind helps you find nearby medical shops, compare prices, and visit the shop directly to buy."),
            ("terms", "Terms of Service", "MediFind is a price-discovery platform connecting customers with licensed physical pharmacies."),
            ("privacy", "Privacy Policy", "Your location is used solely to show nearby medical shops and compute distances."),
        ]:
            ContentPage.objects.get_or_create(
                page_type=ptype,
                title=title,
                defaults={"body": body, "is_published": True},
            )

        self.stdout.write(self.style.SUCCESS("MediFind seed completed successfully!"))
