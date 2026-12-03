from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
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
