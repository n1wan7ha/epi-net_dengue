"""Who is calling: the demo gate (HTTP Basic-Auth) and the signed tokens of mock users.

The demo signs its own short-lived tokens (HS256) instead of using Supabase Auth, so it
runs with no internet at the viva. The claims have the same shape Supabase uses, and the
database reads them the same way.
"""

from __future__ import annotations

import base64
import binascii
import hmac
import time
from dataclasses import dataclass
from typing import Any

import jwt

from epinet_api.config import Settings

ISSUER = "epinet-demo"
AUDIENCE = "epinet-demo-api"
ROLES = ("anon", "citizen", "phi", "moh_officer", "rdhs", "admin")


@dataclass(frozen=True)
class Caller:
    role: str
    user_id: str | None = None
    moh_id: str | None = None
    district_code: str | None = None

    def claims(self) -> dict[str, Any]:
        """What the database sees as request.jwt.claims."""
        if self.role == "anon":
            return {"app_role": "anon"}
        return {
            "sub": self.user_id,
            "app_role": self.role,
            "moh_id": self.moh_id,
            "district_code": self.district_code,
        }


ANON = Caller("anon")


def same(a: str, b: str) -> bool:
    """Compare secrets in constant time."""
    return hmac.compare_digest(a.encode(), b.encode())


def gate_open(settings: Settings, header: str) -> bool:
    """True for the right Basic-Auth user name and password."""
    try:
        user, _, password = base64.b64decode(header, validate=True).decode().partition(":")
    except (binascii.Error, UnicodeDecodeError):
        return False
    return same(user, settings.gate_user) & same(password, settings.gate_password)


def issue(settings: Settings, caller: Caller) -> str:
    now = int(time.time())
    claims = caller.claims() | {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + settings.token_minutes * 60,
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


def read(settings: Settings, token: str) -> Caller:
    """The caller a token names. Raises jwt.InvalidTokenError when it is not valid."""
    claims = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=["HS256"],
        audience=AUDIENCE,
        issuer=ISSUER,
        options={"require": ["exp", "iat", "iss", "aud", "sub"]},
    )
    role = claims.get("app_role")
    if role not in ROLES or role == "anon":
        raise jwt.InvalidTokenError("unknown role")
    return Caller(role, claims["sub"], claims.get("moh_id"), claims.get("district_code"))
