"""In-process metadata and cover extractors for EPUB, CBZ, CBR, and PDF books."""

from __future__ import annotations

import contextlib
import io
import logging
import mimetypes
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import pypdf

logger = logging.getLogger("senjya.media.books")

_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


@dataclass
class ComicPageInfo:
    """Page metadata entry from ComicInfo.xml ``<Pages><Page .../></Pages>``."""

    image: int
    page_type: str = "Story"
    double_page: bool = False
    bookmark: str | None = None

    @property
    def is_front_cover(self) -> bool:
        return "frontcover" in self.page_type.lower().split()

    @property
    def is_deleted(self) -> bool:
        return "deleted" in self.page_type.lower().split()

    def to_dict(self) -> dict[str, object]:
        data: dict[str, object] = {"image": self.image}
        if self.page_type and self.page_type != "Story":
            data["type"] = self.page_type
        if self.double_page:
            data["double_page"] = True
        if self.bookmark:
            data["bookmark"] = self.bookmark
        return data


def deleted_page_indices(comic_pages: list[dict[str, object]] | None) -> set[int]:
    """Return 0-indexed archive image indices marked ``Type="Deleted"``."""
    if not comic_pages:
        return set()
    deleted: set[int] = set()
    for entry in comic_pages:
        img = entry.get("image")
        page_type = entry.get("type")
        if (
            isinstance(img, int)
            and img >= 0
            and isinstance(page_type, str)
            and "deleted" in page_type.lower().split()
        ):
            deleted.add(img)
    return deleted


def resolve_comic_page_annotations(
    comic_pages: list[dict[str, object]] | None,
) -> tuple[list[int], list[tuple[int, str]]]:
    """Convert stored 0-indexed ``comic_pages`` into 1-indexed visible reader metadata.

    Returns ``(double_pages, bookmarks)`` where ``double_pages`` are 1-indexed
    visible page numbers and ``bookmarks`` are ``(page_number, label)`` pairs.
    """
    if not comic_pages:
        return [], []
    deleted = deleted_page_indices(comic_pages)
    valid_entries: list[tuple[int, dict[str, object]]] = []
    for entry in comic_pages:
        img = entry.get("image")
        if isinstance(img, int) and img >= 0:
            valid_entries.append((img, entry))
    if not valid_entries:
        return [], []

    max_idx = max(img for img, _ in valid_entries)
    visible_pos: dict[int, int] = {}
    pos = 0
    for idx in range(max_idx + 1):
        if idx in deleted:
            continue
        pos += 1
        visible_pos[idx] = pos

    double_pages: list[int] = []
    bookmarks: list[tuple[int, str]] = []
    for img, entry in sorted(valid_entries, key=lambda pair: pair[0]):
        if img not in visible_pos:
            continue
        page_num = visible_pos[img]
        if entry.get("double_page") is True:
            double_pages.append(page_num)
        bookmark = entry.get("bookmark")
        if isinstance(bookmark, str) and bookmark.strip():
            bookmarks.append((page_num, bookmark.strip()))
    return double_pages, bookmarks


@dataclass
class BookTagData:
    """Metadata extracted from a book file."""

    title: str
    author: str | None = None
    series: str | None = None
    series_index: float | None = None
    isbn: str | None = None
    publisher: str | None = None
    published_date: str | None = None
    language: str | None = None
    overview: str | None = None
    page_count: int | None = None
    reading_direction: str | None = None
    volume: int | None = None
    issue_count: int | None = None
    rating: float | None = None
    content_rating: str | None = None
    genres: tuple[str, ...] = ()
    comic_pages: tuple[ComicPageInfo, ...] = ()
    cover_data: bytes | None = None
    cover_mime: str | None = None


def natural_sort_key(s: str) -> list[int | str]:
    """Sort strings containing numbers in natural human order."""
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r"(\d+)", s)]


