"""Tests for album genre sourcing: embedded file tags versus metadata provider."""

import struct
from pathlib import Path

from mutagen.id3 import ID3, TALB, TCON, TIT2, TPE1, TPE2
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import Album, Artist, Genre, ItemGenre, Library, MediaFile, MediaItem, Track
from app.services.images.pipeline import ImagePipeline
from app.services.media.titles import sort_title
from app.services.metadata.base import AlbumMetadata, SearchResult
from app.services.metadata.matching import MetadataMatcher
from app.services.scanner.scanner import LibraryScanner
from tests.support import FakeAlbumProvider


def _make_mp3(path: Path, *, genre: str | None) -> None:
    frame = b"\xff\xfb\x90\x00" + (b"\x00" * 413)
    path.write_bytes(frame * 5)
    tag = ID3()
    tag.add(TIT2(encoding=3, text=path.stem))
    tag.add(TPE1(encoding=3, text="Daft Punk"))
    tag.add(TPE2(encoding=3, text="Daft Punk"))
    tag.add(TALB(encoding=3, text="Discovery"))
    if genre is not None:
        tag.add(TCON(encoding=3, text=genre))
    tag.save(str(path))


def _make_flac(path: Path, *, genre: str | None) -> None:
    header = b"fLaC\x80\x00\x00\x22"
    streaminfo = struct.pack(">HH", 4096, 4096) + b"\x00\x00\x00\x00\x00\x00"
    sr_chan_bps_samples = (44100 << 44) | (1 << 41) | (15 << 36) | 44100
    streaminfo += sr_chan_bps_samples.to_bytes(8, "big") + (b"\x00" * 16)
    path.write_bytes(header + streaminfo)
    from mutagen.flac import FLAC

    audio = FLAC(str(path))
    audio["title"] = path.stem
    audio["artist"] = "Daft Punk"
    audio["albumartist"] = "Daft Punk"
    audio["album"] = "Discovery"
    if genre is not None:
        audio["genre"] = genre
    audio.save()


async def _seed_album(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    library_id: str = "lib-genre",
    album_id: str = "album-genre",
    paths: list[Path],
    musicbrainz_id: str | None = "mb-album",
) -> str:
    async with sessionmaker() as session:
        session.add(Library(id=library_id, name="Music", type="music"))
        artist_id = f"{album_id}-artist"
        artist_item = MediaItem(
            id=artist_id,
            library_id=library_id,
            type="artist",
            title="Daft Punk",
            sort_title=sort_title("Daft Punk"),
            match_state="matched",
        )
        artist_item.artist = Artist(item_id=artist_id)
        session.add(artist_item)

        album_item = MediaItem(
            id=album_id,
            library_id=library_id,
            type="album",
            title="Discovery",
            sort_title=sort_title("Discovery"),
            match_state="pending",
        )
        album_item.album = Album(
            item_id=album_id,
            artist_id=artist_id,
            album_artist="Daft Punk",
            musicbrainz_id=musicbrainz_id,
        )
        session.add(album_item)

        for index, path in enumerate(paths, start=1):
            track_item_id = f"{album_id}-track-{index}"
            file_id = f"{album_id}-file-{index}"
            track_item = MediaItem(
                id=track_item_id,
                library_id=library_id,
                type="track",
                title=path.stem,
                sort_title=sort_title(path.stem),
                match_state="matched",
            )
            track_item.track = Track(
                item_id=track_item_id,
                album_id=album_id,
                artist_id=artist_id,
                file_id=file_id,
                track_number=index,
            )
            session.add(track_item)
            session.add(
                MediaFile(
                    id=file_id,
                    item_id=track_item_id,
                    path=str(path),
                    size_bytes=100,
                    mtime=1.0,
                    partial_hash="fake",
                    container=path.suffix.lstrip("."),
                )
            )
        await session.commit()
    return album_id


def _matcher(
    settings: Settings,
    sessionmaker: async_sessionmaker[AsyncSession],
    provider: FakeAlbumProvider,
) -> MetadataMatcher:
    return MetadataMatcher(
        settings,
        sessionmaker,
        providers=[provider],
        artwork=ImagePipeline(settings, sessionmaker),
    )


async def _album_genres(sessionmaker: async_sessionmaker[AsyncSession], album_id: str) -> list[str]:
    async with sessionmaker() as session:
        return list(
            await session.scalars(
                select(Genre.name)
                .join(ItemGenre, ItemGenre.genre_id == Genre.id)
                .where(ItemGenre.item_id == album_id)
                .order_by(Genre.name)
            )
        )


def _album_provider(genres: tuple[str, ...]) -> FakeAlbumProvider:
    return FakeAlbumProvider(
        album_details={
            "mb-album": AlbumMetadata(
                provider="musicbrainz",
                provider_id="mb-album",
                title="Discovery",
                genres=genres,
            )
        }
    )


