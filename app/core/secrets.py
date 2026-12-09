"""Persistent secret loading and purpose-specific key derivation."""

import hashlib
import hmac
import os
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings

_SECRET_FILE = "secret_key"


def load_or_create_secret(settings: Settings) -> str:
    """Return the configured secret or a generated, persisted one.

    A missing ``HEARTH_SECRET_KEY`` is not an error on a home server: a random
    secret is created once in the data directory with mode 0600. Operators who
    run multiple nodes or rotate keys should set the environment variable.
    """
    if settings.secret_key:
        return settings.secret_key

    path = settings.data_dir / _SECRET_FILE
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    try:
        # O_EXCL makes concurrent first boots (API + worker) agree on one
        # secret instead of last-write-wins with divergent keys.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        existing = _read_existing_secret(path)
        if existing is not None:
            return existing
        # Pre-existing but still empty after retries: no valid secret was
        # ever committed, so populate the file ourselves.
        fd = os.open(path, os.O_WRONLY | os.O_TRUNC, 0o600)

    value = secrets.token_urlsafe(48)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(value + "\n")
    return value


def _read_existing_secret(path: Path) -> str | None:
    """Read the persisted secret, briefly retrying while a concurrent
    creator has opened the file but not yet written to it."""
    for attempt in range(50):
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value
        if attempt < 49:
            time.sleep(0.01)
    return None


def derive_key(secret: str, purpose: str) -> bytes:
    """Derive an independent key for a purpose using HMAC-SHA256."""
    return hmac.new(secret.encode("utf-8"), purpose.encode("utf-8"), hashlib.sha256).digest()


@dataclass(frozen=True)
class Keys:
    """Derived signing keys for the two token families."""

    jwt: bytes
    media: bytes


def load_keys(settings: Settings) -> Keys:
    """Load (and if necessary create) the key set for this installation."""
    secret = load_or_create_secret(settings)
    return Keys(
        jwt=derive_key(secret, "hearth/jwt/v1"),
        media=derive_key(secret, "hearth/media/v1"),
    )
