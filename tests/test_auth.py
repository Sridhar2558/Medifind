import pytest
from apps.accounts.models import User
from apps.accounts.services import issue_otp
from tests.conftest import auth_client


@pytest.mark.django_db
class TestAuthFlows:
    def test_register_and_verify_otp(self, api_client):
        resp = api_client.post(
            "/api/v1/auth/register/",
            {
                "email": "newcust@example.com",
                "phone": "+919988776655",
                "full_name": "New Customer",
                "password": "Password@123",
                "role": "user",
            },
            format="json",
        )
        assert resp.status_code == 201
        assert "access" in resp.data
        assert "refresh" in resp.data

        user = User.objects.get(email="newcust@example.com")
        assert user.is_verified is False

        verify = api_client.post(
            "/api/v1/auth/verify-otp/",
            {"destination": "+919988776655", "code": "123456", "purpose": "verify"},
            format="json",
        )
        assert verify.status_code == 200
        assert verify.data["verified"] is True
        user.refresh_from_db()
        assert user.is_verified is True

    def test_login_with_email_and_phone(self, api_client, customer):
        r1 = api_client.post(
            "/api/v1/auth/login/",
            {"email": customer.email, "password": "TestPass@123"},
            format="json",
        )
        assert r1.status_code == 200
        assert "access" in r1.data

        r2 = api_client.post(
            "/api/v1/auth/login/",
            {"phone": customer.phone, "password": "TestPass@123"},
            format="json",
        )
        assert r2.status_code == 200
        assert "access" in r2.data

    def test_request_otp_and_invalid_code_rejected(self, api_client, customer):
        r = api_client.post(
            "/api/v1/auth/request-otp/",
            {"destination": customer.phone, "channel": "phone", "purpose": "login"},
            format="json",
        )
        assert r.status_code == 200

        bad = api_client.post(
            "/api/v1/auth/verify-otp/",
            {"destination": customer.phone, "code": "000000", "purpose": "login"},
            format="json",
        )
        assert bad.status_code == 400

    def test_me_profile_update(self, customer):
        client = auth_client(customer)
        resp = client.patch(
            "/api/v1/auth/me/",
            {"city": "Mumbai", "pincode": "400001", "fcm_token": "fcm-tok-123"},
            format="json",
        )
        assert resp.status_code == 200
        assert resp.data["city"] == "Mumbai"
        assert resp.data["fcm_token"] == "fcm-tok-123"
        # Role must stay immutable via /me/
        resp2 = client.patch("/api/v1/auth/me/", {"role": "admin"}, format="json")
        assert resp2.data["role"] == "user"

    def test_jwt_refresh_rotation(self, api_client, customer):
        login = api_client.post(
            "/api/v1/auth/login/",
            {"email": customer.email, "password": "TestPass@123"},
            format="json",
        )
        refresh_token = login.data["refresh"]
        ref = api_client.post("/api/v1/auth/refresh/", {"refresh": refresh_token}, format="json")
        assert ref.status_code == 200
        assert "access" in ref.data
        assert ref.data["refresh"] != refresh_token
