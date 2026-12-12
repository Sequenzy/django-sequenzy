"""Transactional email delivery for Django."""

from html import escape

import httpx
import django.conf
from django.core.mail.backends.base import BaseEmailBackend
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.validators import validate_email


class DeliveryError(Exception):
    """The provider did not accept a message."""


def _payload(message):
    alternatives = getattr(message, "alternatives", [])
    if (
        message.attachments
        or message.extra_headers
        or len(message.reply_to) > 1
        or not message.to
        or message.content_subtype not in ("plain", "html")
        or len(alternatives) > 1
        or (alternatives and alternatives[0][1] != "text/html")
    ):
        raise ValueError("Unsupported Sequenzy message structure")
    if (
        not message.from_email
        or not message.subject
        or not str(message.subject).strip()
        or isinstance(message.body, bytes)
        or (alternatives and isinstance(alternatives[0][0], bytes))
    ):
        raise ValueError("Provide a sender, subject and text or HTML strings")
    try:
        for address in [*message.recipients(), *message.reply_to]:
            validate_email(str(address))
    except ValidationError:
        raise ValueError("Use bare recipient addresses") from None
    if not (alternatives[0][0] if alternatives else message.body):
        raise ValueError("A message body is required")
    if alternatives:
        body = str(alternatives[0][0])
    elif message.content_subtype == "html":
        body = str(message.body)
    else:
        text = escape(str(message.body)).replace("{", "&#123;").replace("}", "&#125;")
        body = '<pre style="white-space:pre-wrap">' + text + "</pre>"
    payload = {
        "from": str(message.from_email),
        "to": list(map(str, message.to)),
        "subject": str(message.subject),
        "body": body,
    }
    for field in ("cc", "bcc"):
        addresses = getattr(message, field)
        if addresses:
            payload[field] = list(map(str, addresses))
    if message.reply_to:
        payload["replyTo"] = str(message.reply_to[0])
    return payload


class EmailBackend(BaseEmailBackend):
    def __init__(self, fail_silently=False, *, api_key=None, timeout=10, **kwargs):
        super().__init__(**kwargs)
        self.fail_silently = fail_silently
        self.api_key = (
            api_key or getattr(django.conf.settings, "SEQUENZY_API_KEY", None) or ""
        ).strip()
        if not self.api_key:
            raise ImproperlyConfigured("Set SEQUENZY_API_KEY")
        self.timeout = timeout

    def send_messages(self, email_messages):
        sent = 0
        with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
            for message in email_messages:
                if not message.recipients():
                    continue
                try:
                    response = client.post(
                        "https://api.sequenzy.com/api/v1/transactional/send",
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        json=_payload(message),
                    )
                    if not response.is_success:
                        raise DeliveryError(
                            f"Sequenzy returned HTTP {response.status_code}"
                        )
                    try:
                        result = response.json()
                    except ValueError:
                        raise DeliveryError("Invalid Sequenzy response") from None
                    if (
                        not isinstance(result, dict)
                        or result.get("success") is not True
                        or not result.get("emailSendId")
                    ):
                        raise DeliveryError("Missing Sequenzy delivery confirmation")
                except httpx.HTTPError:
                    if not self.fail_silently:
                        raise DeliveryError("Sequenzy connection failed") from None
                except (ValueError, DeliveryError):
                    if not self.fail_silently:
                        raise
                else:
                    sent += 1
        return sent
