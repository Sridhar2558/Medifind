import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from tests.factories import AdminFactory, ShopkeeperFactory, UserFactory


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def customer(db):
    return UserFactory()


@pytest.fixture
def shopkeeper(db):
    return ShopkeeperFactory()


@pytest.fixture
def admin_user(db):
    return AdminFactory()


def auth_client(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client