def _strip_ns(tag: str) -> str:
    """Strip XML namespace from a tag name."""
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def read_epub_metadata(path: Path) -> BookTagData:
    """Read metadata and cover image from an EPUB file via direct ZIP and XML parsing."""
    try:
        with zipfile.ZipFile(path, "r", metadata_encoding="utf-8") as zf:
            # 1. Locate OPF file from META-INF/container.xml
            try:
                container_data = zf.read("META-INF/container.xml")
                c_root = ET.fromstring(container_data)
                opf_path: str | None = None
                for elem in c_root.iter():
                    if _strip_ns(elem.tag) == "rootfile":
                        media_type = elem.attrib.get("media-type", "")
                        if "oebps-package+xml" in media_type or media_type.endswith("xml"):
                            opf_path = elem.attrib.get("full-path")
                            break
                        if opf_path is None and "full-path" in elem.attrib:
                            opf_path = elem.attrib.get("full-path")
            except Exception as exc:  # noqa: BLE001 - best-effort metadata parse: a corrupt container must not fail the scan
                logger.debug("Failed to read container.xml from %s: %s", path, exc)
                opf_path = None

            if not opf_path:
                # Search for any .opf file in the archive
                opf_candidates = [n for n in zf.namelist() if n.lower().endswith(".opf")]
                if opf_candidates:
                    opf_path = opf_candidates[0]
                else:
                    return BookTagData(title=path.stem)

            opf_dir = PurePosixPath(opf_path).parent.as_posix()
            if opf_dir == ".":
                opf_dir = ""
            opf_data = zf.read(opf_path)
            opf_root = ET.fromstring(opf_data)

            title: str | None = None
            author: str | None = None
            overview: str | None = None
            isbn: str | None = None
            publisher: str | None = None
            published_date: str | None = None
            language: str | None = None
            series: str | None = None
            series_index: float | None = None
            cover_item_id: str | None = None

            # 2. Parse metadata tags
            for elem in opf_root.iter():
                tag = _strip_ns(elem.tag).lower()
                text = (elem.text or "").strip()

                if tag == "title" and not title and text:
                    title = text
                elif tag == "creator" and not author and text:
                    author = text
                elif tag == "description" and not overview and text:
                    overview = text
                elif tag == "publisher" and not publisher and text:
                    publisher = text
                elif tag == "language" and not language and text:
                    language = text
                elif tag == "date" and not published_date and text:
                    published_date = text
                elif tag == "identifier" and text and not isbn:
                    scheme = elem.attrib.get("scheme", "").upper()
                    for k, v in elem.attrib.items():
                        if _strip_ns(k).lower() == "scheme":
                            scheme = v.upper()
                    id_attr = elem.attrib.get("id", "").lower()
                    digits = re.sub(r"[^0-9X]", "", text.upper())
                    if scheme == "ISBN" or "isbn" in id_attr or len(digits) in (10, 13):
                        isbn = text

                elif tag == "meta":
                    name = elem.attrib.get("name", "").lower()
                    prop = elem.attrib.get("property", "").lower()
                    content = elem.attrib.get("content", text).strip()

                    if name == "calibre:series" and content:
                        series = content
                    elif name == "calibre:series_index" and content:
                        with contextlib.suppress(ValueError):
                            series_index = float(content)
                    elif prop == "belongs-to-collection" and text:
                        if not series:
                            series = text
                    elif prop == "group-position" and text and series_index is None:
                        with contextlib.suppress(ValueError):
                            series_index = float(text)
                    elif name == "cover" and content:
                        cover_item_id = content

            # 3. Locate and extract cover image from manifest
            cover_href: str | None = None
            manifest_images: list[tuple[str, str, str]] = []  # (id, href, properties)

            for elem in opf_root.iter():
                if _strip_ns(elem.tag).lower() == "item":
                    i_id = elem.attrib.get("id", "")
                    href = elem.attrib.get("href", "")
                    m_type = elem.attrib.get("media-type", "").lower()
                    props = elem.attrib.get("properties", "").lower()

                    if m_type.startswith("image/"):
                        manifest_images.append((i_id, href, props))
                        is_match = bool(cover_item_id and i_id == cover_item_id)
                        is_hint = not cover_href and (
                            "cover-image" in props or "cover" in i_id.lower()
                        )
                        if is_match or is_hint:
                            cover_href = href

            if not cover_href and manifest_images:
                for _, href, _ in manifest_images:
                    if "cover" in href.lower():
                        cover_href = href
                        break

            cover_data: bytes | None = None
            cover_mime: str | None = None

            if cover_href:
                target_path = (
                    f"{opf_dir}/{cover_href}".lstrip("/") if opf_dir else cover_href.lstrip("/")
                )
                parts = target_path.split("/")
                clean_parts: list[str] = []
                for p in parts:
                    if p == "..":
                        if clean_parts:
                            clean_parts.pop()
                    elif p and p != ".":
                        clean_parts.append(p)
                normalized = "/".join(clean_parts)

                try:
                    cover_data = zf.read(normalized)
                    ext = PurePosixPath(normalized).suffix.lower()
                    cover_mime = mimetypes.types_map.get(ext, "image/jpeg")
                except KeyError:
                    try:
                        cover_data = zf.read(cover_href)
                        ext = PurePosixPath(cover_href).suffix.lower()
                        cover_mime = mimetypes.types_map.get(ext, "image/jpeg")
                    except KeyError:
                        cover_data = None

            return BookTagData(
                title=title or path.stem,
                author=author,
                series=series,
                series_index=series_index,
                isbn=isbn,
                publisher=publisher,
                published_date=published_date,
                language=language,
                overview=overview,
                cover_data=cover_data,
                cover_mime=cover_mime,
            )

    except Exception as exc:  # noqa: BLE001 - best-effort metadata parse: a corrupt container must not fail the scan
        logger.warning("Error reading EPUB metadata from %s: %s", path, exc)
        return BookTagData(title=path.stem)


