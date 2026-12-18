from html.parser import HTMLParser
from pathlib import Path
import unittest


FRONTEND = Path(__file__).resolve().parents[1]
PAGES = {
    "index.html": "home",
    "login.html": "login",
    "register.html": "register",
    "help.html": "help",
    "chat.html": "chat",
    "track-ticket.html": "ticket",
}


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.page = None
        self.resources = set()
        self.navigation_links = set()
        self.has_favicon = False
        self.has_main = False
        self.has_primary_navigation = False
        self.form_count = 0

    def handle_starttag(self, tag: str, attributes: list[tuple[str, str | None]]) -> None:
        attrs = dict(attributes)
        if tag == "body":
            self.page = attrs.get("data-page")
        if tag == "main":
            self.has_main = True
        if tag == "nav" and attrs.get("aria-label") == "Main navigation":
            self.has_primary_navigation = True
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.resources.add(attrs.get("href"))
        if tag == "link" and attrs.get("rel") == "icon":
            self.has_favicon = attrs.get("href") == "favicon.svg"
        if tag == "script" and attrs.get("type") == "module":
            self.resources.add(attrs.get("src"))
        if tag == "a" and attrs.get("href"):
            self.navigation_links.add(attrs["href"])
        if tag == "form":
            self.form_count += 1


class CustomerPageTests(unittest.TestCase):
    def test_customer_pages_have_shared_assets_and_navigation(self) -> None:
        expected_links = {
            "index.html",
            "help.html",
            "chat.html",
            "track-ticket.html",
            "login.html",
            "register.html",
        }
        for filename, page_name in PAGES.items():
            with self.subTest(page=filename):
                parser = PageParser()
                parser.feed((FRONTEND / filename).read_text(encoding="utf-8"))
                self.assertEqual(parser.page, page_name)
                self.assertTrue(parser.has_main)
                self.assertTrue(parser.has_primary_navigation)
                self.assertTrue(parser.has_favicon)
                self.assertIn("css/styles.css", parser.resources)
                self.assertIn("js/app.mjs", parser.resources)
                self.assertTrue(expected_links.issubset(parser.navigation_links))
        self.assertTrue((FRONTEND / "favicon.svg").is_file())

    def test_auth_forms_use_real_api_and_other_unimplemented_forms_stay_disabled(self) -> None:
        auth_forms = {
            "login.html": 'data-auth-form="login"',
            "register.html": 'data-auth-form="register"',
        }
        for filename, form_attribute in auth_forms.items():
            with self.subTest(page=filename):
                content = (FRONTEND / filename).read_text(encoding="utf-8")
                self.assertIn(form_attribute, content)
                self.assertIn("data-auth-status", content)
                self.assertNotIn("data-unavailable-form", content)

        register = (FRONTEND / "register.html").read_text(encoding="utf-8")
        self.assertIn('name="full_name"', register)
        self.assertIn('minlength="8"', register)
        self.assertIn("Argon2id", register)

        expected_messages = {
            "track-ticket.html": "ticket lookup is being connected",
        }
        for filename, expected_message in expected_messages.items():
            with self.subTest(page=filename):
                content = (FRONTEND / filename).read_text(encoding="utf-8")
                self.assertIn("data-unavailable-form", content)
                self.assertIn(expected_message, content.lower())

    def test_unavailable_features_do_not_claim_fake_records_or_ai_replies(self) -> None:
        chat = (FRONTEND / "chat.html").read_text(encoding="utf-8").lower()
        ticket = (FRONTEND / "track-ticket.html").read_text(encoding="utf-8").lower()
        help_page = (FRONTEND / "help.html").read_text(encoding="utf-8").lower()
        self.assertIn("company-specific information is not available", chat)
        self.assertIn("configured gemini api key", chat)
        self.assertIn("won’t show sample ticket details", ticket)
        self.assertIn("no placeholder answers or made-up articles", help_page)

    def test_chat_page_is_authenticated_and_uses_live_chat_form(self) -> None:
        chat = (FRONTEND / "chat.html").read_text(encoding="utf-8")
        self.assertIn('data-chat-form', chat)
        self.assertIn('data-chat-messages', chat)
        self.assertIn('data-chat-login', chat)
        self.assertIn('data-chat-error', chat)
        self.assertNotIn('data-unavailable-form="AI chat"', chat)
        self.assertNotIn('textarea id="chat-message" name="message" rows="2" placeholder="AI chat is not connected" disabled', chat)
        self.assertIn("authenticated account", chat.lower())


if __name__ == "__main__":
    unittest.main()
