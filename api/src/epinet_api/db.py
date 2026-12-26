"""Database access, always as the caller, so row-level security decides what is visible."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, cast

import psycopg
from psycopg import errors, sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from epinet_api.auth import Caller
from epinet_api.errors import Problem


class Database:
    def __init__(self, url: str, max_size: int = 10) -> None:
        self.pool = ConnectionPool(
            url,
            min_size=1,
            max_size=max_size,
            kwargs={"autocommit": True, "row_factory": dict_row},
            open=True,
        )

    def close(self) -> None:
        self.pool.close()

    @contextmanager
    def as_caller(self, caller: Caller) -> Iterator[psycopg.Connection[dict[str, Any]]]:
        """One transaction with the caller's database role and claims.

        Both are SET LOCAL, so they end with the transaction and never leak to the next
        request that reuses the connection.
        """
        role = "demo_anon" if caller.role == "anon" else "demo_user"
        with self.pool.connection() as pooled, pooled.transaction():
            conn = cast(psycopg.Connection[dict[str, Any]], pooled)
            conn.execute(sql.SQL("set local role {}").format(sql.Identifier(role)))
            conn.execute(
                "select set_config('request.jwt.claims', %s, true)", [json.dumps(caller.claims())]
            )
            try:
                yield conn
            except errors.InsufficientPrivilege as exc:
                # Includes "new row violates row-level security policy".
                raise Problem(403, "The database refused this for your role.") from exc
