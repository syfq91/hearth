"""Minimal Simkl AUTH V2 client for device linking and history sync."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app import __version__
from plugins.simkl.store import DeviceLink, SimklToken

logger = logging.getLogger("hearth.plugins.simkl.client")

DEVICE_SCOPE = "media:read media:write"
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"


class SimklError(Exception):
    """Base class for Simkl API failures."""


class SimklAuthError(SimklError):
    """Credentials are missing, expired or revoked."""


class SimklPending(SimklError):
    """Device approval has not happened yet."""


class SimklExpired(SimklError):
    """Device code expired before approval."""


class SimklClient:
    """Small async client covering only the endpoints this plugin needs."""

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str = "",
        base_url: str = "https://api.simkl.com",
        timeout_seconds: float = 10.0,
        client: httpx.AsyncClient | None = None,
        app_version: str = __version__,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.app_version = app_version
        self._client = client
        self._owns_client = client is None

    async def close(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    def _params(self) -> dict[str, str]:
        return {
            "client_id": self.client_id,
            "app-name": "Hearth",
            "app-version": self.app_version,
        }

    def _headers(self, token: str | None = None) -> dict[str, str]:
        headers = {
            "User-Agent": f"HearthMediaServer/{self.app_version}",
            "Accept": "application/json",
            "simkl-api-key": self.client_id,
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _credentials(self) -> dict[str, str]:
        return {
            "client_id": self.client_id,
            **({"client_secret": self.client_secret} if self.client_secret else {}),
        }

    async def _request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        form: dict[str, str] | None = None,
        payload: dict[str, Any] | None = None,
    ) -> httpx.Response:
        url = f"{self.base_url}{path}"

        async def _send(client: httpx.AsyncClient) -> httpx.Response:
            return await client.request(
                method,
                url,
                params=self._params(),
                headers=self._headers(token),
                data=form,
                json=payload,
                timeout=self.timeout_seconds,
            )

        if self._client is not None:
            return await _send(self._client)
        async with httpx.AsyncClient() as client:
            return await _send(client)

    @staticmethod
    def _error_detail(response: httpx.Response) -> str:
        try:
            data = response.json()
        except ValueError:
            return f"HTTP {response.status_code}"
        error = data.get("error") if isinstance(data, dict) else None
        return f"HTTP {response.status_code} ({error})" if error else f"HTTP {response.status_code}"

    async def start_device_link(self) -> DeviceLink:
        """Begin the AUTH V2 device flow."""
        response = await self._request(
            "POST",
            "/oauth2/device",
            form={**self._credentials(), "scope": DEVICE_SCOPE},
        )
        if response.status_code >= 400:
            raise SimklError(f"Simkl device request failed: {self._error_detail(response)}")
        data = response.json()
        if not isinstance(data, dict) or not data.get("device_code") or not data.get("user_code"):
            raise SimklError("Simkl device response missing device_code or user_code")
        expires_in = int(data.get("expires_in", 900))
        return DeviceLink(
            device_code=str(data["device_code"]),
            user_code=str(data["user_code"]),
            verification_uri=str(data.get("verification_uri") or "https://simkl.com/pin"),
            verification_uri_complete=(
                str(data["verification_uri_complete"])
                if data.get("verification_uri_complete")
                else None
            ),
            expires_at=datetime.now(UTC) + timedelta(seconds=expires_in),
            interval=max(1, int(data.get("interval", 5))),
        )

    async def exchange_device(self, device_code: str) -> SimklToken:
        """Poll the token endpoint once for a device authorization."""
        response = await self._request(
            "POST",
            "/oauth2/token",
            form={
                **self._credentials(),
                "grant_type": DEVICE_GRANT,
                "device_code": device_code,
            },
        )
        if response.status_code == 400:
            try:
                error = response.json().get("error")
            except ValueError:
                error = None
            if error == "authorization_pending":
                raise SimklPending
            if error == "slow_down":
                raise SimklPending
            if error == "expired_token":
                raise SimklExpired
            raise SimklError(f"Simkl token request failed: {self._error_detail(response)}")
        if response.status_code >= 400:
            raise SimklError(f"Simkl token request failed: {self._error_detail(response)}")
        token = SimklToken.from_response(response.json())
        if token is None:
            raise SimklError("Simkl token response missing access_token")
        return token

    async def refresh(self, token: SimklToken) -> SimklToken:
        """Exchange a refresh token for a new access token."""
        if not token.refresh_token:
            raise SimklAuthError("Simkl refresh token unavailable")
        response = await self._request(
            "POST",
            "/oauth2/token",
            form={
                **self._credentials(),
                "grant_type": "refresh_token",
                "refresh_token": token.refresh_token,
            },
        )
        if response.status_code >= 400:
            raise SimklError(f"Simkl token refresh failed: {self._error_detail(response)}")
        refreshed = SimklToken.from_response(response.json())
        if refreshed is None:
            raise SimklError("Simkl refresh response missing access_token")
        return refreshed

    async def revoke(self, token: SimklToken) -> None:
        """Best-effort revocation when a user unlinks Hearth."""
        response = await self._request(
            "POST",
            "/oauth2/revoke",
            form={
                **self._credentials(),
                "token": token.access_token,
                "token_type_hint": "access_token",
            },
        )
        if response.status_code >= 400:
            raise SimklError(f"Simkl revoke failed: {self._error_detail(response)}")

    async def sync_history(
        self,
        token: SimklToken,
        payload: dict[str, Any],
        *,
        remove: bool = False,
        on_token_refreshed: Callable[[SimklToken], Awaitable[None]] | None = None,
    ) -> None:
        """Post a history payload, refreshing an expired token at most once."""
        path = "/sync/history/remove" if remove else "/sync/history"
        current = token
        for attempt in range(2):
            if attempt == 0 and current.needs_refresh:
                current = await self.refresh(current)
                if on_token_refreshed is not None:
                    await on_token_refreshed(current)
            response = await self._request(
                "POST", path, token=current.access_token, payload=payload
            )
            if response.status_code == 401 and attempt == 0 and current.refresh_token:
                current = await self.refresh(current)
                if on_token_refreshed is not None:
                    await on_token_refreshed(current)
                continue
            if response.status_code == 401:
                raise SimklAuthError("Simkl rejected the access token; relink required")
            if response.status_code == 409:
                # Simkl already has this watch from the last hour; nothing to add.
                return
            if response.status_code >= 400:
                detail = self._error_detail(response)
                retry_after = response.headers.get("retry-after")
                if retry_after:
                    detail = f"{detail}, retry after {retry_after}s"
                raise SimklError(f"Simkl history sync failed: {detail}")

            data = response.json() if response.content else {}
            not_found = data.get("not_found") if isinstance(data, dict) else None
            if isinstance(not_found, dict) and any(
                not_found.get(key) for key in ("movies", "shows", "episodes")
            ):
                logger.warning("Simkl could not resolve some synced items")
            return
        raise SimklAuthError("Simkl rejected the refreshed access token; relink required")
