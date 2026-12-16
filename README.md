# Sequenzy for Django

Send Django mail through the [Sequenzy](https://www.sequenzy.com) transactional API. You need Python 3.10 or later, Django 5.2 or 6.x, a verified sender and a server-side key with transactional send access. Install from [PyPI](https://pypi.org/project/django-sequenzy/):

```sh
pip install django-sequenzy
```

Add the following to your settings and supply the key through your secret manager.

```python
import os

SEQUENZY_API_KEY = os.environ["SEQUENZY_API_KEY"]
DEFAULT_FROM_EMAIL = "hello@example.com"  # Replace with your verified sender.
EMAIL_BACKEND = "django_sequenzy.EmailBackend"  # Django 5.2 and 6.0
```

On Django 6.1 replace the EMAIL_BACKEND line with this setting.

```python
MAILERS = {"default": {"BACKEND": "django_sequenzy.EmailBackend"}}
```

Your existing Django calls use the configured backend. This example sends a real message when configured.

```python
from django.core.mail import send_mail

send_mail("Welcome", "Your workspace is ready.", None, ["you@example.com"])
```

Plain text is escaped and delivered as HTML. With EmailMultiAlternatives, the HTML alternative takes precedence. You can use multiple To, Cc and Bcc addresses and one Reply-To. Use bare email addresses. Attachments, extra headers, Cc-only or Bcc-only mail and other MIME alternatives raise ValueError. Recipientless messages are skipped.

Each accepted API request counts as one message. A failure raises DeliveryError unless you explicitly construct EmailBackend(fail_silently=True), which skips failed messages. Earlier successes in a batch cannot be rolled back. Avoid automatically retrying the whole batch. The default HTTP timeout is 10 seconds.

## Development

Install the checkout with `python -m pip install -e .` in a virtual environment and run `python -m unittest test_backend`. Tests mock HTTP. See the [API documentation](https://docs.sequenzy.com).
