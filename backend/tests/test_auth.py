import os
from unittest.mock import patch
import unittest

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.dependencies import get_db
from backend.app.db.base import Base
from backend.app.main import app
from backend.app.models import CustomerProfile, User


class CustomerAuthenticationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.environment = patch.dict(
            os.environ,
            {
                "JWT_SECRET_KEY": "unit-test-secret-key-that-is-at-least-32-bytes",
                "JWT_ACCESS_TOKEN_MINUTES": "15",
            },
        )
        self.environment.start()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)

        def override_get_db():
            with self.session_factory() as session:
                yield session

        app.dependency_overrides[get_db] = override_get_db
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()
        self.environment.stop()

    async def register_customer(
        self, email: str = "customer@example.com", full_name: str = "Riley Customer"
    ):
        return await self.client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "full_name": full_name,
                "password": "a-secure-passphrase-9",
            },
        )

    async def login_customer(
        self,
        email: str = "customer@example.com",
        password: str = "a-secure-passphrase-9",
    ):
        return await self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )

    async def test_registration_creates_customer_profile_and_argon2_hash(self) -> None:
        response = await self.register_customer("  CUSTOMER@EXAMPLE.COM  ", "  Riley Customer  ")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["email"], "customer@example.com")
        self.assertEqual(response.json()["full_name"], "Riley Customer")
        self.assertNotIn("password", response.json())
        self.assertNotIn("password_hash", response.json())
        self.assertEqual(response.headers["cache-control"], "no-store")

        with self.session_factory() as session:
            user = session.scalar(select(User).where(User.email == "customer@example.com"))
            profile = session.get(CustomerProfile, user.id)
            self.assertTrue(user.password_hash.startswith("$argon2id$"))
            self.assertNotEqual(user.password_hash, "a-secure-passphrase-9")
            self.assertEqual(profile.full_name, "Riley Customer")

    async def test_duplicate_email_is_rejected_case_insensitively(self) -> None:
        self.assertEqual((await self.register_customer()).status_code, 201)
        response = await self.register_customer("CUSTOMER@example.com")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json()["detail"],
            "An account with this email already exists.",
        )

    async def test_registration_validates_email_name_and_password(self) -> None:
        invalid_email = await self.client.post(
            "/api/v1/auth/register",
            json={"email": "not-an-email", "full_name": "Riley", "password": "long-enough-password"},
        )
        short_password = await self.client.post(
            "/api/v1/auth/register",
            json={"email": "riley@example.com", "full_name": "Riley", "password": "short"},
        )
        blank_name = await self.client.post(
            "/api/v1/auth/register",
            json={"email": "riley@example.com", "full_name": "   ", "password": "long-enough-password"},
        )

        self.assertEqual(invalid_email.status_code, 422)
        self.assertEqual(short_password.status_code, 422)
        self.assertEqual(blank_name.status_code, 422)

    async def test_login_returns_short_lived_bearer_token_and_profile_is_owned_by_token(self) -> None:
        self.assertEqual((await self.register_customer()).status_code, 201)
        self.assertEqual(
            (await self.register_customer("another@example.com", "Another Customer")).status_code,
            201,
        )
        login = await self.login_customer()

        self.assertEqual(login.status_code, 200)
        token = login.json()["access_token"]
        self.assertEqual(login.json()["token_type"], "bearer")
        self.assertLessEqual(login.json()["expires_in"], 60 * 60)
        self.assertEqual(login.headers["cache-control"], "no-store")

        profile = await self.client.get(
            "/api/v1/customers/me",
            headers={"Authorization": f"Bearer {token}"},
            params={"user_id": 2},
        )
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json()["email"], "customer@example.com")
        self.assertEqual(profile.json()["full_name"], "Riley Customer")

    async def test_invalid_credentials_use_the_same_unauthorized_response(self) -> None:
        self.assertEqual((await self.register_customer()).status_code, 201)
        wrong_password = await self.login_customer(password="incorrect-password")
        unknown_email = await self.login_customer("missing@example.com", "incorrect-password")

        self.assertEqual(wrong_password.status_code, 401)
        self.assertEqual(unknown_email.status_code, 401)
        self.assertEqual(wrong_password.json()["detail"], unknown_email.json()["detail"])

    async def test_profile_requires_a_valid_bearer_token(self) -> None:
        missing = await self.client.get("/api/v1/customers/me")
        malformed = await self.client.get(
            "/api/v1/customers/me",
            headers={"Authorization": "Bearer not-a-jwt"},
        )

        self.assertEqual(missing.status_code, 401)
        self.assertEqual(malformed.status_code, 401)
        self.assertEqual(missing.headers["www-authenticate"], "Bearer")
        self.assertEqual(malformed.headers["www-authenticate"], "Bearer")

    async def test_cors_allows_customer_auth_requests_from_local_frontend(self) -> None:
        response = await self.client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            "http://localhost:5173",
        )
        self.assertIn("POST", response.headers["access-control-allow-methods"])
        self.assertIn("authorization", response.headers["access-control-allow-headers"].lower())

    async def test_logout_revokes_token_and_is_idempotent(self) -> None:
        self.assertEqual((await self.register_customer()).status_code, 201)
        token = (await self.login_customer()).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        self.assertEqual((await self.client.get("/api/v1/customers/me", headers=headers)).status_code, 200)
        logout = await self.client.post("/api/v1/auth/logout", headers=headers)
        repeated_logout = await self.client.post("/api/v1/auth/logout", headers=headers)
        profile_after_logout = await self.client.get("/api/v1/customers/me", headers=headers)

        self.assertEqual(logout.status_code, 204)
        self.assertEqual(repeated_logout.status_code, 204)
        self.assertEqual(profile_after_logout.status_code, 401)

    async def test_auth_endpoints_report_missing_database_configuration(self) -> None:
        app.dependency_overrides.clear()
        with patch.dict(os.environ, {"DATABASE_URL": ""}):
            response = await self.register_customer()

        self.assertEqual(response.status_code, 503)
        self.assertIn("DATABASE_URL", response.json()["detail"])

    async def test_login_requires_a_long_jwt_signing_secret(self) -> None:
        self.assertEqual((await self.register_customer()).status_code, 201)
        with patch.dict(os.environ, {"JWT_SECRET_KEY": "too-short"}):
            response = await self.login_customer()

        self.assertEqual(response.status_code, 503)
        self.assertIn("JWT_SECRET_KEY", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