def parse_comic_info(xml_data: bytes) -> BookTagData:
    """Parse ComicInfo XML fields (used by both embedded and sidecar metadata)."""
    info = BookTagData(title="")
    year: int | None = None
    month: int | None = None
    day: int | None = None
    pages: list[ComicPageInfo] = []
    try:
        root = ET.fromstring(xml_data)
        for elem in root:
            tag = _strip_ns(elem.tag).lower()
            if tag == "pages":
                for page_elem in elem:
                    if _strip_ns(page_elem.tag).lower() != "page":
                        continue
                    image_attr = page_elem.attrib.get("Image")
                    if image_attr is None:
                        continue
                    try:
                        image_idx = int(image_attr)
                    except ValueError:
                        continue
                    if image_idx < 0:
                        continue
                    page_type = (page_elem.attrib.get("Type") or "Story").strip() or "Story"
                    double_page = page_elem.attrib.get("DoublePage", "").strip().lower() in (
                        "true",
                        "1",
                        "yes",
                    )
                    bookmark_raw = (page_elem.attrib.get("Bookmark") or "").strip()
                    pages.append(
                        ComicPageInfo(
                            image=image_idx,
                            page_type=page_type,
                            double_page=double_page,
                            bookmark=bookmark_raw or None,
                        )
                    )
                continue

            text = (elem.text or "").strip()
            if not text:
                continue
            if tag == "title":
                info.title = text
            elif tag == "series":
                info.series = text
            elif tag == "number":
                with contextlib.suppress(ValueError):
                    info.series_index = float(text)
            elif tag == "volume":
                with contextlib.suppress(ValueError):
                    val = int(text)
                    if val >= 0:
                        info.volume = val
            elif tag == "count":
                with contextlib.suppress(ValueError):
                    val = int(text)
                    if val >= 0:
                        info.issue_count = val
            elif tag in ("writer", "author") and not info.author:
                info.author = text
            elif tag in ("summary", "overview") and not info.overview:
                info.overview = text
            elif tag == "publisher" and not info.publisher:
                info.publisher = text
            elif tag == "languageiso" and not info.language:
                info.language = text
            elif tag == "gtin" and not info.isbn:
                info.isbn = text
            elif tag == "genre" and not info.genres:
                parts = [p.strip() for p in text.split(",") if p.strip()]
                if parts:
                    info.genres = tuple(dict.fromkeys(parts))
            elif tag == "communityrating" and info.rating is None:
                with contextlib.suppress(ValueError):
                    val_f = float(text)
                    if 0.0 <= val_f <= 5.0:
                        # Scale ComicInfo 0..5 rating to Senjya's 0..10 scale.
                        info.rating = round(val_f * 2.0, 1)
            elif tag == "agerating" and not info.content_rating:
                if text.lower() != "unknown":
                    info.content_rating = text
            elif tag == "year":
                with contextlib.suppress(ValueError):
                    val = int(text)
                    if val > 0:
                        year = val
            elif tag == "month":
                with contextlib.suppress(ValueError):
                    val = int(text)
                    if 1 <= val <= 12:
                        month = val
            elif tag == "day":
                with contextlib.suppress(ValueError):
                    val = int(text)
                    if 1 <= val <= 31:
                        day = val
            elif tag == "pagecount":
                with contextlib.suppress(ValueError):
                    val = int(text)
                    if val > 0:
                        info.page_count = val
            elif tag == "manga":
                manga = text.lower()
                if manga in ("yes", "yesandrighttoleft"):
                    info.reading_direction = "rtl"
                elif manga == "no":
                    info.reading_direction = "ltr"

        if year is not None and not info.published_date:
            if month is not None and day is not None:
                info.published_date = f"{year:04d}-{month:02d}-{day:02d}"
            elif month is not None:
                info.published_date = f"{year:04d}-{month:02d}"
            else:
                info.published_date = f"{year:04d}"
        if pages:
            pages.sort(key=lambda p: p.image)
            info.comic_pages = tuple(pages)
    except Exception as exc:  # noqa: BLE001 - best-effort metadata parse: a corrupt container must not fail the scan
        logger.debug("Failed parsing ComicInfo.xml: %s", exc)
    return info


