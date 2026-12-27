"""Settings from the environment. Secrets have no defaults: a missing one stops the API."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _need(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise RuntimeError(f"{name} is not set (see api/.env.example)")
    return value


@dataclass(frozen=True)
class Settings:
    database_url: str  # as the epinet_api login role, never the owner
    jwt_secret: str
    gate_user: str  # HTTP Basic-Auth in front of the whole demo
    gate_password: str
    user_password: str  # shared by every mock account
    token_minutes: int = 60
    reports_per_hour: int = 5  # per IP address
    lookups_per_hour: int = 20
    web_dir: str | None = None  # the built screens (demo-web/out); none means API only
    basemap_dir: str | None = None  # holds sri-lanka.pmtiles and .json (epinet-api basemap)
    captcha_site_key: str | None = None  # Cloudflare Turnstile; none means no check
    captcha_secret: str | None = None

    @classmethod
    def from_env(cls) -> Settings:
        secret = _need("DEMO_JWT_SECRET")
        if len(secret) < 32:
            raise RuntimeError("DEMO_JWT_SECRET must be at least 32 characters")
        return cls(
            database_url=_need("API_DATABASE_URL"),
            jwt_secret=secret,
            gate_user=_need("DEMO_GATE_USER"),
            gate_password=_need("DEMO_GATE_PASSWORD"),
            user_password=_need("DEMO_USER_PASSWORD"),
            reports_per_hour=int(os.environ.get("DEMO_REPORTS_PER_HOUR", "5")),
            lookups_per_hour=int(os.environ.get("DEMO_LOOKUPS_PER_HOUR", "20")),
            web_dir=os.environ.get("DEMO_WEB_DIR") or None,
            basemap_dir=os.environ.get("DEMO_BASEMAP_DIR") or None,
            captcha_site_key=os.environ.get("DEMO_TURNSTILE_SITE_KEY") or None,
            captcha_secret=os.environ.get("DEMO_TURNSTILE_SECRET") or None,
        )
