"""Private file storage in Supabase."""

from __future__ import annotations

from types import TracebackType
from urllib.parse import quote, urlsplit

import httpx

PAGE_SIZE = 1000


class Bucket:
    """One storage bucket.

    Secret keys go in the 'apikey' header only. Supabase rejects them when the
    client looks like a browser, so this never shares a client with a scraper.
    """

    def __init__(
        self, url: str, key: str, name: str, *, transport: httpx.BaseTransport | None = None
    ) -> None:
        parts = urlsplit(url.strip())
        if parts.scheme != "https" or not parts.netloc:
            raise ValueError("SUPABASE_URL must look like https://<project>.supabase.co")
        self.name = name
        self._client = httpx.Client(
            base_url=f"https://{parts.netloc}/storage/v1",
            headers={"apikey": key.strip()},
            timeout=60,
            transport=transport or httpx.HTTPTransport(retries=3),
        )

    def __enter__(self) -> Bucket:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._client.close()

    def names(self, folder: str = "") -> set[str]:
        """Return the file names directly inside a folder."""
        found: set[str] = set()
        offset = 0
        while True:
            response = self._client.post(
                f"/object/list/{self.name}",
                json={
                    "prefix": folder,
                    "limit": PAGE_SIZE,
                    "offset": offset,
                    "sortBy": {"column": "name", "order": "asc"},
                },
            )
            response.raise_for_status()
            entries = response.json()
            # Folders are listed too, with a null id.
            found.update(entry["name"] for entry in entries if entry["id"])
            if len(entries) < PAGE_SIZE:
                return found
            offset += PAGE_SIZE

    def read(self, path: str) -> bytes:
        response = self._client.get(f"/object/authenticated/{self.name}/{quote(path)}")
        response.raise_for_status()
        return response.content

    def write(self, path: str, content: bytes, content_type: str) -> None:
        response = self._client.post(
            f"/object/{self.name}/{quote(path)}",
            content=content,
            headers={"content-type": content_type, "x-upsert": "true"},
        )
        response.raise_for_status()
