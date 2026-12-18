import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import unittest

from backend.app.services.gemini import (
    GeminiProviderError,
    GeminiTimeoutError,
    GeminiUnavailableError,
    generate_reply,
)


class GeminiServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_generate_reply_uses_official_async_sdk_and_context(self) -> None:
        generate_content = AsyncMock(return_value=SimpleNamespace(text="  Helpful reply.  "))
        close = AsyncMock()
        client = SimpleNamespace(
            aio=SimpleNamespace(
                models=SimpleNamespace(generate_content=generate_content),
                aclose=close,
            )
        )
        with (
            patch.dict(
                os.environ,
                {
                    "GEMINI_API_KEY": "mock-api-key-not-a-real-credential",
                    "GEMINI_MODEL": "gemini-test-model",
                    "GEMINI_TIMEOUT_SECONDS": "7",
                },
            ),
            patch("backend.app.services.gemini._create_client", return_value=client) as factory,
        ):
            reply = await generate_reply(
                "Can you help?",
                history=(("user", "Earlier question"), ("model", "Earlier answer")),
                knowledge_context=["Approved support instructions."],
            )

        self.assertEqual(reply, "Helpful reply.")
        factory.assert_called_once_with("mock-api-key-not-a-real-credential", 7)
        call = generate_content.await_args.kwargs
        self.assertEqual(call["model"], "gemini-test-model")
        self.assertEqual(
            [(item.role, item.parts[0].text) for item in call["contents"]],
            [
                ("user", "Earlier question"),
                ("model", "Earlier answer"),
                ("user", "Can you help?"),
            ],
        )
        self.assertIn("Approved support instructions.", call["config"].system_instruction)
        self.assertIn("do not", call["config"].system_instruction)
        close.assert_awaited_once()

    async def test_missing_api_key_fails_before_client_is_created(self) -> None:
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": ""}),
            patch("backend.app.services.gemini._create_client") as factory,
        ):
            with self.assertRaisesRegex(GeminiUnavailableError, "GEMINI_API_KEY"):
                await generate_reply("Hello", history=())

        factory.assert_not_called()

    async def test_provider_timeout_is_classified_and_client_closed(self) -> None:
        generate_content = AsyncMock(side_effect=TimeoutError())
        close = AsyncMock()
        client = SimpleNamespace(
            aio=SimpleNamespace(
                models=SimpleNamespace(generate_content=generate_content),
                aclose=close,
            )
        )
        with (
            patch.dict(
                os.environ,
                {
                    "GEMINI_API_KEY": "mock-api-key-not-a-real-credential",
                    "GEMINI_MODEL": "gemini-test-model",
                },
            ),
            patch("backend.app.services.gemini._create_client", return_value=client),
        ):
            with self.assertRaises(GeminiTimeoutError):
                await generate_reply("Hello", history=())

        close.assert_awaited_once()

    async def test_provider_errors_are_sanitized_and_empty_text_is_not_a_reply(self) -> None:
        provider_error = RuntimeError("sensitive customer content should not be surfaced")
        generate_content = AsyncMock(side_effect=provider_error)
        close = AsyncMock()
        client = SimpleNamespace(
            aio=SimpleNamespace(
                models=SimpleNamespace(generate_content=generate_content),
                aclose=close,
            )
        )
        with (
            patch.dict(
                os.environ,
                {
                    "GEMINI_API_KEY": "mock-api-key-not-a-real-credential",
                    "GEMINI_MODEL": "gemini-test-model",
                },
            ),
            patch("backend.app.services.gemini._create_client", return_value=client),
        ):
            with self.assertRaises(GeminiProviderError) as caught:
                await generate_reply("Private message", history=())

        self.assertNotIn("sensitive customer content", str(caught.exception))
        close.assert_awaited_once()

        empty_client = SimpleNamespace(
            aio=SimpleNamespace(
                models=SimpleNamespace(
                    generate_content=AsyncMock(return_value=SimpleNamespace(text=None))
                ),
                aclose=AsyncMock(),
            )
        )
        with (
            patch.dict(
                os.environ,
                {
                    "GEMINI_API_KEY": "mock-api-key-not-a-real-credential",
                    "GEMINI_MODEL": "gemini-test-model",
                },
            ),
            patch("backend.app.services.gemini._create_client", return_value=empty_client),
        ):
            with self.assertRaises(GeminiProviderError):
                await generate_reply("Private message", history=())

        empty_client.aio.aclose.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
