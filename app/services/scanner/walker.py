"""Filesystem walking with Senjya's ignore rules."""

import glob
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

VIDEO_EXTENSIONS = frozenset(
    {
        ".mkv",
        ".mp4",
        ".m4v",
        ".avi",
        ".mov",
        ".ts",
        ".m2ts",
        ".webm",
        ".wmv",
        ".flv",
        ".mpg",
        ".mpeg",
        ".ogv",
    }
)

AUDIO_EXTENSIONS = frozenset(
    {
        ".mp3",
        ".flac",
        ".m4a",
        ".aac",
        ".ogg",
        ".oga",
        ".opus",
        ".wma",
        ".wav",
        ".wv",
        ".ape",
        ".aif",
        ".aiff",
    }
)

BOOK_EXTENSIONS = frozenset(
    {
        ".epub",
        ".pdf",
        ".cbz",
        ".cbr",
        ".mobi",
        ".azw3",
    }
)


IGNORED_DIRECTORIES = frozenset(
    {
        "extras",
        "extra",
        "featurettes",
        "behind the scenes",
        "behind-the-scenes",
        "samples",
        "sample",
        "subtitles",
        "subs",
        "@eadir",
        "#recycle",
        ".trash",
        ".recycle",
        "lost+found",
    }
)

_SAMPLE = re.compile(r"(?:^|[.\s_-])sample(?:[.\s_-]|$)", re.IGNORECASE)


@dataclass(frozen=True)
class ScannedFile:
    """One media file observed on disk."""

    path: str
    size_bytes: int
    mtime: float


def _normalize_root(root: str | Path) -> str:
    return str(Path(root).resolve(strict=False))


def _inside(path: str, parent: str) -> bool:
    candidate = Path(path)
    parent_path = Path(parent)
    return candidate == parent_path or parent_path in candidate.parents


def scope_dirs(roots: Sequence[str], targets: Sequence[str] | None) -> list[str]:
    """Turn changed file paths into directories that should be walked.

    Missing targets climb to their nearest existing ancestor, never above the
    library root. Nested scopes are collapsed so no directory is walked twice.
    """
    if targets is None:
        return [_normalize_root(root) for root in roots]

    scopes: list[str] = []
    for raw_target in targets:
        target = _normalize_root(raw_target)
        root = next((r for r in map(_normalize_root, roots) if _inside(target, r)), None)
        if root is None:
            continue

        target_path = Path(target)
        root_path = Path(root)
        candidate = target_path if target_path.is_dir() else target_path.parent
        while not candidate.is_dir() and candidate != root_path:
            candidate = candidate.parent
        if not candidate.is_dir():
            continue
        scopes.append(str(candidate))

    collapsed: list[str] = []
    for scope in sorted(set(scopes)):
        if not any(_inside(scope, parent) for parent in collapsed):
            collapsed.append(scope)
    return collapsed


def walk_movie_files(
    roots: Sequence[str],
    *,
    start_dirs: Sequence[str] | None = None,
) -> list[ScannedFile]:
    """Walk movie roots and return supported, non-ignored files.

    Symlinked directories are not followed, hidden names are skipped, and a
    directory containing ``.nomedia`` is skipped entirely. Results are sorted
    for deterministic scan statistics and tests.
    """
    return _walk_media_files(roots, start_dirs, VIDEO_EXTENSIONS, skip_samples=True)


def _walk_media_files(
    roots: Sequence[str],
    start_dirs: Sequence[str] | None,
    extensions: frozenset[str],
    *,
    skip_samples: bool,
) -> list[ScannedFile]:
    search_dirs = (
        scope_dirs(roots, start_dirs)
        if start_dirs is not None
        else [_normalize_root(root) for root in roots]
    )
    files: list[ScannedFile] = []

    for start in search_dirs:
        start_path = Path(start)
        if not start_path.is_dir():
            continue
        for dirpath, dirnames, filenames in start_path.walk(top_down=True, follow_symlinks=False):
            dirnames[:] = [
                name
                for name in dirnames
                if name.casefold() not in IGNORED_DIRECTORIES
                and not name.startswith(".")
                and not (dirpath / name).is_symlink()
            ]
            if ".nomedia" in filenames:
                dirnames.clear()
                continue

            for filename in filenames:
                if filename.startswith("."):
                    continue
                path = dirpath / filename
                if path.suffix.casefold() not in extensions:
                    continue
                if skip_samples and _SAMPLE.search(path.stem):
                    continue
                try:
                    stat = path.lstat()
                except OSError:
                    continue
                if not path.is_file() or path.is_symlink():
                    continue
                files.append(
                    ScannedFile(path=str(path), size_bytes=stat.st_size, mtime=stat.st_mtime)
                )

    files.sort(key=lambda item: item.path)
    return files


