"""Alembic migration environment (async SQLAlchemy)."""

import asyncio
from typing import Any

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

import app.db.models  # noqa: F401  (registers models on the metadata)
from app.core.config import get_settings
from app.db.base import Base

config = context.config

# Logging is owned by app.core.logging; reconfiguring it from Alembic would
# replace the JSON handler when migrations run during API startup.
settings = get_settings()
database_url = config.attributes.get("database_url", settings.database_url)
config.set_main_option("sqlalchemy.url", str(database_url).replace("%", "%%"))

target_metadata = Base.metadata


def include_object(
    obj: Any, name: str | None, type_: str, reflected: bool, compare_to: Any
) -> bool:
    """Keep SQLite's FTS5 shadow tables out of autogenerate.

    The ``media_items_fts`` virtual table is created with raw SQL, so SQLite
    reflects it and its ``_data``/``_idx``/``_docsize``/``_config`` shadow
    tables as tables missing from the model metadata. Without this filter a
    developer running ``alembic revision --autogenerate`` would generate drops
    that silently destroy full-text search.
    """
    is_fts_shadow = type_ == "table" and name is not None and name.startswith("media_items_fts")
    return not is_fts_shadow


def run_migrations_offline() -> None:
    """Emit SQL without a database connection."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_object=include_object,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        render_as_batch=True,
        include_object=include_object,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