def read_cbz_metadata(path: Path) -> BookTagData:
    """Read metadata and cover from a Comic Book Zip (CBZ) archive."""
    try:
        with zipfile.ZipFile(path, "r", metadata_encoding="utf-8") as zf:
            namelist = zf.namelist()
            images = [
                n
                for n in namelist
                if not n.startswith("__MACOSX/")
                and not PurePosixPath(n).name.startswith(".")
                and PurePosixPath(n).suffix.lower() in _IMAGE_EXTENSIONS
            ]
            images.sort(key=natural_sort_key)

            title: str | None = None
            series: str | None = None
            series_index: float | None = None
            author: str | None = None
            isbn: str | None = None
            publisher: str | None = None
            language: str | None = None
            overview: str | None = None
            published_date: str | None = None
            page_count: int | None = len(images) if images else None
            reading_direction: str | None = None
            volume: int | None = None
            issue_count: int | None = None
            rating: float | None = None
            content_rating: str | None = None
            genres: tuple[str, ...] = ()
            comic_pages: tuple[ComicPageInfo, ...] = ()

            comic_info_name = next(
                (n for n in namelist if PurePosixPath(n).name.lower() == "comicinfo.xml"), None
            )
            if comic_info_name:
                try:
                    info = parse_comic_info(zf.read(comic_info_name))
                    title = info.title or title
                    series = info.series or series
                    if info.series_index is not None:
                        series_index = info.series_index
                    author = info.author or author
                    isbn = info.isbn or isbn
                    publisher = info.publisher or publisher
                    language = info.language or language
                    overview = info.overview or overview
                    published_date = info.published_date or published_date
                    if info.page_count is not None:
                        page_count = info.page_count
                    reading_direction = info.reading_direction or reading_direction
                    if info.volume is not None:
                        volume = info.volume
                    if info.issue_count is not None:
                        issue_count = info.issue_count
                    if info.rating is not None:
                        rating = info.rating
                    content_rating = info.content_rating or content_rating
                    genres = info.genres or genres
                    comic_pages = info.comic_pages or comic_pages
                except Exception as exc:  # noqa: BLE001 - best-effort metadata parse: a corrupt container must not fail the scan
                    logger.debug("Failed reading ComicInfo.xml in %s: %s", path, exc)

            deleted_indices = {p.image for p in comic_pages if p.is_deleted}
            visible_images = (
                [img for idx, img in enumerate(images) if idx not in deleted_indices]
                if deleted_indices
                else images
            )
            if deleted_indices:
                page_count = len(visible_images) if visible_images else 0

            cover_data: bytes | None = None
            cover_mime: str | None = None
            if images:
                cover_entry: str | None = None
                front_cover = next(
                    (
                        p
                        for p in comic_pages
                        if p.is_front_cover and not p.is_deleted and 0 <= p.image < len(images)
                    ),
                    None,
                )
                if front_cover is not None:
                    cover_entry = images[front_cover.image]
                elif visible_images:
                    cover_entry = visible_images[0]
                if cover_entry is not None:
                    cover_data = zf.read(cover_entry)
                    ext = PurePosixPath(cover_entry).suffix.lower()
                    cover_mime = mimetypes.types_map.get(ext, "image/jpeg")

            fallback_title = (
                f"{series} #{series_index}" if series and series_index is not None else path.stem
            )
            return BookTagData(
                title=title or fallback_title,
                author=author,
                series=series,
                series_index=series_index,
                isbn=isbn,
                publisher=publisher,
                published_date=published_date,
                language=language,
                overview=overview,
                page_count=page_count,
                reading_direction=reading_direction,
                volume=volume,
                issue_count=issue_count,
                rating=rating,
                content_rating=content_rating,
                genres=genres,
                comic_pages=comic_pages,
                cover_data=cover_data,
                cover_mime=cover_mime,
            )
    except Exception as exc:  # noqa: BLE001 - best-effort metadata parse: a corrupt container must not fail the scan
        logger.warning("Error reading CBZ metadata from %s: %s", path, exc)
        return BookTagData(title=path.stem)