async def test_prefer_file_uses_tags_when_present(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    first = tmp_path / "01 - One More Time.mp3"
    second = tmp_path / "02 - Aerodynamic.flac"
    _make_mp3(first, genre="Electronic / House")
    _make_flac(second, genre="French House")
    album_id = await _seed_album(db_sessionmaker, paths=[first, second])

    provider = _album_provider(("Rock",))
    matcher = _matcher(db_settings, db_sessionmaker, provider)
    try:
        result = await matcher.match_item(album_id)
        assert result.state == "matched"
    finally:
        await matcher.close()

    # Union across every track, de-duplicated, provider genres not included.
    assert await _album_genres(db_sessionmaker, album_id) == [
        "Electronic",
        "French House",
        "House",
    ]


async def test_prefer_file_falls_back_to_provider(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    untagged = tmp_path / "01 - One More Time.mp3"
    _make_mp3(untagged, genre=None)
    album_id = await _seed_album(db_sessionmaker, paths=[untagged])

    provider = _album_provider(("Rock",))
    matcher = _matcher(db_settings, db_sessionmaker, provider)
    try:
        await matcher.match_item(album_id)
    finally:
        await matcher.close()

    assert await _album_genres(db_sessionmaker, album_id) == ["Rock"]


async def test_file_source_ignores_provider_genres(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    db_settings.music_genre_source = "file"
    untagged = tmp_path / "01 - One More Time.mp3"
    _make_mp3(untagged, genre=None)
    album_id = await _seed_album(db_sessionmaker, paths=[untagged])

    provider = _album_provider(("Rock",))
    matcher = _matcher(db_settings, db_sessionmaker, provider)
    try:
        await matcher.match_item(album_id)
    finally:
        await matcher.close()

    assert await _album_genres(db_sessionmaker, album_id) == []


async def test_provider_source_ignores_file_genres(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    db_settings.music_genre_source = "provider"
    tagged = tmp_path / "01 - One More Time.mp3"
    _make_mp3(tagged, genre="Electronic")
    album_id = await _seed_album(db_sessionmaker, paths=[tagged])

    provider = _album_provider(("Rock",))
    matcher = _matcher(db_settings, db_sessionmaker, provider)
    try:
        await matcher.match_item(album_id)
    finally:
        await matcher.close()

    assert await _album_genres(db_sessionmaker, album_id) == ["Rock"]


async def test_scan_backfills_file_genres_once(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    music_dir = tmp_path / "music"
    album_dir = music_dir / "Daft Punk" / "Discovery"
    album_dir.mkdir(parents=True)
    _make_mp3(album_dir / "01 - One More Time.mp3", genre="Electronic")

    library_id = "lib-scan-genre"
    async with db_sessionmaker() as session:
        from app.db.models import LibraryPath

        lib = Library(id=library_id, name="Music", type="music")
        lib.paths.append(LibraryPath(id="lp-genre", library_id=library_id, path=str(music_dir)))
        session.add(lib)
        await session.commit()

    scanner = LibraryScanner(db_settings, db_sessionmaker)
    await scanner.scan_library(library_id)

    async with db_sessionmaker() as session:
        album_id = await session.scalar(
            select(MediaItem.id).where(MediaItem.type == "album", MediaItem.title == "Discovery")
        )
    assert album_id is not None
    assert await _album_genres(db_sessionmaker, album_id) == ["Electronic"]


async def test_scan_backfill_replaces_stale_provider_genres(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    tagged = tmp_path / "01 - One More Time.mp3"
    _make_mp3(tagged, genre="Electronic")
    album_id = await _seed_album(db_sessionmaker, paths=[tagged])

    async with db_sessionmaker() as session:
        genre = Genre(id="genre-rock", name="Rock")
        session.add(genre)
        await session.flush()
        session.add(ItemGenre(item_id=album_id, genre_id=genre.id))
        await session.commit()

    assert await _album_genres(db_sessionmaker, album_id) == ["Rock"]

    tracked = tmp_path / "tracked.mp3"
    _make_mp3(tracked, genre="Electronic")
    library_id = "lib-genre"
    async with db_sessionmaker() as session:
        library = await session.get(Library, library_id)
        assert library is not None
        from app.db.models import LibraryPath

        library.paths.append(
            LibraryPath(id="lp-genre-backfill", library_id=library_id, path=str(tmp_path))
        )
        await session.commit()

    # The first scan after switching source backfills even albums that are
    # already matched, replacing provider genres with the file tags.
    scanner = LibraryScanner(db_settings, db_sessionmaker)
    await scanner.scan_library(library_id)

    assert await _album_genres(db_sessionmaker, album_id) == ["Electronic"]

    async with db_sessionmaker() as session:
        from app.db.models import Setting

        marker = await session.get(Setting, f"music.genre_source_sync.{library_id}")
    assert marker is not None


async def test_scan_uses_provider_search_when_no_musicbrainz_id(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    tagged = tmp_path / "01 - One More Time.mp3"
    _make_mp3(tagged, genre="Electronic")
    album_id = await _seed_album(db_sessionmaker, paths=[tagged], musicbrainz_id=None)

    provider = FakeAlbumProvider(
        album_results=[SearchResult("musicbrainz", "mb-album", "Discovery", 2001)],
        album_details={
            "mb-album": AlbumMetadata(
                provider="musicbrainz",
                provider_id="mb-album",
                title="Discovery",
            )
        },
    )
    matcher = _matcher(db_settings, db_sessionmaker, provider)
    try:
        await matcher.match_item(album_id)
    finally:
        await matcher.close()

    assert provider.album_search_calls == [("Discovery", "Daft Punk")]
    assert await _album_genres(db_sessionmaker, album_id) == ["Electronic"]
