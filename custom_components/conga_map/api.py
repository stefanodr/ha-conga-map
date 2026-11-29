"""Minimal read-only client for the Tuya robot vacuum map endpoints."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
from typing import Any
from urllib.parse import quote

import aiohttp

TIMEOUT = aiohttp.ClientTimeout(total=30)
MAX_FILE_SIZE = 10 * 1024 * 1024
EMPTY_HASH = hashlib.sha256(b"").hexdigest()
AUTH_CODES = {1004, 1005}
TOKEN_CODES = {1010, 1011}


class TuyaError(Exception):
    """Generic Tuya error. Messages never contain secrets or signed URLs."""

    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


class TuyaAuthError(TuyaError):
    """Wrong Access ID / Access Secret."""


class TuyaExpiredError(TuyaError):
    """The IoT Core subscription has expired."""


class TuyaPermissionError(TuyaError):
    """The project cannot access this device or service."""


def sign(access_id: str, secret: str, path: str, timestamp: str, token: str = "") -> str:
    """Sign a GET request. Query parameters in path must be in alphabetical order."""
    to_sign = f"{access_id}{token}{timestamp}GET\n{EMPTY_HASH}\n\n{path}"
    return hmac.new(secret.encode(), to_sign.encode(), hashlib.sha256).hexdigest().upper()


class TuyaMapApi:
    """Only performs GET requests: it cannot send commands to the robot."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        access_id: str,
        secret: str,
        device_id: str,
    ) -> None:
        self._session = session
        self._host = host
        self._access_id = access_id
        self._secret = secret
        self._device = quote(device_id, safe="")
        self._token = ""
        self._token_expiry = 0.0

    async def _raw_get(self, path: str, token: str) -> Any:
        timestamp = str(int(time.time() * 1000))
        headers = {
            "client_id": self._access_id,
            "sign_method": "HMAC-SHA256",
            "t": timestamp,
            "sign": sign(self._access_id, self._secret, path, timestamp, token),
        }
        if token:
            headers["access_token"] = token
        try:
            async with self._session.get(
                self._host + path, headers=headers, timeout=TIMEOUT
            ) as response:
                data = json.loads(await response.text())
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise TuyaError(f"Cannot reach Tuya ({type(err).__name__})") from None
        if not isinstance(data, dict):
            raise TuyaError("Unexpected response from Tuya")
        if data.get("success") is True:
            return data.get("result")
        code = data.get("code")
        message = f"Tuya error {code}: {data.get('msg')}"
        if code == 28841002:
            raise TuyaExpiredError(message, code)
        if code == 1106 or (isinstance(code, int) and 28841000 <= code < 28842000):
            raise TuyaPermissionError(message, code)
        if code in AUTH_CODES:
            raise TuyaAuthError(message, code)
        raise TuyaError(message, code)

    async def _authenticate(self) -> None:
        if self._token and time.monotonic() < self._token_expiry:
            return
        result = await self._raw_get("/v1.0/token?grant_type=1", "")
        try:
            self._token = result["access_token"]
            lifetime = int(result.get("expire_time", 7200))
        except (KeyError, TypeError, ValueError):
            raise TuyaError("Unexpected token response") from None
        self._token_expiry = time.monotonic() + lifetime - 60

    async def _get(self, path: str) -> Any:
        await self._authenticate()
        try:
            return await self._raw_get(path, self._token)
        except TuyaError as err:
            if err.code not in TOKEN_CODES:
                raise
            self._token = ""
            await self._authenticate()
            return await self._raw_get(path, self._token)

    async def latest_record(self) -> dict | None:
        """Return the newest saved map record, or None."""
        result = await self._get(
            f"/v1.0/users/sweepers/file/{self._device}/list"
            "?file_type=pic&page_no=1&page_size=20"
        )
        if not isinstance(result, dict):
            raise TuyaError("Unexpected map list response")
        records = [
            r for r in result.get("datas") or [] if isinstance(r, dict) and r.get("id")
        ]
        return max(records, key=lambda r: r.get("time") or 0, default=None)

    async def download(self, record_id: int) -> bytes:
        """Download the map file of a record."""
        result = await self._get(
            f"/v1.0/users/sweepers/file/{self._device}/download?id={int(record_id)}"
        )
        url = result.get("app_map") if isinstance(result, dict) else None
        if not isinstance(url, str) or not url.startswith("https://"):
            raise TuyaError("No map link in the Tuya response")
        try:
            async with self._session.get(url, timeout=TIMEOUT) as response:
                if response.status != 200:
                    raise TuyaError(f"Map download failed (HTTP {response.status})")
                chunks = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    chunks += chunk
                    if len(chunks) > MAX_FILE_SIZE:
                        raise TuyaError("Map file too large")
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            # Never include the original text: it may contain the signed URL.
            raise TuyaError(f"Map download failed ({type(err).__name__})") from None
        return bytes(chunks)
