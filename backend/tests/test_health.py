import unittest

from backend.app.main import health


class HealthEndpointTests(unittest.TestCase):
    def test_health_returns_service_status(self) -> None:
        self.assertEqual(
            health(),
            {"status": "ok", "service": "support-x-api"},
        )


if __name__ == "__main__":
    unittest.main()
