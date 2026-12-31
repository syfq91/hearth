"""Integration tests for scanning book and comic libraries."""

import io
import zipfile
from pathlib import Path

import pypdf
import pytest
from PIL import Image as PILImage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import (
    Author,
    Image,
    Library,
    LibraryPath,
    MediaItem,
)
from app.services.images.pipeline import ImagePipeline
from app.services.metadata.matching import MetadataMatcher
from app.services.scanner.scanner import LibraryScanner


def _create_img(color: str = "red") -> bytes:
    img = PILImage.new("RGB", (30, 40), color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _create_epub(
    path: Path,
    title: str = "Dune",
    author: str = "Frank Herbert",
    series: str | None = "Dune Chronicles",
    series_index: float | None = 1.0,
    isbn: str | None = "9780441172719",
) -> None:
    container_xml = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
    <rootfiles>
        <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
    </rootfiles>
</container>"""

    series_meta = ""
    if series:
        series_meta += f'<meta name="calibre:series" content="{series}"/>\n'
    if series_index is not None:
        series_meta += f'<meta name="calibre:series_index" content="{series_index}"/>\n'

    isbn_tag = f'<dc:identifier id="isbn" opf:scheme="ISBN">{isbn}</dc:identifier>' if isbn else ""

    opf_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0">
    <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">
        <dc:title>{title}</dc:title>
        <dc:creator>{author}</dc:creator>
        {isbn_tag}
        <dc:language>en</dc:language>
        <dc:publisher>Chilton Books</dc:publisher>
        <dc:date>1965-08-01</dc:date>
        {series_meta}
    </metadata>
    <manifest>
        <item id="cover" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>
    </manifest>
</package>"""

    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("META-INF/container.xml", container_xml)
        zf.writestr("OEBPS/content.opf", opf_xml)
        zf.writestr("OEBPS/cover.jpg", _create_img(color="blue"))


def _create_cbz(path: Path, title: str, series: str, number: str, writer: str) -> None:
    comic_info = f"""<?xml version="1.0"?>
<ComicInfo>
  <Title>{title}</Title>
  <Series>{series}</Series>
  <Number>{number}</Number>
  <Writer>{writer}</Writer>
  <PageCount>2</PageCount>
</ComicInfo>"""

    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ComicInfo.xml", comic_info)
        zf.writestr("01.jpg", _create_img(color="green"))
        zf.writestr("02.jpg", _create_img(color="yellow"))


def _create_pdf(path: Path, title: str, author: str) -> None:
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=200, height=300)
    writer.add_metadata({"/Title": title, "/Author": author})
    with open(path, "wb") as f:
        writer.write(f)


