"""Minimal client for Supabase Storage's REST API."""
from urllib.parse import quote

import httpx


class StorageError(RuntimeError):
    pass


class SupabaseStorage:
    def __init__(self, url: str, service_key: str, bucket: str):
        self.base = f"{url.rstrip('/')}/storage/v1"
        self.bucket = bucket
        self.headers = {"apikey": service_key, "Authorization": f"Bearer {service_key}"}

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        headers = {**self.headers, **kwargs.pop("headers", {})}
        try:
            response = httpx.request(
                method, f"{self.base}{path}", headers=headers, timeout=60, **kwargs
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise StorageError("File storage request failed") from exc
        return response

    def upload(self, path: str, data: bytes) -> None:
        self._request(
            "POST",
            f"/object/{self.bucket}/{quote(path)}",
            content=data,
            headers={"Content-Type": "application/pdf", "x-upsert": "true"},
        )

    def delete(self, path: str) -> None:
        self._request("DELETE", f"/object/{self.bucket}/{quote(path)}")

    def signed_url(self, path: str, expires_in: int = 3600) -> str:
        response = self._request(
            "POST",
            f"/object/sign/{self.bucket}/{quote(path)}",
            json={"expiresIn": expires_in},
        )
        return f"{self.base}{response.json()['signedURL']}"