def find_sidecar_subtitles(path: Path | str) -> list[str]:
    """Return subtitle sidecars sharing a video's stem.

    Both ``Movie.srt`` and language-tagged files such as ``Movie.en.srt`` are
    supported; unrelated files in the folder are ignored.
    """
    target = Path(path)
    extensions = {".srt", ".ass", ".ssa", ".vtt", ".sub"}
    found = {
        str(candidate)
        for extension in extensions
        if (candidate := target.with_suffix(extension)).is_file()
    }
    for candidate in target.parent.glob(f"{glob.escape(target.stem)}.*"):
        if candidate.is_file() and candidate.suffix.casefold() in extensions:
            found.add(str(candidate))
    return sorted(found)


def find_sidecar_lyrics(path: Path | str) -> list[str]:
    """Return ``.lrc`` sidecars sharing an audio file's stem.

    An exact ``Song.lrc`` match sorts first, followed by language-tagged
    variants such as ``Song.en.lrc``. Unrelated files are ignored.
    """
    target = Path(path)
    exact = target.with_suffix(".lrc")
    found: list[str] = []
    if exact.is_file():
        found.append(str(exact))
    try:
        candidates = sorted(target.parent.iterdir(), key=lambda p: p.name)
    except OSError:
        return found
    for candidate in candidates:
        if not candidate.is_file() or candidate.suffix.casefold() != ".lrc":
            continue
        if candidate == exact:
            continue
        if candidate.stem == target.stem or candidate.stem.startswith(f"{target.stem}."):
            found.append(str(candidate))
    return found


def walk_music_files(
    roots: Sequence[str],
    *,
    start_dirs: Sequence[str] | None = None,
) -> list[ScannedFile]:
    """Walk music roots and return supported, non-ignored audio files."""
    return _walk_media_files(roots, start_dirs, AUDIO_EXTENSIONS, skip_samples=True)


def find_album_artwork(album_dir: Path | str) -> str | None:
    """Find local sidecar artwork file for an album folder."""
    p = Path(album_dir)
    candidates = (
        "cover.jpg",
        "cover.png",
        "cover.webp",
        "cover.jpeg",
        "folder.jpg",
        "folder.png",
        "folder.jpeg",
        "front.jpg",
        "front.png",
        "album.jpg",
        "album.png",
    )
    for name in candidates:
        candidate = p / name
        if candidate.is_file():
            return str(candidate)
    return None


def find_artist_artwork(artist_dir: Path | str) -> str | None:
    """Find local sidecar artwork file for an artist folder."""
    p = Path(artist_dir)
    candidates = (
        "artist.jpg",
        "artist.png",
        "artist.webp",
        "artist.jpeg",
        "poster.jpg",
        "poster.png",
        "folder.jpg",
        "folder.png",
    )
    for name in candidates:
        candidate = p / name
        if candidate.is_file():
            return str(candidate)
    return None


def find_series_artwork(series_dir: Path | str) -> str | None:
    """Find local sidecar artwork file for a TV series folder."""
    p = Path(series_dir)
    candidates = (
        "poster.jpg",
        "poster.png",
        "poster.webp",
        "poster.jpeg",
        "folder.jpg",
        "folder.png",
        "folder.jpeg",
        "cover.jpg",
        "cover.png",
        "cover.jpeg",
    )
    for name in candidates:
        candidate = p / name
        if candidate.is_file():
            return str(candidate)
    return None


def walk_book_files(
    roots: Sequence[str],
    *,
    start_dirs: Sequence[str] | None = None,
) -> list[ScannedFile]:
    """Walk book roots and return supported, non-ignored book and comic files."""
    return _walk_media_files(roots, start_dirs, BOOK_EXTENSIONS, skip_samples=False)
