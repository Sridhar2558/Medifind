import factory
from decimal import Decimal
from django.utils import timezone
from datetime import timedelta

from apps.accounts.models import User
from apps.medicines.models import MedicineMaster, TherapeuticCategory
from apps.shops.models import MedicalShop, ShopInventory
from apps.subscriptions.models import ShopSubscription, SubscriptionPlan


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    email = factory.Sequence(lambda n: f"user{n}@medifind.test")
    phone = factory.Sequence(lambda n: f"+91980000{n:04d}")
    full_name = factory.Faker("name")
    role = User.Role.USER
    is_verified = True

    @factory.post_generation
    def password(self, create, extracted, **kwargs):
        self.set_password(extracted or "TestPass@123")
        if create:
            self.save(update_fields=["password"])


class ShopkeeperFactory(UserFactory):
    email = factory.Sequence(lambda n: f"shopkeeper{n}@medifind.test")
    role = User.Role.SHOPKEEPER


class AdminFactory(UserFactory):
    email = factory.Sequence(lambda n: f"admin{n}@medifind.test")
    role = User.Role.ADMIN
    is_staff = True
    is_superuser = True


class CategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TherapeuticCategory

    name = factory.Sequence(lambda n: f"Category {n}")


class MedicineFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MedicineMaster

    name = factory.Sequence(lambda n: f"Dolo Test {n}")
    generic_name = "Paracetamol"
    brand = factory.Sequence(lambda n: f"Brand{n}")
    composition = "Paracetamol (650mg)"
    category = factory.SubFactory(CategoryFactory)
    strength = "650mg"
    schedule_type = MedicineMaster.ScheduleType.OTC


class PlanFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SubscriptionPlan

    name = factory.Sequence(lambda n: f"Plan {n}")
    slug = factory.Sequence(lambda n: f"plan-{n}")
    price = Decimal("999.00")
    duration_days = 30
    billing_cycle = SubscriptionPlan.BillingCycle.MONTHLY
    max_products = None
    max_staff = 2
    max_offer_banners = 2
    search_priority_boost = 1
    features = factory.LazyFunction(lambda: ["basic_listing", "analytics", "verified_badge"])


class ShopFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MedicalShop

    owner = factory.SubFactory(ShopkeeperFactory)
    name = factory.Sequence(lambda n: f"Test Medical Shop {n}")
    license_no = factory.Sequence(lambda n: f"LIC-2026-{n:05d}")
    address = "123 MG Road, Bengaluru"
    city = "Bengaluru"
    state = "Karnataka"
    pincode = "560001"
    lat = 12.9716
    lng = 77.5946
    phone = "+918012345678"
    status = MedicalShop.Status.APPROVED


class InventoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ShopInventory

    shop = factory.SubFactory(ShopFactory)
    medicine = factory.SubFactory(MedicineFactory)
    price = Decimal("25.00")
    mrp = Decimal("30.00")
    stock_status = ShopInventory.StockStatus.IN_STOCK
    stock_qty = 20
    is_available = True


class SubscriptionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ShopSubscription

    shop = factory.SubFactory(ShopFactory)
    plan = factory.SubFactory(PlanFactory)
    start_date = factory.LazyFunction(timezone.now)
    end_date = factory.LazyFunction(lambda: timezone.now() + timedelta(days=30))
    status = ShopSubscription.Status.ACTIVE
