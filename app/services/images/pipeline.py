"""Download and cache artwork, then derive resized variants on demand.

The pipeline doubles as the matcher's optional artwork callback, so metadata
matching never imports the image layer directly. Originals are cached under
``images/originals/<item>/`` and variants under ``images/variants/<image>/``.

Security: remote artwork is only fetched over http(s) from an allow-listed host
(``image_allowed_hosts``), redirects are not followed, and downloads are capped
by ``image_max_download_bytes``. Local NFO artwork is read from disk directly
and never treated as a URL.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import uuid
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import blurhash
import httpx
from PIL import Image as PILImage
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import ValidationError
from app.core.ids import new_id
from app.db.models import Image as ImageModel
from app.db.models import LibraryPath, MediaItem
from app.services.libraries import path_is_within_roots
from app.services.metadata.base import ProviderImage

logger = logging.getLogger("senjya.images")

# A variant format maps to (file extension, Pillow format name).
_VARIANT_FORMATS: dict[str, tuple[str, str]] = {
    "webp": ("webp", "WEBP"),
    "jpeg": ("jpg", "JPEG"),
    "jpg": ("jpg", "JPEG"),
    "png": ("png", "PNG"),
}
_CONTENT_TYPE_EXT: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}
_PATH_EXT: dict[str, str] = {
    ".jpg": "jpg",
    ".jpeg": "jpg",
    ".png": "png",
    ".webp": "webp",
}
_MIN_VARIANT_WIDTH = 16
_MAX_VARIANT_WIDTH = 4096
_MAX_KIND_LENGTH = 16

_POOL: ProcessPoolExecutor | None = None
_POOL_DISABLED = False
_POOL_LOCK = threading.Lock()


# --------------------------------------------------------------------- helpers


def _get_pool(max_workers: int) -> ProcessPoolExecutor | None:
    """Return the shared Pillow process pool, or ``None`` if unavailable."""
    global _POOL, _POOL_DISABLED
    if _POOL_DISABLED:
        return None
    if _POOL is None:
        with _POOL_LOCK:
            if _POOL is None and not _POOL_DISABLED:
                try:
                    _POOL = ProcessPoolExecutor(max_workers=max(1, max_workers))
                except OSError, ValueError:  # pragma: no cover - platform dependent
                    _POOL_DISABLED = True
                    logger.warning("process pool unavailable; using threads for image work")
    return _POOL


async def _run_in_pool(func: Any, *args: Any, max_workers: int = 2) -> Any:
    """Run a CPU-bound Pillow helper in the process pool, falling back to threads."""
    pool = _get_pool(max_workers)
    if pool is None:
        return await asyncio.to_thread(func, *args)
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(pool, func, *args)


def shutdown_image_pool() -> None:
    """Shut down the shared process pool (used by tests and app shutdown)."""
    global _POOL
    with _POOL_LOCK:
        if _POOL is not None:
            _POOL.shutdown(wait=False)
            _POOL = None


def _to_rows(image: PILImage.Image) -> list[list[tuple[int, int, int]]]:
    """Flatten a PIL image into the ``image[y][x]`` rows ``blurhash`` expects."""
    width, height = image.size
    flattened = getattr(image, "get_flattened_data", None)
    pixels = list(flattened()) if callable(flattened) else list(image.getdata())
    return [pixels[y * width : (y + 1) * width] for y in range(height)]


def _ext_from_path(path: str) -> str | None:
    return _PATH_EXT.get(Path(path).suffix.casefold())


def _sanitize_kind(kind: str) -> str:
    cleaned = kind.strip().casefold() or "poster"
    return cleaned[:_MAX_KIND_LENGTH]


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _inspect_image(path: str, components: int) -> tuple[int, int, str | None, str | None]:
    """Return ``(width, height, blurhash, pillow_format)`` for a stored original."""
    with PILImage.open(path) as image:
        width, height = image.size
        image_format = (image.format or "").lower() or None
        thumbnail = image.convert("RGB")
        thumbnail.thumbnail((32, 32))
        try:
            value = blurhash.encode(
                _to_rows(thumbnail),
                components_x=components,
                components_y=components,
            )
        except Exception:  # pragma: no cover - blurhash is best effort  # noqa: BLE001 - blurhash is best effort
            value = None
    return width, height, value, image_format


def _render_variant(source: str, target: str, width: int, image_format: str, quality: int) -> None:
    """Resize one image to ``width`` and save it in the requested format."""
    with PILImage.open(source) as image:
        output: PILImage.Image = image
        if image.width > width:
            ratio = width / image.width
            height = max(1, round(image.height * ratio))
            output = image.resize((width, height), PILImage.Resampling.LANCZOS)
        if image_format == "JPEG":
            output.convert("RGB").save(target, "JPEG", quality=quality, optimize=True)
        elif image_format == "WEBP":
            if output.mode not in ("RGB", "RGBA"):
                output = output.convert("RGBA" if "A" in output.getbands() else "RGB")
            output.save(target, "WEBP", quality=quality, method=4)
        else:
            output.save(target, "PNG", optimize=True)


# ----------------------------------------------------------------------- types


@dataclass(frozen=True)
class StoredImage:
    """The persisted original plus the metadata read from its pixels."""

    id: str
    kind: str
    local_path: str
    width: int
    height: int
    blurhash: str | None


# --------------------------------------------------------------------- pipeline


class ImagePipeline:
    """Cache originals and render variants for catalog artwork."""

    def __init__(
        self,
        settings: Settings,
        sessionmaker: async_sessionmaker[AsyncSession],
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self.sessionmaker = sessionmaker
        self._client = client
        self._owns_client = client is None
        self._client_lock = asyncio.Lock()

    # Matcher artwork callback: ``(item_id, provider, images) -> stored count``.
    async def __call__(
        self,
        item_id: str,
        provider_name: str,
        images: Any,
    ) -> int:
        return await self.store_for_item(item_id, provider_name, images)

    @property
    def images_dir(self) -> Path:
        return self.settings.images_dir

    async def store_for_item(self, item_id: str, provider_name: str, images: Any) -> int:
        """Store provider artwork, skipping origins already cached for the item."""
        candidates = list(images or [])
        if not candidates:
            return 0

        known, stale_by_origin = await self._known_origins(item_id)
        stored = 0
        for provider_image in candidates:
            origin = (
                provider_image.source_url
                or provider_image.file_path
                or (f"embedded:{item_id}" if provider_image.data else None)
            )
            if not origin or origin in known:
                continue
            try:
                result = await self.store_image(item_id, provider_name, provider_image)
            except Exception:  # noqa: BLE001 - artwork caching is best-effort; failure is logged
                logger.warning(
                    "failed to store artwork",
                    extra={"item_id": item_id, "provider": provider_name},
                )
                continue
            if result is None:
                continue
            stale_ids = stale_by_origin.pop(origin, [])
            if stale_ids:
                async with self.sessionmaker() as session:
                    await session.execute(delete(ImageModel).where(ImageModel.id.in_(stale_ids)))
                    await session.commit()
            known.add(origin)
            stored += 1
        return stored

    async def store_image(
        self, item_id: str, provider_name: str, provider_image: ProviderImage
    ) -> StoredImage | None:
        """Download remote/embedded artwork or reference a local file in place."""
        image_id = new_id()
        copied = False
        destination: Path

        if provider_image.data:
            ext = _CONTENT_TYPE_EXT.get(provider_image.mime_type or "image/jpeg", "jpg")
            destination = self._original_path(item_id, image_id, ext)
            await asyncio.to_thread(_write_bytes, destination, provider_image.data)
            copied = True
        elif provider_image.source_url:
            payload = await self._download(provider_image.source_url)
            if payload is None:
                return None
            data, extension = payload
            destination = self._original_path(item_id, image_id, extension)
            await asyncio.to_thread(_write_bytes, destination, data)
            copied = True
        elif provider_image.file_path:
            resolved = await self._validate_local_file(Path(provider_image.file_path), item_id)
            if resolved is None:
                return None
            destination = resolved
        else:
            return None

        try:
            width, height, blurhash_value, _ = await asyncio.to_thread(
                _inspect_image,
                str(destination),
                self.settings.image_blurhash_components,
            )
        except Exception:
            if copied:
                await asyncio.to_thread(destination.unlink, True)
            raise

        kind = _sanitize_kind(provider_image.kind)
        origin = provider_image.source_url or provider_image.file_path or f"embedded:{item_id}"
        async with self.sessionmaker() as session:
            if provider_image.is_primary:
                await session.execute(
                    update(ImageModel)
                    .where(ImageModel.item_id == item_id, ImageModel.kind == kind)
                    .values(is_primary=False)
                )
            session.add(
                ImageModel(
                    id=image_id,
                    item_id=item_id,
                    kind=kind,
                    provider=provider_name,
                    source_url=origin,
                    local_path=str(destination),
                    width=width,
                    height=height,
                    blurhash=blurhash_value,
                    is_primary=provider_image.is_primary,
                )
            )
            await session.commit()

        return StoredImage(
            id=image_id,
            kind=kind,
            local_path=str(destination),
            width=width,
            height=height,
            blurhash=blurhash_value,
        )

    async def store_for_person(self, person_id: str, provider_name: str, images: Any) -> int:
        """Store provider profile artwork for a person, skipping cached origins."""
        candidates = list(images or [])
        if not candidates:
            return 0

        known, stale_by_origin = await self._known_origins_for(person_id=person_id)
        stored = 0
        for provider_image in candidates:
            origin = provider_image.source_url
            if not origin or origin in known:
                continue
            try:
                result = await self.store_person_image(person_id, provider_name, provider_image)
            except Exception:  # noqa: BLE001 - avatar caching is best-effort; failure is logged
                logger.warning(
                    "failed to store person artwork",
                    extra={"person_id": person_id, "provider": provider_name},
                )
                continue
            if result is None:
                continue
            stale_ids = stale_by_origin.pop(origin, [])
            if stale_ids:
                async with self.sessionmaker() as session:
                    await session.execute(delete(ImageModel).where(ImageModel.id.in_(stale_ids)))
                    await session.commit()
            known.add(origin)
            stored += 1
        return stored

    async def store_person_image(
        self, person_id: str, provider_name: str, provider_image: ProviderImage
    ) -> StoredImage | None:
        """Download remote or embedded profile artwork for a person."""
        image_id = new_id()
        destination: Path
        if provider_image.data:
            ext = _CONTENT_TYPE_EXT.get(provider_image.mime_type or "image/jpeg", "jpg")
            destination = self._original_person_path(person_id, image_id, ext)
            await asyncio.to_thread(_write_bytes, destination, provider_image.data)
        elif provider_image.source_url:
            payload = await self._download(provider_image.source_url)
            if payload is None:
                return None
            data, extension = payload
            destination = self._original_person_path(person_id, image_id, extension)
            await asyncio.to_thread(_write_bytes, destination, data)
        else:
            return None

        try:
            width, height, blurhash_value, _ = await asyncio.to_thread(
                _inspect_image,
                str(destination),
                self.settings.image_blurhash_components,
            )
        except Exception:
            await asyncio.to_thread(destination.unlink, True)
            raise

        kind = _sanitize_kind(provider_image.kind or "profile")
        origin = provider_image.source_url or f"embedded:person:{person_id}"
        async with self.sessionmaker() as session:
            if provider_image.is_primary:
                await session.execute(
                    update(ImageModel)
                    .where(ImageModel.person_id == person_id, ImageModel.kind == kind)
                    .values(is_primary=False)
                )
            session.add(
                ImageModel(
                    id=image_id,
                    item_id=None,
                    person_id=person_id,
                    kind=kind,
                    provider=provider_name,
                    source_url=origin,
                    local_path=str(destination),
                    width=width,
                    height=height,
                    blurhash=blurhash_value,
                    is_primary=provider_image.is_primary,
                )
            )
            await session.commit()

        return StoredImage(
            id=image_id,
            kind=kind,
            local_path=str(destination),
            width=width,
            height=height,
            blurhash=blurhash_value,
        )

    # ------------------------------------------------------------- variants

    def variant_path(self, image_id: str, *, width: int, image_format: str) -> Path:
        """Return the cache path for a variant, validating the request."""
        extension, _ = self._validate_variant(width, image_format)
        return self.images_dir / "variants" / image_id / f"{width}w.{extension}"

    async def ensure_variant(
        self,
        image_id: str,
        local_path: str,
        *,
        width: int,
        image_format: str,
    ) -> Path:
        """Render a variant if missing and return its path."""
        _, pillow_format = self._validate_variant(width, image_format)
        target = self.variant_path(image_id, width=width, image_format=image_format)
        if await asyncio.to_thread(target.is_file):
            return target

        source = Path(local_path)
        if not await asyncio.to_thread(source.is_file):
            raise ValidationError("Artwork original is missing", code="image_missing")
        await asyncio.to_thread(target.parent.mkdir, parents=True, exist_ok=True)
        temporary = target.with_name(f"{target.name}.{uuid.uuid4().hex}.tmp")
        try:
            await _run_in_pool(
                _render_variant,
                str(source),
                str(temporary),
                width,
                pillow_format,
                self.settings.image_variant_quality,
                max_workers=self.settings.image_process_workers,
            )
            await asyncio.to_thread(os.replace, temporary, target)
        except Exception:
            await asyncio.to_thread(temporary.unlink, True)
            raise
        return target

    def _validate_variant(self, width: int, image_format: str) -> tuple[str, str]:
        entry = _VARIANT_FORMATS.get(image_format.casefold())
        if entry is None:
            raise ValidationError(
                f"Unsupported image format {image_format!r}",
                code="unsupported_image_format",
            )
        if not _MIN_VARIANT_WIDTH <= width <= _MAX_VARIANT_WIDTH:
            raise ValidationError(
                f"Image width must be between {_MIN_VARIANT_WIDTH} and {_MAX_VARIANT_WIDTH}",
                code="invalid_image_width",
            )
        return entry

    # -------------------------------------------------------------- internals

    async def _known_origins(self, item_id: str) -> tuple[set[str], dict[str, list[str]]]:
        return await self._known_origins_for(item_id=item_id)

    async def _known_origins_for(
        self, *, item_id: str | None = None, person_id: str | None = None
    ) -> tuple[set[str], dict[str, list[str]]]:
        condition = (
            ImageModel.person_id == person_id
            if person_id is not None
            else ImageModel.item_id == item_id
        )
        async with self.sessionmaker() as session:
            rows = (
                await session.execute(
                    select(ImageModel.id, ImageModel.source_url, ImageModel.local_path).where(
                        condition,
                        ImageModel.source_url.is_not(None),
                    )
                )
            ).all()

        def _partition() -> tuple[set[str], dict[str, list[str]]]:
            known: set[str] = set()
            stale: dict[str, list[str]] = {}
            for image_id, origin, local_path in rows:
                if not origin:
                    continue
                if local_path and Path(local_path).is_file():
                    known.add(origin)
                else:
                    stale.setdefault(origin, []).append(image_id)
            return known, stale

        return await asyncio.to_thread(_partition)

    def _original_path(self, item_id: str, image_id: str, extension: str) -> Path:
        return self.images_dir / "originals" / item_id / f"{image_id}.{extension}"

    def _original_person_path(self, person_id: str, image_id: str, extension: str) -> Path:
        return self.images_dir / "originals" / "people" / person_id / f"{image_id}.{extension}"

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            async with self._client_lock:
                if self._client is None:
                    self._client = httpx.AsyncClient(
                        timeout=self.settings.image_download_timeout_seconds,
                        follow_redirects=False,
                        headers={"User-Agent": "Senjya/1.0 (+https://github.com/syfq91/senjya)"},
                    )
        return self._client

    async def _download(self, url: str) -> tuple[bytes, str] | None:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return None
        host = (parsed.hostname or "").casefold()
        allowed = {entry.casefold() for entry in self.settings.image_allowed_hosts}
        if allowed and not (host in allowed or any(host.endswith("." + h) for h in allowed)):
            logger.warning("refusing artwork download", extra={"host": host})
            return None

        client = await self._get_client()
        maximum = self.settings.image_max_download_bytes
        async with client.stream("GET", url) as response:
            if response.status_code != 200:
                return None
            content_type = response.headers.get("content-type", "").split(";")[0]
            extension = _CONTENT_TYPE_EXT.get(content_type.strip().casefold())
            if extension is None:
                extension = _ext_from_path(parsed.path)
            if extension is None:
                return None
            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > maximum:
                    logger.warning("artwork download exceeded size limit", extra={"url": url})
                    return None
                chunks.append(chunk)
        return b"".join(chunks), extension

    async def _validate_local_file(self, path: Path, item_id: str) -> Path | None:
        try:
            is_file, size_bytes = await asyncio.to_thread(
                lambda: (path.is_file(), path.stat().st_size) if path.is_file() else (False, 0)
            )
            if not is_file or size_bytes > self.settings.image_max_download_bytes:
                return None
            resolved = await asyncio.to_thread(path.resolve, strict=True)
        except OSError, RuntimeError:
            return None
        if _ext_from_path(str(resolved)) is None:
            return None

        async with self.sessionmaker() as session:
            roots = list(
                await session.scalars(
                    select(LibraryPath.path)
                    .join(MediaItem, MediaItem.library_id == LibraryPath.library_id)
                    .where(MediaItem.id == item_id)
                )
            )
        if roots and not await asyncio.to_thread(path_is_within_roots, resolved, roots):
            logger.warning(
                "refusing local artwork outside library roots",
                extra={"item_id": item_id, "path": str(path)},
            )
            return None
        return resolved

    async def close(self) -> None:
        """Close the HTTP client this pipeline created, if any."""
        if not self._owns_client:
            return
        client, self._client = self._client, None
        if client is not None:
            try:
                await client.aclose()
            except Exception:  # pragma: no cover - close must never mask a match  # noqa: BLE001 - close must never mask a match
                logger.warning("failed to close image client")
