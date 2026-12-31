"""Unit tests for book readers: EPUB, CBZ, PDF, and CBR."""

import io
import zipfile
from pathlib import Path

import pypdf
import pytest
from PIL import Image as PILImage

from app.services.media.books import (
    extract_comic_page,
    parse_comic_info,
    read_book_metadata,
    read_cbz_metadata,
    read_epub_metadata,
    read_pdf_metadata,
)


def _create_test_image(width: int = 20, height: int = 30, color: str = "red") -> bytes:
    img = PILImage.new("RGB", (width, height), color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def _create_minimal_epub(
    path: Path,
    title: str = "Dune",
    author: str = "Frank Herbert",
    series: str | None = "Dune Chronicles",
    series_index: float | None = 1.0,
    isbn: str | None = "9780441172719",
    overview: str | None = "A science fiction masterpiece.",
    include_cover: bool = True,
) -> None:
    cover_bytes = _create_test_image(color="blue") if include_cover else None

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
    overview_tag = f"<dc:description>{overview}</dc:description>" if overview else ""
    cover_item = (
        '<item id="cover-img" href="images/cover.jpg" '
        'media-type="image/jpeg" properties="cover-image"/>'
        if include_cover
        else ""
    )

    opf_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="pub-id">
    <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">
        <dc:title>{title}</dc:title>
        <dc:creator>{author}</dc:creator>
        {overview_tag}
        {isbn_tag}
        <dc:language>en</dc:language>
        <dc:publisher>Chilton Books</dc:publisher>
        <dc:date>1965-08-01</dc:date>
        {series_meta}
    </metadata>
    <manifest>
        <item id="chapter1" href="chap1.xhtml" media-type="application/xhtml+xml"/>
        {cover_item}
    </manifest>
    <spine>
        <itemref idref="chapter1"/>
    </spine>
</package>"""

    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml)
        zf.writestr("OEBPS/content.opf", opf_xml)
        zf.writestr(
            "OEBPS/chap1.xhtml", "<html><body><p>Beginnings are delicate.</p></body></html>"
        )
        if cover_bytes:
            zf.writestr("OEBPS/images/cover.jpg", cover_bytes)


def _create_minimal_cbz(
    path: Path,
    title: str = "Issue 1",
    series: str = "Watchmen",
    number: str = "1",
    writer: str = "Alan Moore",
    page_count: int = 3,
    manga: str | None = None,
) -> None:
    manga_tag = f"\n  <Manga>{manga}</Manga>" if manga is not None else ""
    comic_info = f"""<?xml version="1.0"?>
<ComicInfo xmlns:xsd="http://www.w3.org/2001/XMLSchema"
           xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <Title>{title}</Title>
  <Series>{series}</Series>
  <Number>{number}</Number>
  <Writer>{writer}</Writer>
  <Summary>Who watches the watchmen?</Summary>
  <Year>1986</Year>
  <PageCount>{page_count}</PageCount>{manga_tag}
</ComicInfo>"""

    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ComicInfo.xml", comic_info)
        for i in range(1, page_count + 1):
            zf.writestr(f"page_{i:03d}.jpg", _create_test_image(color="green"))


def _create_minimal_pdf(
    path: Path,
    title: str = "The Art of War",
    author: str = "Sun Tzu",
    subject: str = "Strategy",
    pages: int = 2,
) -> None:
    writer = pypdf.PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=300)
    writer.add_metadata(
        {
            "/Title": title,
            "/Author": author,
            "/Subject": subject,
        }
    )
    with open(path, "wb") as f:
        writer.write(f)


def test_read_epub_metadata(tmp_path: Path) -> None:
    epub_file = tmp_path / "dune.epub"
    _create_minimal_epub(epub_file)

    meta = read_epub_metadata(epub_file)
    assert meta.title == "Dune"
    assert meta.author == "Frank Herbert"
    assert meta.series == "Dune Chronicles"
    assert meta.series_index == 1.0
    assert meta.isbn == "9780441172719"
    assert meta.publisher == "Chilton Books"
    assert meta.published_date == "1965-08-01"
    assert meta.overview == "A science fiction masterpiece."
    assert meta.cover_data is not None
    assert meta.cover_mime == "image/jpeg"


def test_read_cbz_metadata_and_pages(tmp_path: Path) -> None:
    cbz_file = tmp_path / "watchmen_01.cbz"
    _create_minimal_cbz(cbz_file, page_count=3)

    meta = read_cbz_metadata(cbz_file)
    assert meta.title == "Issue 1"
    assert meta.series == "Watchmen"
    assert meta.series_index == 1.0
    assert meta.author == "Alan Moore"
    assert meta.page_count == 3
    assert meta.reading_direction is None
    assert meta.overview == "Who watches the watchmen?"
    assert meta.cover_data is not None

    # Test extracting pages
    p1_data, p1_mime = extract_comic_page(cbz_file, 1)
    assert len(p1_data) > 0
    assert p1_mime == "image/jpeg"

    p3_data, p3_mime = extract_comic_page(cbz_file, 3)
    assert len(p3_data) > 0

    with pytest.raises(IndexError):
        extract_comic_page(cbz_file, 0)

    with pytest.raises(IndexError):
        extract_comic_page(cbz_file, 4)


@pytest.mark.parametrize(
    ("manga_value", "expected"),
    [
        ("Yes", "rtl"),
        ("YesAndRightToLeft", "rtl"),
        ("yesandrighttoleft", "rtl"),
        ("No", "ltr"),
        ("no", "ltr"),
        ("Unknown", None),
        ("", None),
    ],
)
def test_parse_comic_info_reading_direction(manga_value: str, expected: str | None) -> None:
    xml = f"<ComicInfo><Title>Test</Title><Manga>{manga_value}</Manga></ComicInfo>".encode()
    assert parse_comic_info(xml).reading_direction == expected


def test_read_cbz_metadata_reading_direction(tmp_path: Path) -> None:
    cbz_file = tmp_path / "manga_01.cbz"
    _create_minimal_cbz(cbz_file, page_count=1, manga="YesAndRightToLeft")
    assert read_cbz_metadata(cbz_file).reading_direction == "rtl"


def test_parse_comic_info_v21_tier1_and_tier2() -> None:
    from app.services.media.books import deleted_page_indices, resolve_comic_page_annotations

    xml = b"""<?xml version="1.0"?>
<ComicInfo>
    <Title>Issue One</Title>
    <Series>Saga</Series>
    <Number>1</Number>
    <Count>12</Count>
    <Volume>2</Volume>
    <Year>2024</Year>
    <Month>3</Month>
    <Day>15</Day>
    <Publisher>Image Comics</Publisher>
    <LanguageISO>en</LanguageISO>
    <GTIN>9781607066019</GTIN>
    <Genre>Sci-Fi, Fantasy, Sci-Fi</Genre>
    <CommunityRating>4.5</CommunityRating>
    <AgeRating>Mature 17+</AgeRating>
    <Pages>
        <Page Image="0" Type="Story" />
        <Page Image="1" Type="FrontCover" Bookmark="Cover" />
        <Page Image="2" Type="Deleted" />
        <Page Image="3" Type="Story" DoublePage="true" Bookmark="Chapter 1" />
    </Pages>
</ComicInfo>"""

    info = parse_comic_info(xml)
    assert info.volume == 2
    assert info.issue_count == 12
    assert info.published_date == "2024-03-15"
    assert info.publisher == "Image Comics"
    assert info.language == "en"
    assert info.isbn == "9781607066019"
    assert info.genres == ("Sci-Fi", "Fantasy")
    assert info.rating == 9.0
    assert info.content_rating == "Mature 17+"
    assert len(info.comic_pages) == 4

    stored = [p.to_dict() for p in info.comic_pages]
    assert deleted_page_indices(stored) == {2}
    double_pages, bookmarks = resolve_comic_page_annotations(stored)
    # Image 0 -> p1, Image 1 -> p2, Image 2 deleted, Image 3 -> p3
    assert double_pages == [3]
    assert bookmarks == [(2, "Cover"), (3, "Chapter 1")]


def test_detect_book_format_magic_bytes(tmp_path: Path) -> None:
    from app.services.media.books import detect_book_format

    # PDF magic bytes override wrong extension
    fake_pdf = tmp_path / "manual.cbz"
    fake_pdf.write_bytes(b"%PDF-1.7\n...")
    assert detect_book_format(fake_pdf) == "pdf"

    # RAR magic bytes override wrong extension
    fake_cbr = tmp_path / "issue.zip"
    fake_cbr.write_bytes(b"Rar!\x1a\x07\x01\x00" + b"\x00" * 16)
    assert detect_book_format(fake_cbr) == "cbr"

    # ZIP with META-INF/container.xml is detected as epub even with .cbz extension
    fake_epub = tmp_path / "novel.cbz"
    with zipfile.ZipFile(fake_epub, "w") as zf:
        zf.writestr("META-INF/container.xml", "<container/>")
    assert detect_book_format(fake_epub) == "epub"

    # ZIP with image entries is detected as cbz even with .epub extension
    fake_cbz = tmp_path / "comic.epub"
    with zipfile.ZipFile(fake_cbz, "w") as zf:
        zf.writestr("001.jpg", b"\xff\xd8\xff")
    assert detect_book_format(fake_cbz) == "cbz"

    # Fallback to extension when header is unrecognized
    mobi = tmp_path / "book.mobi"
    mobi.write_bytes(b"unknown")
    assert detect_book_format(mobi) == "mobi"


def test_read_cbz_metadata_front_cover_and_deleted_pages(tmp_path: Path) -> None:
    import zipfile

    from app.services.media.books import deleted_page_indices

    cbz_file = tmp_path / "pages.cbz"
    comic_info = """<ComicInfo>
    <Title>Special</Title>
    <Pages>
        <Page Image="0" Type="Story" />
        <Page Image="1" Type="Deleted" />
        <Page Image="2" Type="FrontCover" />
    </Pages>
</ComicInfo>"""
    with zipfile.ZipFile(cbz_file, "w") as zf:
        zf.writestr("page_1.jpg", b"STORY")
        zf.writestr("page_2.jpg", b"DELETED")
        zf.writestr("page_3.jpg", b"COVER")
        zf.writestr("ComicInfo.xml", comic_info)

    meta = read_cbz_metadata(cbz_file)
    assert meta.cover_data == b"COVER"
    assert meta.page_count == 2

    deleted = deleted_page_indices([p.to_dict() for p in meta.comic_pages])
    p1, _ = extract_comic_page(cbz_file, 1, deleted_indices=deleted)
    p2, _ = extract_comic_page(cbz_file, 2, deleted_indices=deleted)
    assert p1 == b"STORY"
    assert p2 == b"COVER"
    with pytest.raises(IndexError):
        extract_comic_page(cbz_file, 3, deleted_indices=deleted)


def test_comic_age_rating_levels() -> None:
    from app.services.ratings import is_rating_permitted, rating_level

    assert rating_level("Everyone") == 1
    assert rating_level("Everyone 10+") == 2
    assert rating_level("Teen") == 3
    assert rating_level("Mature 17+") == 4
    assert rating_level("Adults Only 18+") == 5
    assert is_rating_permitted("Everyone", "PG") is True
    assert is_rating_permitted("Mature 17+", "PG-13") is False
    assert is_rating_permitted("Teen", "PG-13") is True


def test_read_pdf_metadata(tmp_path: Path) -> None:
    pdf_file = tmp_path / "art_of_war.pdf"
    _create_minimal_pdf(pdf_file, pages=2)

    meta = read_pdf_metadata(pdf_file)
    assert meta.title == "The Art of War"
    assert meta.author == "Sun Tzu"
    assert meta.overview == "Strategy"
    assert meta.page_count == 2
    assert meta.cover_data is not None
    assert meta.cover_mime == "image/jpeg"


def test_unified_reader_dispatch(tmp_path: Path) -> None:
    epub = tmp_path / "test.epub"
    _create_minimal_epub(epub)
    cbz = tmp_path / "test.cbz"
    _create_minimal_cbz(cbz)
    pdf = tmp_path / "test.pdf"
    _create_minimal_pdf(pdf)

    assert read_book_metadata(epub).title == "Dune"
    assert read_book_metadata(cbz).series == "Watchmen"
    assert read_book_metadata(pdf).author == "Sun Tzu"

    # Unsupported / fallback
    txt = tmp_path / "notes.txt"
    txt.write_text("hello")
    res = read_book_metadata(txt)
    assert res.title == "notes"
