"""Private evidence photos. The database stores a path; people get a short-lived signed link."""

import hashlib
import hmac
import time
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import httpx

from app.core.config import get_settings

BUCKET = "evidence"


class Storage(Protocol):
    def save(self, path: str, data: bytes) -> None: ...
    def load(self, path: str) -> bytes: ...
    def delete(self, paths: list[str]) -> None: ...
    def signed_urls(self, paths: list[str]) -> dict[str, str]: ...


class SupabaseStorage:
    def __init__(self, url: str, key: str, seconds: int):
        self.base, self.seconds = f"{url}/storage/v1", seconds
        self.http = httpx.Client(timeout=20, headers={"apikey": key, "Authorization": f"Bearer {key}"},
                                 transport=httpx.HTTPTransport(retries=2))

    def save(self, path: str, data: bytes) -> None:
        # Upsert: a retried frame writes the same file again instead of failing.
        self.http.post(f"{self.base}/object/{BUCKET}/{path}", content=data,
                       headers={"Content-Type": "image/jpeg", "x-upsert": "true"}).raise_for_status()

    def load(self, path: str) -> bytes:
        return self.http.get(f"{self.base}/object/{BUCKET}/{path}").raise_for_status().content

    def delete(self, paths: list[str]) -> None:
        if paths:
            self.http.request("DELETE", f"{self.base}/object/{BUCKET}", json={"prefixes": paths}).raise_for_status()

    def signed_urls(self, paths: list[str]) -> dict[str, str]:
        if not paths:
            return {}
        answer = self.http.post(f"{self.base}/object/sign/{BUCKET}", json={"expiresIn": self.seconds, "paths": paths})
        answer.raise_for_status()
        return {i["path"]: self.base + i["signedURL"] for i in answer.json() if i.get("signedURL")}


class LocalStorage:
    """Development and tests only. Files are served by GET /api/files with the same kind of signed link."""

    def __init__(self, root: Path, seconds: int):
        self.root, self.seconds = root.resolve(), seconds
        self.root.mkdir(parents=True, exist_ok=True)
        key_file = self.root / ".key"
        if not key_file.exists():
            key_file.write_bytes(hashlib.sha256(str(time.time_ns()).encode()).digest())
        self.key = key_file.read_bytes()

    def _file(self, path: str) -> Path:
        file = (self.root / path).resolve()
        if not file.is_relative_to(self.root) or file.suffix != ".jpg":
            raise ValueError("bad path")
        return file

    def save(self, path: str, data: bytes) -> None:
        file = self._file(path)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)

    def load(self, path: str) -> bytes:
        return self._file(path).read_bytes()

    def delete(self, paths: list[str]) -> None:
        for path in paths:
            self._file(path).unlink(missing_ok=True)

    def sign(self, path: str, expires: int) -> str:
        return hmac.new(self.key, f"{path}:{expires}".encode(), hashlib.sha256).hexdigest()

    def check(self, path: str, expires: int, signature: str) -> bool:
        return time.time() < expires and hmac.compare_digest(self.sign(path, expires), signature)

    def signed_urls(self, paths: list[str]) -> dict[str, str]:
        expires = int(time.time()) + self.seconds
        return {p: f"/api/files?path={p}&expires={expires}&signature={self.sign(p, expires)}" for p in paths}


@lru_cache
def get_storage() -> Storage:
    s = get_settings()
    if s.storage_backend == "local":
        return LocalStorage(s.local_storage_dir, s.signed_url_seconds)
    return SupabaseStorage(s.supabase_url, s.supabase_secret_key, s.signed_url_seconds)


def with_links(items: list[dict], *fields: str) -> list[dict]:
    """Replace stored paths with signed links, in one storage call for the whole page."""
    links = get_storage().signed_urls(sorted({i[f] for i in items for f in fields if i.get(f)}))
    return [{**i, **{f: links.get(i[f]) for f in fields if i.get(f)}} for i in items]
