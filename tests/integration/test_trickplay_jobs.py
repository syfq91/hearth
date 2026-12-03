from pathlib import Path
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import Library, LibraryPath, MediaFile, MediaItem, Movie
from app.services.jobs.handlers import REGISTRY
from app.services.jobs.types import JobContext
from app.services.trickplay.jobs import (
    TRICKPLAY_JOB_TYPE,
    _directory_size,
    enqueue_trickplay,
    trickplay_generate_job,
)


async def test_enqueue_trickplay_dedupes_pending_jobs(db_session: AsyncSession) -> None:
    first, created = await enqueue_trickplay(
        db_session, file_id="file-1", partial_hash="a" * 40, interval_seconds=10
    )
    assert created
    assert first.type == TRICKPLAY_JOB_TYPE

    again, created_again = await enqueue_trickplay(
        db_session, file_id="file-1", partial_hash="a" * 40, interval_seconds=10
    )
    assert not created_again
    assert again.id == first.id
    await db_session.commit()


async def test_job_skips_unknown_file(db_sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    async def progress(_value: float) -> None:
        return None

    async def not_cancelled() -> bool:
        return False

    context = JobContext(
        job_id="job-1",
        payload={"file_id": "missing", "partial_hash": None, "interval_seconds": 10},
        report_progress=progress,
        is_cancelled=not_cancelled,
        settings=Settings(env="testing"),
        sessionmaker=db_sessionmaker,
        plugin_manager=None,  # type: ignore[arg-type]
    )
    result = await trickplay_generate_job(context)
    assert result["status"] == "file_missing"


def test_directory_size_counts_files(tmp_path: Path) -> None:
    (tmp_path / "a.bin").write_bytes(b"12345")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "b.bin").write_bytes(b"123")
    assert _directory_size(tmp_path) == 8
    assert _directory_size(tmp_path / "absent") == 0


def test_registry_limits_trickplay_concurrency() -> None:
    assert REGISTRY[TRICKPLAY_JOB_TYPE].concurrency == 1


async def test_job_skips_when_disk_budget_is_exceeded(
    db_settings: Settings, db_sessionmaker: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    root = db_settings.media_dir / "Movies"
    root.mkdir(parents=True, exist_ok=True)
    video = root / "movie.mp4"
    video.write_bytes(b"video")
    digest = uuid4().hex * 2

    async with db_sessionmaker() as session:
        library = Library(name="Movies", type="movie")
        library.paths.append(LibraryPath(path=str(root)))
        session.add(library)
        await session.flush()
        item = MediaItem(
            library_id=library.id,
            type="movie",
            title="Budget Movie",
            sort_title="budget movie",
            match_state="matched",
        )
        item.movie = Movie()
        session.add(item)
        await session.flush()
        media_file = MediaFile(
            item_id=item.id,
            path=str(video),
            size_bytes=5,
            mtime=video.stat().st_mtime,
            partial_hash=digest,
            container="mov,mp4",
            duration_seconds=30.0,
            streams_json={},
        )
        session.add(media_file)
        await session.commit()
        file_id = media_file.id

    settings = db_settings.model_copy(
        update={"transcode_dir": tmp_path / "transcode", "trickplay_disk_budget_mb": 16}
    )
    sprite_root = settings.transcode_dir / "trickplay"
    sprite_root.mkdir(parents=True)
    with (sprite_root / "large.bin").open("wb") as handle:
        handle.truncate(17 * 1024 * 1024)

    async def progress(_value: float) -> None:
        return None

    async def not_cancelled() -> bool:
        return False

    context = JobContext(
        job_id="job-budget",
        payload={"file_id": file_id, "partial_hash": digest, "interval_seconds": 10},
        report_progress=progress,
        is_cancelled=not_cancelled,
        settings=settings,
        sessionmaker=db_sessionmaker,
        plugin_manager=None,  # type: ignore[arg-type]
    )
    result = await trickplay_generate_job(context)
    assert result["status"] == "budget_exceeded"