def extract_comic_page(
    path: Path,
    page_number: int,
    *,
    deleted_indices: set[int] | None = None,
) -> tuple[bytes, str]:
    """Extract the nth (1-indexed) visible image page from a CBZ, CBR, or PDF archive."""
    if page_number < 1:
        raise IndexError(f"Page number must be >= 1, got {page_number}")

    suffix = path.suffix.lower()
    if suffix == ".cbz" or zipfile.is_zipfile(path):
        with zipfile.ZipFile(path, "r", metadata_encoding="utf-8") as zf:
            images = [
                n
                for n in zf.namelist()
                if not n.startswith("__MACOSX/")
                and not PurePosixPath(n).name.startswith(".")
                and PurePosixPath(n).suffix.lower() in _IMAGE_EXTENSIONS
            ]
            images.sort(key=natural_sort_key)
            if deleted_indices:
                images = [img for idx, img in enumerate(images) if idx not in deleted_indices]
            if page_number > len(images):
                raise IndexError(f"Page {page_number} out of bounds (1-{len(images)})")
            target = images[page_number - 1]
            data = zf.read(target)
            ext = PurePosixPath(target).suffix.lower()
            mime = mimetypes.types_map.get(ext, "image/jpeg")
            return data, mime

    elif suffix == ".cbr":
        try:
            import rarfile

            with rarfile.RarFile(path, "r") as rf:
                images = [
                    n
                    for n in rf.namelist()
                    if not PurePosixPath(n).name.startswith(".")
                    and PurePosixPath(n).suffix.lower() in _IMAGE_EXTENSIONS
                ]
                images.sort(key=natural_sort_key)
                if page_number > len(images):
                    raise IndexError(f"Page {page_number} out of bounds (1-{len(images)})")
                target = images[page_number - 1]
                data = rf.read(target)
                ext = PurePosixPath(target).suffix.lower()
                mime = mimetypes.types_map.get(ext, "image/jpeg")
                return data, mime
        except Exception as exc:
            raise RuntimeError(f"Failed to read CBR archive {path}: {exc}") from exc

    elif suffix == ".pdf":
        try:
            import pypdfium2 as pdfium

            pdf = pdfium.PdfDocument(str(path))
            if page_number > len(pdf):
                raise IndexError(f"Page {page_number} out of bounds (1-{len(pdf)})")
            page = pdf.get_page(page_number - 1)
            pil_image = page.render(scale=2.0).to_pil()
            buf = io.BytesIO()
            pil_image.save(buf, format="JPEG")
            return buf.getvalue(), "image/jpeg"
        except IndexError:
            raise
        except Exception as exc:
            raise RuntimeError(
                f"Failed to render PDF page {page_number} from {path}: {exc}"
            ) from exc

    raise ValueError(f"Unsupported comic container: {suffix}")


