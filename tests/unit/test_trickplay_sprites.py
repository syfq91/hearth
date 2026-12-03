from pathlib import Path

from app.services.trickplay.sprites import (
    cache_key,
    frame_count,
    frame_index,
    frame_position,
    is_within,
    sprite_dir,
    sprite_rows,
)


def test_cache_key_uses_hash_and_interval() -> None:
    digest = "a" * 40
    assert cache_key(digest, 10) == f"{digest}-10s"
    assert cache_key(digest.upper(), 5) == f"{digest}-5s"
    assert cache_key("../etc/passwd", 10) == "unknown-10s"
    assert cache_key(None, 10) == "unknown-10s"


def test_sprite_dir_sanitizes_identifiers() -> None:
    root = Path("/transcode")
    first = sprite_dir(root, "file-1", "b" * 40, 10)
    second = sprite_dir(root, "../file-1", "b" * 40, 10)
    assert first == root / "trickplay" / "file-1" / f"{'b' * 40}-10s"
    assert second == first
    assert is_within(root, first)


def test_frame_count_is_bounded() -> None:
    assert frame_count(75, 10, 100) == 8
    assert frame_count(1000, 10, 100) == 100
    assert frame_count(1001, 10, 100) == 0
    assert frame_count(0, 10, 100) == 0
    assert frame_count(75, 0, 100) == 0


def test_sprite_grid_and_positions() -> None:
    assert sprite_rows(8, 10) == 1
    assert sprite_rows(12, 10) == 2
    assert frame_position(0, 10, 320, 180) == (0, 0)
    assert frame_position(9, 10, 320, 180) == (2880, 0)
    assert frame_position(10, 10, 320, 180) == (0, 180)


def test_frame_index_selects_the_containing_frame() -> None:
    assert frame_index(0, 10, 8) == 0
    assert frame_index(9.9, 10, 8) == 0
    assert frame_index(10, 10, 8) == 1
    assert frame_index(79, 10, 8) == 7
    assert frame_index(80, 10, 8) is None
    assert frame_index(-1, 10, 8) is None
