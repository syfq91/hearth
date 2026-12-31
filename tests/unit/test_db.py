"""Tests for the async database foundation and migration pipeline."""

import time
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text

from app.core.config import Settings
from app.core.ids import uuid7
from app.db.migrate import run_migrations_async
from app.db.session import build_engine, build_sessionmaker


def _uuid7_timestamp_ms(value: str) -> int:
    return uuid.UUID(value).int >> 80


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        env="testing",
        log_level="WARNING",
        data_dir=tmp_path,
        db_path=tmp_path / "senjya.db",
        transcode_dir=tmp_path / "transcode",
        media_dir=tmp_path / "media",
        render_device=tmp_path / "renderD128",
        secret_key="test-secret-key",
    )


def test_uuid7_has_version_variant_and_timestamp() -> None:
    value = uuid7()

    assert len(value) == 36
    assert value[14] == "7"
    assert value[19] in "89ab"
    assert _uuid7_timestamp_ms(value) > 0


def test_uuid7_sorts_by_creation_time() -> None:
    first = uuid7()
    time.sleep(0.002)
    second = uuid7()

    assert _uuid7_timestamp_ms(first) < _uuid7_timestamp_ms(second)
    assert first < second


async def test_migrations_apply_and_are_idempotent(settings: Settings) -> None:
    await run_migrations_async(settings)
    await run_migrations_async(settings)

    engine = build_engine(settings)
    try:
        async with engine.connect() as connection:
            version = await connection.scalar(text("SELECT version_num FROM alembic_version"))
    finally:
        await engine.dispose()

    assert version == "0019_scope_book_series_by_library"
    assert settings.db_path.exists()


async def test_sqlite_pragmas_are_applied(settings: Settings) -> None:
    await run_migrations_async(settings)
    engine = build_engine(settings)
    try:
        async with engine.connect() as connection:
            journal_mode = await connection.scalar(text("PRAGMA journal_mode"))
            foreign_keys = await connection.scalar(text("PRAGMA foreign_keys"))
            busy_timeout = await connection.scalar(text("PRAGMA busy_timeout"))
            synchronous = await connection.scalar(text("PRAGMA synchronous"))
            mmap_size = await connection.scalar(text("PRAGMA mmap_size"))
            cache_size = await connection.scalar(text("PRAGMA cache_size"))
            temp_store = await connection.scalar(text("PRAGMA temp_store"))
    finally:
        await engine.dispose()

    assert journal_mode == "wal"
    assert foreign_keys == 1
    assert busy_timeout == 5000
    assert synchronous == 1
    assert mmap_size == 268435456
    assert cache_size == -64000
    assert temp_store == 2


async def test_sessionmaker_returns_working_sessions(settings: Settings) -> None:
    await run_migrations_async(settings)
    engine = build_engine(settings)
    sessionmaker = build_sessionmaker(engine)
    try:
        async with sessionmaker() as session:
            assert await session.scalar(text("SELECT 1")) == 1
    finally:
        await engine.dispose()


async def test_query_indexes_exist_after_migrations(settings: Settings) -> None:
    await run_migrations_async(settings)
    engine = build_engine(settings)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text("SELECT name FROM sqlite_master WHERE type='index'")
            )
            index_names = set(result.scalars().all())
    finally:
        await engine.dispose()

    assert {
        "ix_jobs_updated_at",
        "ix_audit_log_created_at",
        "ix_media_items_library_year",
        "ix_media_items_library_rating",
        "ix_book_series_library_id",
    } <= index_names


async def test_migration_0019_splits_shared_book_series_by_library(settings: Settings) -> None:
    import asyncio

    from alembic import command

    from app.db.migrate import make_alembic_config

    config = make_alembic_config(settings)
    await asyncio.to_thread(command.upgrade, config, "0018_comic_info_fields")

    engine = build_engine(settings)
    try:
        async with engine.begin() as conn:
            ts = "2026-01-01 00:00:00"
            for lib_id, lib_name in (("lib-a", "Novels"), ("lib-b", "Manga")):
                await conn.execute(
                    text(
                        "INSERT INTO libraries (id, name, type, created_at, updated_at) "
                        "VALUES (:id, :name, 'book', :ts, :ts)"
                    ),
                    {"id": lib_id, "name": lib_name, "ts": ts},
                )
            await conn.execute(
                text(
                    "INSERT INTO book_series (id, name) "
                    "VALUES ('ser-shared', 'Shared Series'), ('ser-orphan', 'Empty Series')"
                )
            )
            for item_id, lib_id, title in (
                ("item-a1", "lib-a", "LN Vol 1"),
                ("item-a2", "lib-a", "LN Vol 2"),
                ("item-b1", "lib-b", "Manga Vol 1"),
            ):
                await conn.execute(
                    text(
                        "INSERT INTO media_items "
                        "(id, library_id, type, title, sort_title, match_state, "
                        "match_attempts, provider_ids, added_at, updated_at, created_at) "
                        "VALUES (:id, :lib, 'book', :title, :title, 'unmatched', 0, '{}', "
                        ":ts, :ts, :ts)"
                    ),
                    {"id": item_id, "lib": lib_id, "title": title, "ts": ts},
                )
                await conn.execute(
                    text(
                        "INSERT INTO books (item_id, series_id, series_index) "
                        "VALUES (:id, 'ser-shared', 1.0)"
                    ),
                    {"id": item_id},
                )
    finally:
        await engine.dispose()

    await run_migrations_async(settings)

    engine = build_engine(settings)
    try:
        async with engine.connect() as conn:
            series = (
                await conn.execute(text("SELECT id, library_id, name FROM book_series"))
            ).all()
            assert len(series) == 2
            by_lib = {row.library_id: row for row in series}
            # Library with more books keeps the original series ID
            assert by_lib["lib-a"].id == "ser-shared"
            assert by_lib["lib-b"].id != "ser-shared"
            assert by_lib["lib-b"].name == "Shared Series"

            book_rows = (
                await conn.execute(
                    text(
                        "SELECT b.item_id, b.series_id, m.library_id "
                        "FROM books b JOIN media_items m ON m.id = b.item_id"
                    )
                )
            ).all()
            for row in book_rows:
                assert row.series_id == by_lib[row.library_id].id
    finally:
        await engine.dispose()
