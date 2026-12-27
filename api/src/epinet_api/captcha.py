"""Cloudflare Turnstile: a check that a report without an account comes from a person.

The report form shows Cloudflare's widget, which gives the browser a token. The API sends
the token to Cloudflare with the secret key and stores the report only if Cloudflare says
it is good. A token works once and for 5 minutes. People signed in as citizens skip it:
their account already limits them.

The demo uses Cloudflare's public test keys (api/.env.example). They always pass and are
not secret; a real deployment would put its own keys in api/.env. With no secret set the
check is off, which the tests and an offline viva demo need; /api/v1/demo/captcha then says
so, and the form shows no widget.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
MAX_TOKEN = 2048
TEST_SITE_KEY = "1x00000000000000000000AA"  # always passes, shows the widget
TEST_SECRET = "1x0000000000000000000000000000000AA"  # always passes, takes the dummy token


class CaptchaUnavailable(RuntimeError):
    """Cloudflare could not be asked: not the visitor's fault."""


def verify(secret: str, token: str, timeout: float = 8.0) -> bool:
    """True if Cloudflare accepts the token. The visitor's IP address is not sent."""
    if not token or len(token) > MAX_TOKEN:
        return False
    body = urllib.parse.urlencode({"secret": secret, "response": token}).encode()
    request = urllib.request.Request(SITEVERIFY, data=body, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            answer = json.load(response)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise CaptchaUnavailable(str(exc)) from exc
    return answer.get("success") is True
