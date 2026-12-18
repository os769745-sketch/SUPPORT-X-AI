import os
from unittest.mock import AsyncMock, patch
import unittest

import httpx
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.chat import chat_rate_limiter
from backend.app.api.dependencies import get_db
from backend.app.db.base import Base
from backend.app.main import app
from backend.app.models import ChatConversation, ChatMessage, User
from backend.app.services.gemini import (
    GeminiProviderError,
    GeminiTimeoutError,
    GeminiUnavailableError,
)


class CustomerChatTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.environment = patch.dict(
            os.environ,
            {
                "JWT_SECRET_KEY": "unit-test-secret-key-that-is-at-least-32-bytes",
                "GEMINI_API_KEY": "mock-api-key-not-a-real-credential",
                "GEMINI_MODEL": "gemini-test-model",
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
        chat_rate_limiter.clear()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )
        self.generate_reply = patch(
            "backend.app.api.chat.gemini.generate_reply",
            new_callable=AsyncMock,
            return_value="I can help with that.",
        )
        self.mock_generate_reply = self.generate_reply.start()
        self.token = await self._register_and_login("customer@example.com")
        self.headers = {"Authorization": f"Bearer {self.token}"}

    async def asyncTearDown(self) -> None:
        self.generate_reply.stop()
        await self.client.aclose()
        app.dependency_overrides.clear()
        chat_rate_limiter.clear()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()
        self.environment.stop()

    async def _register_and_login(self, email: str) -> str:
        registration = await self.client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "full_name": "Chat Customer",
                "password": "a-secure-passphrase-9",
            },
        )
        self.assertEqual(registration.status_code, 201)
        login = await self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "a-secure-passphrase-9"},
        )
        self.assertEqual(login.status_code, 200)
        return login.json()["access_token"]

    def _count_conversations(self) -> int:
        with self.session_factory() as session:
            return session.scalar(select(func.count()).select_from(ChatConversation))

    async def test_authenticated_message_is_sent_to_gemini_and_persisted_as_context(self) -> None:
        response = await self.client.post(
            "/api/v1/chat",
            json={"message": "  Where can I find help?  "},
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["reply"], "I can help with that.")
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(self.mock_generate_reply.await_args.args[0], "Where can I find help?")
        self.assertEqual(self.mock_generate_reply.await_args.kwargs["history"], ())
        conversation_id = response.json()["conversation_id"]
        self.assertEqual(self._count_conversations(), 1)

        follow_up = await self.client.post(
            "/api/v1/chat",
            json={
                "conversation_id": conversation_id,
                "message": "Can you repeat that?",
            },
            headers=self.headers,
        )
        self.assertEqual(follow_up.status_code, 200)
        self.assertEqual(
            self.mock_generate_reply.await_args.kwargs["history"],
            (
                ("user", "Where can I find help?"),
                ("model", "I can help with that."),
            ),
        )

        history = await self.client.get(
            f"/api/v1/chat/{conversation_id}",
            headers=self.headers,
        )
        self.assertEqual(history.status_code, 200)
        self.assertEqual(
            [message["role"] for message in history.json()["messages"]],
            ["user", "model", "user", "model"],
        )

    async def test_chat_requires_authentication_and_does_not_call_gemini(self) -> None:
        response = await self.client.post("/api/v1/chat", json={"message": "Hello"})

        self.assertEqual(response.status_code, 401)
        self.mock_generate_reply.assert_not_awaited()
        self.assertEqual(self._count_conversations(), 0)

    async def test_conversations_cannot_be_read_or_continued_by_another_customer(self) -> None:
        first = await self.client.post(
            "/api/v1/chat",
            json={"message": "My message"},
            headers=self.headers,
        )
        second_token = await self._register_and_login("second@example.com")
        second_headers = {"Authorization": f"Bearer {second_token}"}
        conversation_id = first.json()["conversation_id"]

        read = await self.client.get(
            f"/api/v1/chat/{conversation_id}",
            headers=second_headers,
        )
        send = await self.client.post(
            "/api/v1/chat",
            json={"conversation_id": conversation_id, "message": "Read their messages"},
            headers=second_headers,
        )

        self.assertEqual(read.status_code, 404)
        self.assertEqual(send.status_code, 404)
        self.assertEqual(self.mock_generate_reply.await_count, 1)

    async def test_invalid_messages_are_rejected_before_provider_call(self) -> None:
        empty = await self.client.post(
            "/api/v1/chat",
            json={"message": "   "},
            headers=self.headers,
        )
        too_long = await self.client.post(
            "/api/v1/chat",
            json={"message": "x" * 3001},
            headers=self.headers,
        )
        extra_field = await self.client.post(
            "/api/v1/chat",
            json={"message": "Hello", "role": "model"},
            headers=self.headers,
        )

        self.assertEqual(empty.status_code, 422)
        self.assertEqual(too_long.status_code, 422)
        self.assertEqual(extra_field.status_code, 422)
        self.mock_generate_reply.assert_not_awaited()

    async def test_gemini_timeout_and_provider_errors_return_errors_without_fake_replies(self) -> None:
        self.mock_generate_reply.side_effect = [
            GeminiTimeoutError(),
            GeminiProviderError(),
        ]
        timeout = await self.client.post(
            "/api/v1/chat",
            json={"message": "First attempt"},
            headers=self.headers,
        )
        provider_error = await self.client.post(
            "/api/v1/chat",
            json={"message": "Second attempt"},
            headers=self.headers,
        )

        self.assertEqual(timeout.status_code, 504)
        self.assertEqual(timeout.headers["retry-after"], "2")
        self.assertEqual(provider_error.status_code, 503)
        self.assertEqual(provider_error.headers["retry-after"], "5")
        self.assertEqual(self._count_conversations(), 0)
        with self.session_factory() as session:
            self.assertEqual(session.scalar(select(func.count()).select_from(ChatMessage)), 0)

    async def test_chat_rate_limit_is_per_customer_and_returns_retry_after(self) -> None:
        responses = []
        for index in range(11):
            responses.append(
                await self.client.post(
                    "/api/v1/chat",
                    json={"message": f"Message {index}"},
                    headers=self.headers,
                )
            )

        self.assertTrue(all(response.status_code == 200 for response in responses[:10]))
        self.assertEqual(responses[10].status_code, 429)
        self.assertGreaterEqual(int(responses[10].headers["retry-after"]), 1)
        self.assertEqual(self.mock_generate_reply.await_count, 10)

    async def test_missing_gemini_configuration_returns_unavailable_without_storing_messages(self) -> None:
        self.mock_generate_reply.side_effect = GeminiUnavailableError(
            "GEMINI_API_KEY is not configured."
        )
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            response = await self.client.post(
                "/api/v1/chat",
                json={"message": "Is the AI ready?"},
                headers=self.headers,
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn("GEMINI_API_KEY", response.json()["detail"])
        self.assertEqual(self._count_conversations(), 0)

    async def test_empty_knowledge_context_is_passed_through_retrieval_extension_point(self) -> None:
        with patch(
            "backend.app.api.chat.retrieve_knowledge_context",
            new_callable=AsyncMock,
            return_value=["Refunds are handled by the support team."],
        ) as retrieve:
            response = await self.client.post(
                "/api/v1/chat",
                json={"message": "How do refunds work?"},
                headers=self.headers,
            )

        self.assertEqual(response.status_code, 200)
        retrieve.assert_awaited_once_with("How do refunds work?", customer_id=1)
        self.assertEqual(
            self.mock_generate_reply.await_args.kwargs["knowledge_context"],
            ["Refunds are handled by the support team."],
        )


if __name__ == "__main__":
    unittest.main()
