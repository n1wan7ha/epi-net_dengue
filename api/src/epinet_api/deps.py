"""Shared request helpers: who is calling, the database, and role checks."""

from typing import Annotated

from fastapi import Depends, Request

from epinet_api.auth import ANON, Caller
from epinet_api.db import Database
from epinet_api.errors import Problem


def caller(request: Request) -> Caller:
    """Set by the gate from a valid token; otherwise the anonymous public."""
    found: Caller = getattr(request.state, "caller", ANON)
    return found


def database(request: Request) -> Database:
    found: Database = request.app.state.db
    return found


def ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


Who = Annotated[Caller, Depends(caller)]
Db = Annotated[Database, Depends(database)]


def allow(who: Caller, *roles: str) -> None:
    """401 for the public where a sign-in is needed, 403 for a role that may not act."""
    if who.role in roles:
        return
    if who.role == "anon":
        raise Problem(401, "Sign in first.", {"WWW-Authenticate": "Bearer"})
    raise Problem(403, f"The {who.role} role cannot do this.")
