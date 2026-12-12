import unittest
from unittest.mock import patch

import django
import httpx
from django.conf import settings
from django.core.mail import EmailMessage, EmailMultiAlternatives
from django_sequenzy import EmailBackend, DeliveryError

backend = "django_sequenzy.EmailBackend"
options = (
    {"MAILERS": {"default": {"BACKEND": backend}}}
    if django.VERSION >= (6, 1)
    else {"EMAIL_BACKEND": backend}
)
settings.configure(
    SEQUENZY_API_KEY="fake", DEFAULT_FROM_EMAIL="from@example.org", **options
)


@patch("httpx.Client.post")
class BackendTests(unittest.TestCase):
    def setUp(self):
        self.mail = EmailMultiAlternatives(
            "Welcome",
            "<a>{{test}}",
            to=["to@example.org"],
            cc=["cc@example.org"],
            bcc=["bcc@example.org"],
            reply_to=["team@example.org"],
        )

    def test_framework_delivery(self, post):
        post.return_value = httpx.Response(
            200, json={"success": True, "emailSendId": "id"}
        )
        self.assertEqual(self.mail.send(), 1)
        payload = post.call_args.kwargs["json"]
        self.assertIn("&lt;a&gt;&#123;", payload["body"])
        self.assertEqual(payload["bcc"], self.mail.bcc)
        self.assertEqual(payload["cc"], self.mail.cc)
        self.assertEqual(payload["replyTo"], self.mail.reply_to[0])
        self.assertEqual(
            post.call_args.kwargs["headers"]["Authorization"], "Bearer fake"
        )
        self.mail.attach_alternative("<b>Hello</b>", "text/html")
        self.assertEqual(self.mail.send(), 1)
        self.assertEqual(post.call_args.kwargs["json"]["body"], "<b>Hello</b>")

    def test_partial_failures(self, post):
        post.side_effect = [
            httpx.Response(302),
            httpx.ConnectError("private"),
            httpx.Response(503),
            httpx.Response(200, json={"success": True, "emailSendId": "id"}),
        ]
        self.assertEqual(
            EmailBackend(fail_silently=True).send_messages(
                [EmailMessage()] + [self.mail] * 4
            ),
            1,
        )
        self.assertEqual(post.call_count, 4)

    def test_strict(self, post):
        post.return_value = httpx.Response(401, text="private")
        with self.assertRaisesRegex(DeliveryError, "HTTP 401$"):
            self.mail.send()
        self.mail.attach("example.txt", "hello", "text/plain")
        with self.assertRaises(ValueError):
            self.mail.send()
        post.assert_called_once()

    def test_invalid_success_and_input(self, post):
        for result in (
            httpx.Response(200, text="proxy"),
            httpx.Response(200, json={"success": False}),
        ):
            post.return_value = result
            with self.assertRaises(DeliveryError):
                self.mail.send()
        for field, value in [
            ("body", b"text"),
            ("subject", ""),
            ("from_email", None),
            ("to", ["a@example.org, b@example.org"]),
        ]:
            mail = EmailMessage("Test", "Hello", to=["to@example.org"])
            setattr(mail, field, value)
            with self.assertRaises(ValueError):
                mail.send()
        self.assertEqual(post.call_count, 2)
