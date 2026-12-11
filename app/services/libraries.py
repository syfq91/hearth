"""Library path validation against the configured media mount."""

import os
from collections.abc import Iterable, Sequence
from pathlib import Path

from app.core.config import Settings
from app.core.errors import ValidationError


def validate_library_paths(settings: Settings, raw_paths: list[str]) -> list[str]:
    """Validate and normalize library root paths.

    A root must be an existing, readable directory that resolves inside the
    configured media mount. Resolving symlinks before the containment check
    prevents a link inside the library from escaping to arbitrary host paths.
    """
    if not raw_paths:
        raise ValidationError("A library needs at least one root path", code="invalid_library_path")

    media_root = settings.media_dir.resolve()
    normalized: list[str] = []

    for raw in dict.fromkeys(raw_paths):
        candidate = Path(raw)
        if not candidate.is_absolute():
            raise ValidationError(
                f"Library path must be absolute: {raw}",
                code="invalid_library_path",
                details={"path": raw},
            )

        try:
            resolved = candidate.resolve(strict=True)
        except (OSError, RuntimeError):
            raise ValidationError(
                f"Library path does not exist: {raw}",
                code="invalid_library_path",
                details={"path": raw},
            ) from None

        if not resolved.is_dir():
            raise ValidationError(
                f"Library path is not a directory: {raw}",
                code="invalid_library_path",
                details={"path": raw},
            )

        if not resolved.is_relative_to(media_root):
            raise ValidationError(
                f"Library path is outside the media mount {media_root}: {raw}",
                code="invalid_library_path",
                details={"path": raw},
            )

        if not os.access(resolved, os.R_OK | os.X_OK):
            raise ValidationError(
                f"Library path is not readable: {raw}",
                code="invalid_library_path",
                details={"path": raw},
            )

        normalized.append(str(resolved))

    return normalized


def _roots_overlap(left: Path, right: Path) -> bool:
    return left == right or left.is_relative_to(right) or right.is_relative_to(left)


def find_overlapping_root(
    paths: Sequence[str], existing: Iterable[tuple[str, str]]
) -> tuple[str, str, str | None] | None:
    """Return the first overlapping ``(path, other, library_name)`` pair.

    ``media_files.path`` is globally unique while a scan only reconciles files
    inside its own library, so two libraries whose roots nest would make the
    second scan insert duplicate paths and fail permanently.
    """
    for index, path in enumerate(paths):
        candidate = Path(path)
        for other in paths[index + 1 :]:
            if _roots_overlap(candidate, Path(other)):
                return path, other, None

    for path in paths:
        candidate = Path(path)
        for existing_path, library_name in existing:
            if _roots_overlap(candidate, Path(existing_path)):
                return path, existing_path, library_name
    return None


def path_is_within_roots(path: Path | str, roots: Sequence[str]) -> bool:
    """Return whether ``path`` resolves inside one of the library roots.

    Both sides are resolved, so a symlink inside a library cannot be used to
    serve a file outside the media mount. Missing paths return ``False``.
    """
    try:
        resolved = Path(path).resolve(strict=True)
    except (OSError, RuntimeError):
        return False

    for root in roots:
        try:
            resolved_root = Path(root).resolve(strict=True)
        except (OSError, RuntimeError):
            continue
        if resolved.is_relative_to(resolved_root):
            return True
    return False