def read_pdf_metadata(path: Path) -> BookTagData:
    """Read metadata and render page 0 cover from a PDF file."""
    try:
        reader = pypdf.PdfReader(str(path))
        page_count = len(reader.pages)
        info = reader.metadata

        title: str | None = None
        author: str | None = None
        overview: str | None = None
        published_date: str | None = None

        if info:
            title = info.title
            author = info.author
            overview = info.subject
            if info.creation_date:
                with contextlib.suppress(Exception):
                    published_date = str(info.creation_date.year)

        cover_data: bytes | None = None
        cover_mime: str | None = None

        try:
            import pypdfium2 as pdfium

            pdf = pdfium.PdfDocument(str(path))
            if len(pdf) > 0:
                page = pdf[0]
                pil_img = page.render(scale=2.0).to_pil()
                buf = io.BytesIO()
                pil_img.save(buf, format="JPEG", quality=85)
                cover_data = buf.getvalue()
                cover_mime = "image/jpeg"
        except Exception as exc:  # noqa: BLE001 - best-effort metadata parse: a corrupt container must not fail the scan
            logger.debug("pypdfium2 failed to render cover for %s: %s", path, exc)

        return BookTagData(
            title=title or path.stem,
            author=author,
            overview=overview,
            published_date=published_date,
            page_count=page_count,
            cover_data=cover_data,
            cover_mime=cover_mime,
        )
    except Exception as exc:  # noqa: BLE001 - best-effort metadata parse: a corrupt container must not fail the scan
        logger.warning("Error reading PDF metadata from %s: %s", path, exc)
        return BookTagData(title=path.stem)


def read_cbr_metadata(path: Path) -> BookTagData:
    """Read metadata and cover from a Comic Book RAR (CBR) archive."""
    try:
        import rarfile

        if rarfile.is_rarfile(str(path)):
            with rarfile.RarFile(str(path), "r") as rf:
                namelist = rf.namelist()
                images = [
                    n
                    for n in namelist
                    if not PurePosixPath(n).name.startswith(".")
                    and PurePosixPath(n).suffix.lower() in _IMAGE_EXTENSIONS
                ]
                images.sort(key=natural_sort_key)
                page_count = len(images) if images else None
                cover_data: bytes | None = None
                cover_mime: str | None = None
                if images:
                    cover_entry = images[0]
                    cover_data = rf.read(cover_entry)
                    ext = PurePosixPath(cover_entry).suffix.lower()
                    cover_mime = mimetypes.types_map.get(ext, "image/jpeg")

                return BookTagData(
                    title=path.stem,
                    page_count=page_count,
                    cover_data=cover_data,
                    cover_mime=cover_mime,
                )
    except Exception as exc:  # noqa: BLE001 - best-effort metadata parse: a corrupt container must not fail the scan
        logger.debug("Failed to read CBR metadata from %s: %s", path, exc)

    return BookTagData(title=path.stem)


def detect_book_format(path: Path) -> str:
    """Detect a book's container format from magic bytes, falling back to extension.

    Inspects PDF (``%PDF``), RAR (``Rar!``), and ZIP signatures (distinguishing
    EPUB via ``META-INF/container.xml`` from CBZ via image entries or
    ``ComicInfo.xml``). Returns a lowercase extension string without a dot.
    """
    fallback = path.suffix.lstrip(".").lower()
    try:
        with path.open("rb") as fh:
            header = fh.read(8)
    except OSError:
        return fallback

    if header.startswith(b"%PDF"):
        return "pdf"
    if header.startswith(b"Rar!\x1a\x07"):
        return "cbr"
    if header.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        try:
            with zipfile.ZipFile(path, "r") as zf:
                names = zf.namelist()
                lower_names = {n.lower() for n in names}
                if "meta-inf/container.xml" in lower_names:
                    return "epub"
                if "comicinfo.xml" in lower_names or any(
                    PurePosixPath(n).suffix.lower() in _IMAGE_EXTENSIONS
                    for n in names
                    if not PurePosixPath(n).name.startswith(".")
                ):
                    return "cbz"
        except (zipfile.BadZipFile, OSError):
            return fallback

    return fallback


def read_book_metadata(path: Path) -> BookTagData:
    """Dispatch book metadata reading based on magic-byte format detection."""
    fmt = detect_book_format(path)
    if fmt == "epub":
        return read_epub_metadata(path)
    if fmt == "cbz":
        return read_cbz_metadata(path)
    if fmt == "cbr":
        return read_cbr_metadata(path)
    if fmt == "pdf":
        return read_pdf_metadata(path)
    # MOBI, AZW3 or other download-only formats
    return BookTagData(title=path.stem)
