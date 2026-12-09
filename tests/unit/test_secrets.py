"""Unit tests for persistent secret creation."""

from __future__ import annotations

import os
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.core.config import Settings
from app.core.secrets import load_keys, load_or_create_secret


def test_env_secret_takes_precedence(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, secret_key="env-secret")
    assert load_or_create_secret(settings) == "env-secret"
    assert not (tmp_path / "secret_key").exists()


def test_secret_file_created_once_with_private_mode(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)

    first = load_or_create_secret(settings)
    second = load_or_create_secret(settings)

    assert first == second
    path = tmp_path / "secret_key"
    assert path.read_text(encoding="utf-8").strip() == first
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_empty_secret_file_is_populated(tmp_path: Path) -> None:
    (tmp_path / "secret_key").write_text("", encoding="utf-8")
    settings = Settings(data_dir=tmp_path)

    value = load_or_create_secret(settings)

    assert value
    assert load_or_create_secret(settings) == value


def test_concurrent_first_boot_creators_agree(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)

    with ThreadPoolExecutor(max_workers=8) as pool:
        values = list(pool.map(lambda _i: load_or_create_secret(settings), range(8)))

    assert len(set(values)) == 1


def test_load_keys_derives_distinct_keys(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    keys = load_keys(settings)
    assert keys.jwt != keys.media
    assert len(keys.jwt) == 32
    assert len(keys.media) == 32