@pytest.mark.asyncio
async def test_scan_book_library(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    db_settings.scan_missing_grace_hours = 0
    media_root = db_settings.media_dir / "books_test"
    media_root.mkdir(parents=True)

    # 1. Book with multiple formats: Dune.epub and Dune.pdf in Dune folder
    dune_dir = media_root / "Frank Herbert" / "Dune"
    dune_dir.mkdir(parents=True)
    _create_epub(dune_dir / "Dune.epub")
    _create_pdf(dune_dir / "Dune.pdf", title="Dune", author="Frank Herbert")

    # 2. Comic: Watchmen #1
    comics_dir = media_root / "Alan Moore" / "Watchmen"
    comics_dir.mkdir(parents=True)
    _create_cbz(
        comics_dir / "Watchmen #1.cbz",
        title="Chapter 1",
        series="Watchmen",
        number="1",
        writer="Alan Moore",
    )

    # 3. Create Library in database
    lib_id = "lib-books-1"
    async with db_sessionmaker() as session:
        lib = Library(id=lib_id, name="Books", type="book")
        lib.paths.append(LibraryPath(id="lp-b1", library_id=lib_id, path=str(media_root)))
        session.add(lib)
        await session.commit()

    # 4. Run Scanner with ImagePipeline
    img_pipeline = ImagePipeline(settings=db_settings, sessionmaker=db_sessionmaker)
    matcher = MetadataMatcher(db_settings, db_sessionmaker, providers=[], artwork=img_pipeline)
    scanner = LibraryScanner(db_settings, db_sessionmaker, matcher=matcher)
    stats = await scanner.scan_library(lib_id)

    assert stats.added == 3  # 3 files total: 2 for Dune, 1 for Watchmen
    assert stats.added_items == 2  # 2 distinct book items: Dune and Watchmen
    assert stats.images_stored >= 1

    # 5. Verify database contents
    async with db_sessionmaker() as session:
        items = list(await session.scalars(select(MediaItem).where(MediaItem.library_id == lib_id)))
        assert len(items) == 2

        dune_item = next(it for it in items if it.title == "Dune")
        assert dune_item.type == "book"
        assert len(dune_item.files) == 2
        file_containers = {f.container for f in dune_item.files}
        assert file_containers == {"epub", "pdf"}

        assert dune_item.book is not None
        assert dune_item.book.isbn == "9780441172719"
        assert dune_item.book.author is not None
        assert dune_item.book.author.name == "Frank Herbert"
        assert dune_item.book.series is not None
        assert dune_item.book.series.name == "Dune Chronicles"
        assert dune_item.book.series_index == 1.0

        # Check artwork stored
        dune_images = list(
            await session.scalars(select(Image).where(Image.item_id == dune_item.id))
        )
        assert len(dune_images) >= 1
        assert dune_images[0].kind == "poster"

        watchmen_item = next(it for it in items if "Watchmen" in it.title or it.book.series)
        assert watchmen_item.book.author is not None
        assert watchmen_item.book.author.name == "Alan Moore"
        assert watchmen_item.book.series.name == "Watchmen"

    # 6. Delete one format of Dune (e.g. Dune.pdf) and re-scan: Book item should stay!
    (dune_dir / "Dune.pdf").unlink()
    stats2 = await scanner.scan_library(lib_id)
    assert stats2.removed == 1

    async with db_sessionmaker() as session:
        reloaded_dune = await session.get(MediaItem, dune_item.id)
        assert reloaded_dune is not None
        assert len(reloaded_dune.files) == 1
        assert reloaded_dune.files[0].container == "epub"

    # 7. Delete all files in Watchmen: Book, Author and Series should be cleaned up!
    (comics_dir / "Watchmen #1.cbz").unlink()
    stats3 = await scanner.scan_library(lib_id)
    assert stats3.removed == 1

    async with db_sessionmaker() as session:
        remaining_items = list(
            await session.scalars(select(MediaItem).where(MediaItem.library_id == lib_id))
        )
        assert len(remaining_items) == 1
        assert remaining_items[0].id == dune_item.id

        authors = list(await session.scalars(select(Author)))
        author_names = {a.name for a in authors}
        assert "Frank Herbert" in author_names
        assert "Alan Moore" not in author_names


@pytest.mark.asyncio
async def test_scan_books_with_per_file_opf_sidecars(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Two EPUBs in one folder keep their own metadata from stem-named OPFs."""
    db_settings.scan_missing_grace_hours = 0
    media_root = db_settings.media_dir / "books_shared_test"
    media_root.mkdir(parents=True)

    _create_epub(
        media_root / "Dune.epub",
        title="Embedded Dune",
        author="Embedded Author",
        series=None,
        series_index=None,
        isbn=None,
    )
    _create_epub(
        media_root / "Foundation.epub",
        title="Embedded Foundation",
        author="Embedded Author",
        series=None,
        series_index=None,
        isbn=None,
    )

    def write_opf(path: Path, title: str) -> None:
        path.write_text(
            '<?xml version="1.0" encoding="utf-8"?>'
            '<package xmlns="http://www.idpf.org/2007/opf" version="2.0">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f"<dc:title>{title}</dc:title>"
            "<dc:creator>Local Author</dc:creator>"
            "</metadata></package>",
            encoding="utf-8",
        )

    write_opf(media_root / "Dune.opf", "Dune Local")
    write_opf(media_root / "Foundation.opf", "Foundation Local")

    lib_id = "lib-books-shared"
    async with db_sessionmaker() as session:
        lib = Library(id=lib_id, name="Shared Books", type="book")
        lib.paths.append(LibraryPath(id="lp-bs", library_id=lib_id, path=str(media_root)))
        session.add(lib)
        await session.commit()

    img_pipeline = ImagePipeline(settings=db_settings, sessionmaker=db_sessionmaker)
    matcher = MetadataMatcher(db_settings, db_sessionmaker, providers=[], artwork=img_pipeline)
    scanner = LibraryScanner(db_settings, db_sessionmaker, matcher=matcher)
    stats = await scanner.scan_library(lib_id)

    assert stats.added_items == 2

    async with db_sessionmaker() as session:
        items = list(await session.scalars(select(MediaItem).where(MediaItem.library_id == lib_id)))
        assert {item.title for item in items} == {"Dune Local", "Foundation Local"}
        assert all(item.book is not None and item.book.author is not None for item in items)
        assert {item.book.author.name for item in items} == {"Local Author"}


@pytest.mark.asyncio
async def test_scan_comics_with_per_file_comic_info_sidecars(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Two CBZs in one folder keep their own metadata from <stem>.xml sidecars."""
    db_settings.scan_missing_grace_hours = 0
    media_root = db_settings.media_dir / "comics_shared_test"
    media_root.mkdir(parents=True)

    _create_cbz(
        media_root / "Watchmen #1.cbz",
        title="Embedded One",
        series="Embedded Series",
        number="1",
        writer="Embedded Writer",
    )
    _create_cbz(
        media_root / "Watchmen #2.cbz",
        title="Embedded Two",
        series="Embedded Series",
        number="2",
        writer="Embedded Writer",
    )

    for filename, title, number, writer in (
        ("Watchmen #1.xml", "Chapter One", "1", "Alan Moore"),
        ("Watchmen #2.xml", "Chapter Two", "2", "Dave Gibbons"),
    ):
        (media_root / filename).write_text(
            '<?xml version="1.0"?>'
            "<ComicInfo>"
            f"<Title>{title}</Title>"
            "<Series>Watchmen</Series>"
            f"<Number>{number}</Number>"
            f"<Writer>{writer}</Writer>"
            "<Year>1986</Year>"
            "<PageCount>2</PageCount>"
            "</ComicInfo>",
            encoding="utf-8",
        )

    lib_id = "lib-comics-shared"
    async with db_sessionmaker() as session:
        lib = Library(id=lib_id, name="Shared Comics", type="book")
        lib.paths.append(LibraryPath(id="lp-cs", library_id=lib_id, path=str(media_root)))
        session.add(lib)
        await session.commit()

    img_pipeline = ImagePipeline(settings=db_settings, sessionmaker=db_sessionmaker)
    matcher = MetadataMatcher(db_settings, db_sessionmaker, providers=[], artwork=img_pipeline)
    scanner = LibraryScanner(db_settings, db_sessionmaker, matcher=matcher)
    stats = await scanner.scan_library(lib_id)

    assert stats.added_items == 2

    async with db_sessionmaker() as session:
        items = list(await session.scalars(select(MediaItem).where(MediaItem.library_id == lib_id)))
        by_title = {item.title: item for item in items}
        assert set(by_title) == {"Chapter One", "Chapter Two"}
        one = by_title["Chapter One"]
        two = by_title["Chapter Two"]
        assert one.book is not None and two.book is not None
        assert one.book.series is not None and two.book.series is not None
        assert one.book.series.name == two.book.series.name == "Watchmen"
        assert one.book.series_index == 1.0
        assert two.book.series_index == 2.0
        assert one.book.author is not None and one.book.author.name == "Alan Moore"
        assert two.book.author is not None and two.book.author.name == "Dave Gibbons"


async def test_refresh_book_recovers_missing_cbz_embedded_cover_when_no_online_provider(
    tmp_path: Path,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """When no online provider matches, metadata refresh extracts the CBZ cover."""
    media_root = tmp_path / "media"
    media_root.mkdir(exist_ok=True)
    _create_cbz(
        media_root / "Manga Vol 01.cbz",
        title="Manga Vol 01",
        series="Manga",
        number="1",
        writer="Author",
    )

    lib_id = "lib-cbz-refresh"
    async with db_sessionmaker() as session:
        lib = Library(id=lib_id, name="Manga", type="book")
        lib.paths.append(LibraryPath(id="lp-cbz-refresh", library_id=lib_id, path=str(media_root)))
        session.add(lib)
        await session.commit()

    img_pipeline = ImagePipeline(settings=db_settings, sessionmaker=db_sessionmaker)
    matcher = MetadataMatcher(db_settings, db_sessionmaker, providers=[], artwork=img_pipeline)
    scanner = LibraryScanner(db_settings, db_sessionmaker, matcher=matcher)
    await scanner.scan_library(lib_id)

    async with db_sessionmaker() as session:
        item = await session.scalar(select(MediaItem).where(MediaItem.library_id == lib_id))
        assert item is not None
        item_id = item.id
        img = await session.scalar(select(Image).where(Image.item_id == item_id))
        assert img is not None
        old_id = img.id
        old_path = Path(img.local_path)
        assert old_path.is_file()
        old_path.unlink()

    result = await matcher.match_item(item_id, force=True)
    assert result.state == "unmatched"
    assert result.images == 1

    async with db_sessionmaker() as session:
        images = list(await session.scalars(select(Image).where(Image.item_id == item_id)))
        assert len(images) == 1
        assert images[0].id != old_id
        assert images[0].provider == "embedded"
        assert images[0].is_primary is True
        assert Path(images[0].local_path).is_file()


async def test_refresh_book_recovers_epub_embedded_cover_when_online_match_has_no_images(
    tmp_path: Path,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """When an online match returns no images, metadata refresh falls back to EPUB cover."""
    from app.services.metadata.base import BookMetadata, SearchResult

    class _NoImageBookProvider:
        name = "fakebooks"
        enabled = True
        media_types = ("book",)

        async def search_book(self, title: str, author: str | None = None, isbn: str | None = None):
            return [SearchResult(provider=self.name, provider_id="bk-1", title=title)]

        async def fetch_book_details(self, provider_id: str):
            return BookMetadata(
                provider=self.name, provider_id=provider_id, title="Dune", images=()
            )

        async def fetch_book_images(self, provider_id: str):
            return []

    media_root = tmp_path / "media"
    media_root.mkdir(exist_ok=True)
    _create_epub(media_root / "Dune.epub", title="Dune")

    lib_id = "lib-epub-refresh"
    async with db_sessionmaker() as session:
        lib = Library(id=lib_id, name="Novels", type="book")
        lib.paths.append(LibraryPath(id="lp-epub-refresh", library_id=lib_id, path=str(media_root)))
        session.add(lib)
        await session.commit()

    img_pipeline = ImagePipeline(settings=db_settings, sessionmaker=db_sessionmaker)
    matcher = MetadataMatcher(
        db_settings,
        db_sessionmaker,
        providers=[_NoImageBookProvider()],  # type: ignore[list-item]
        artwork=img_pipeline,
    )
    scanner = LibraryScanner(db_settings, db_sessionmaker, matcher=matcher)
    await scanner.scan_library(lib_id)

    async with db_sessionmaker() as session:
        item = await session.scalar(select(MediaItem).where(MediaItem.library_id == lib_id))
        assert item is not None
        item_id = item.id
        img = await session.scalar(select(Image).where(Image.item_id == item_id))
        assert img is not None
        old_id = img.id
        Path(img.local_path).unlink()

    result = await matcher.match_item(item_id, force=True)
    assert result.state == "matched"
    assert result.images == 1

    async with db_sessionmaker() as session:
        images = list(await session.scalars(select(Image).where(Image.item_id == item_id)))
        assert len(images) == 1
        assert images[0].id != old_id
        assert images[0].provider == "embedded"
        assert images[0].is_primary is True
        assert Path(images[0].local_path).is_file()


async def test_refresh_book_overwrites_fields_from_updated_opf_sidecar(
    tmp_path: Path,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Forced metadata refresh overwrites existing book fields from an updated OPF sidecar."""
    media_root = tmp_path / "media"
    book_dir = media_root / "Dune"
    book_dir.mkdir(parents=True)
    _create_epub(book_dir / "Dune.epub", title="Dune")
    opf_path = book_dir / "Dune.opf"
    opf_path.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>Dune (Original)</dc:title>
    <dc:creator>Old Author</dc:creator>
    <dc:description>Old description</dc:description>
    <dc:publisher>Old Press</dc:publisher>
    <dc:date>1965</dc:date>
    <dc:language>en</dc:language>
  </metadata>
</package>""",
        encoding="utf-8",
    )

    lib_id = "lib-opf-refresh"
    async with db_sessionmaker() as session:
        lib = Library(id=lib_id, name="Books", type="book")
        lib.paths.append(LibraryPath(id="lp-opf-refresh", library_id=lib_id, path=str(media_root)))
        session.add(lib)
        await session.commit()

    img_pipeline = ImagePipeline(settings=db_settings, sessionmaker=db_sessionmaker)
    matcher = MetadataMatcher(db_settings, db_sessionmaker, providers=[], artwork=img_pipeline)
    scanner = LibraryScanner(db_settings, db_sessionmaker, matcher=matcher)
    await scanner.scan_library(lib_id)

    async with db_sessionmaker() as session:
        item = await session.scalar(select(MediaItem).where(MediaItem.library_id == lib_id))
        assert item is not None
        item_id = item.id
        assert item.title == "Dune (Original)"
        assert item.overview == "Old description"
        assert item.year == 1965
        assert item.book is not None
        assert item.book.publisher == "Old Press"
        assert item.book.author is not None and item.book.author.name == "Old Author"

    # Update the sidecar (omit dc:language to verify blank/missing fields keep old DB value).
    opf_path.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>Dune (Revised)</dc:title>
    <dc:creator>Frank Herbert</dc:creator>
    <dc:description>Updated description</dc:description>
    <dc:publisher>Chilton Books</dc:publisher>
    <dc:date>1966</dc:date>
  </metadata>
</package>""",
        encoding="utf-8",
    )

    result = await matcher.match_item(item_id, force=True)
    assert result.state == "matched"
    assert result.provider == "local"

    async with db_sessionmaker() as session:
        item = await session.get(MediaItem, item_id)
        assert item is not None
        assert item.title == "Dune (Revised)"
        assert item.overview == "Updated description"
        assert item.year == 1966
        assert item.book is not None
        assert item.book.publisher == "Chilton Books"
        assert item.book.language == "en"
        assert item.book.author is not None and item.book.author.name == "Frank Herbert"


async def test_refresh_comic_overwrites_fields_from_updated_comicinfo_sidecar(
    tmp_path: Path,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Forced metadata refresh overwrites existing comic fields from updated ComicInfo XML."""
    media_root = tmp_path / "media"
    media_root.mkdir(exist_ok=True)
    _create_cbz(
        media_root / "Watchmen #1.cbz",
        title="Embedded One",
        series="Embedded Series",
        number="1",
        writer="Embedded Writer",
    )
    sidecar = media_root / "Watchmen #1.xml"
    sidecar.write_text(
        '<?xml version="1.0"?>'
        "<ComicInfo>"
        "<Title>Old Chapter</Title>"
        "<Writer>Old Writer</Writer>"
        "<Summary>Old summary</Summary>"
        "<Publisher>Old Pub</Publisher>"
        "<Year>1985</Year>"
        "<PageCount>10</PageCount>"
        "<CommunityRating>3.0</CommunityRating>"
        "</ComicInfo>",
        encoding="utf-8",
    )

    lib_id = "lib-comic-refresh"
    async with db_sessionmaker() as session:
        lib = Library(id=lib_id, name="Comics", type="book")
        lib.paths.append(
            LibraryPath(id="lp-comic-refresh", library_id=lib_id, path=str(media_root))
        )
        session.add(lib)
        await session.commit()

    img_pipeline = ImagePipeline(settings=db_settings, sessionmaker=db_sessionmaker)
    matcher = MetadataMatcher(db_settings, db_sessionmaker, providers=[], artwork=img_pipeline)
    scanner = LibraryScanner(db_settings, db_sessionmaker, matcher=matcher)
    await scanner.scan_library(lib_id)

    async with db_sessionmaker() as session:
        item = await session.scalar(select(MediaItem).where(MediaItem.library_id == lib_id))
        assert item is not None
        item_id = item.id
        assert item.title == "Old Chapter"
        assert item.overview == "Old summary"
        assert item.year == 1985
        assert item.rating == 6.0
        assert item.book is not None
        assert item.book.publisher == "Old Pub"
        assert item.book.page_count == 10
        assert item.book.author is not None and item.book.author.name == "Old Writer"

    sidecar.write_text(
        '<?xml version="1.0"?>'
        "<ComicInfo>"
        "<Title>At Midnight, All the Agents...</Title>"
        "<Writer>Alan Moore</Writer>"
        "<Summary>Updated summary</Summary>"
        "<Publisher>DC Comics</Publisher>"
        "<Year>1986</Year>"
        "<PageCount>32</PageCount>"
        "<CommunityRating>4.5</CommunityRating>"
        "</ComicInfo>",
        encoding="utf-8",
    )

    result = await matcher.match_item(item_id, force=True)
    assert result.state == "matched"
    assert result.provider == "local"

    async with db_sessionmaker() as session:
        item = await session.get(MediaItem, item_id)
        assert item is not None
        assert item.title == "At Midnight, All the Agents..."
        assert item.overview == "Updated summary"
        assert item.year == 1986
        assert item.rating == 9.0
        assert item.book is not None
        assert item.book.publisher == "DC Comics"
        assert item.book.page_count == 32
        assert item.book.author is not None and item.book.author.name == "Alan Moore"


@pytest.mark.asyncio
async def test_scan_same_series_name_in_two_book_libraries_stays_separate(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Scanning identical series names across two book libraries creates distinct BookSeries."""
    from app.db.models import BookSeries

    novels_root = db_settings.media_dir / "novels_lib"
    manga_root = db_settings.media_dir / "manga_lib"
    novels_root.mkdir(parents=True)
    manga_root.mkdir(parents=True)

    _create_epub(
        novels_root / "Vol 1.epub",
        title="Volume 1",
        author="Author One",
        series="Shared Title",
        series_index=1.0,
        isbn=None,
    )
    _create_cbz(
        manga_root / "Vol 1.cbz",
        title="Volume 1",
        series="Shared Title",
        number="1",
        writer="Author One",
    )

    async with db_sessionmaker() as session:
        novels_lib = Library(id="lib-novels", name="Novels", type="book")
        novels_lib.paths.append(
            LibraryPath(id="lp-novels", library_id="lib-novels", path=str(novels_root))
        )
        manga_lib = Library(id="lib-manga", name="Manga", type="book")
        manga_lib.paths.append(
            LibraryPath(id="lp-manga", library_id="lib-manga", path=str(manga_root))
        )
        session.add_all([novels_lib, manga_lib])
        await session.commit()

    img_pipeline = ImagePipeline(settings=db_settings, sessionmaker=db_sessionmaker)
    matcher = MetadataMatcher(db_settings, db_sessionmaker, providers=[], artwork=img_pipeline)
    scanner = LibraryScanner(db_settings, db_sessionmaker, matcher=matcher)

    await scanner.scan_library("lib-novels")
    await scanner.scan_library("lib-manga")

    async with db_sessionmaker() as session:
        series_rows = list(
            await session.scalars(select(BookSeries).where(BookSeries.name == "Shared Title"))
        )
        assert len(series_rows) == 2
        assert {s.library_id for s in series_rows} == {"lib-novels", "lib-manga"}

        items = list(await session.scalars(select(MediaItem).where(MediaItem.type == "book")))
        by_lib = {it.library_id: it for it in items}
        assert by_lib["lib-novels"].book is not None
        assert by_lib["lib-manga"].book is not None
        assert by_lib["lib-novels"].book.series_id != by_lib["lib-manga"].book.series_id
