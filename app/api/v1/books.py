"""Book and comic browsing, search, download, and reading progress endpoints."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi import Path as FastAPIPath
from fastapi.responses import Response
from PIL import Image as PILImage
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.api.v1.items import WatchStateResponse, watch_state_response, watch_states
from app.api.v1.stream import stream_media_file
from app.core.deps import (
    RequireUser,
    SettingsDep,
    ViewerDep,
    restrict_to_accessible_libraries,
    user_can_access_library,
)
from app.core.errors import NotFoundError, ValidationError
from app.db.base import utcnow
from app.db.models import (
    Author,
    Book,
    BookProgress,
    BookSeries,
    Library,
    LibraryPath,
    MediaFile,
    MediaItem,
    UserItemState,
)
from app.db.session import SessionDep
from app.services.libraries import path_is_within_roots
from app.services.media.availability import is_visible
from app.services.media.books import (
    deleted_page_indices,
    extract_comic_page,
    resolve_comic_page_annotations,
)
from app.services.ratings import is_rating_permitted

logger = logging.getLogger(__name__)
router = APIRouter(tags=["books"])

DEFAULT_LIMIT = 50
MAX_LIMIT = 100


def _resize_image_page(raw: bytes, max_width: int) -> tuple[bytes, str]:
    with PILImage.open(io.BytesIO(raw)) as img:
        output: PILImage.Image = img
        if img.width > max_width:
            ratio = max_width / img.width
            new_h = max(1, round(img.height * ratio))
            output = img.resize((max_width, new_h), PILImage.Resampling.LANCZOS)
        buf = io.BytesIO()
        output.convert("RGB").save(buf, format="JPEG", quality=85, optimize=True)
        return buf.getvalue(), "image/jpeg"


# ------------------------------------------------------------- helper queries


def _primary_image_id(item: MediaItem) -> str | None:
    for img in item.images:
        if img.kind == "poster" and img.is_primary:
            return img.id
    for img in item.images:
        if img.kind == "poster":
            return img.id
    return item.images[0].id if item.images else None


# ------------------------------------------------------------- response schemas


class AuthorBrief(BaseModel):
    id: str
    name: str


class SeriesBrief(BaseModel):
    id: str
    name: str
    index: float | None = None


class BookProgressResponse(BaseModel):
    book_id: str
    locator: str
    percentage: float
    device_name: str | None = None
    completed: bool
    updated_at: datetime
    # Derived normalized position metadata parsed from ``locator`` so web and
    # mobile clients can resume without understanding each other's formats.
    locator_type: str | None = None
    page: int | None = None
    total_pages: int | None = None


_PAGE_LOCATOR_RE = re.compile(r"^page:(\d+)$")


def _book_progress_response(prog: BookProgress) -> BookProgressResponse:
    locator = prog.locator or ""
    locator_type: str | None = None
    page: int | None = None
    total_pages: int | None = None

    match = _PAGE_LOCATOR_RE.match(locator.strip())
    if match:
        locator_type = "page"
        page = int(match.group(1))
    elif locator.startswith("epubcfi("):
        locator_type = "epubcfi"
    elif locator.startswith("{"):
        try:
            parsed = json.loads(locator)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict):
            if "locations" in parsed and isinstance(parsed["locations"], dict):
                locator_type = "readium"
                pos = parsed["locations"].get("position")
                if isinstance(pos, int) and pos > 0:
                    page = pos
                total_pos = parsed["locations"].get("totalPositions")
                if isinstance(total_pos, int) and total_pos > 0:
                    total_pages = total_pos
            else:
                locator_type = "json"
                raw_page = parsed.get("page")
                if isinstance(raw_page, int) and raw_page > 0:
                    page = raw_page
                raw_total = parsed.get("total_pages") or parsed.get("totalPages")
                if isinstance(raw_total, int) and raw_total > 0:
                    total_pages = raw_total

    return BookProgressResponse(
        book_id=prog.book_id,
        locator=prog.locator,
        percentage=prog.percentage,
        device_name=prog.device_name,
        completed=prog.completed,
        updated_at=prog.updated_at,
        locator_type=locator_type,
        page=page,
        total_pages=total_pages,
    )


class BookProgressRequest(BaseModel):
    locator: str = Field(..., max_length=1000)
    percentage: float = Field(..., ge=0.0, le=100.0)
    device_name: str | None = Field(default=None, max_length=100)
    completed: bool | None = None


class BookFileResponse(BaseModel):
    id: str
    container: str
    size_bytes: int | None = None
    mtime: float | None = None


class BookListItem(BaseModel):
    id: str
    library_id: str
    title: str
    sort_title: str | None = None
    year: int | None = None
    overview: str | None = None
    isbn: str | None = None
    publisher: str | None = None
    published_date: str | None = None
    page_count: int | None = None
    language: str | None = None
    author: AuthorBrief | None = None
    series: SeriesBrief | None = None
    formats: list[str] = []
    cover_image_id: str | None = None
    progress: BookProgressResponse | None = None
    watch_state: WatchStateResponse | None = None


class BookListResponse(BaseModel):
    items: list[BookListItem]
    total: int
    limit: int
    offset: int


class ComicBookmarkResponse(BaseModel):
    page: int
    label: str


class BookDetail(BaseModel):
    id: str
    library_id: str
    title: str
    sort_title: str | None = None
    year: int | None = None
    overview: str | None = None
    rating: float | None = None
    content_rating: str | None = None
    genres: list[str] = []
    isbn: str | None = None
    publisher: str | None = None
    published_date: str | None = None
    page_count: int | None = None
    language: str | None = None
    reading_direction: str | None = None
    volume: int | None = None
    issue_count: int | None = None
    double_pages: list[int] = []
    comic_bookmarks: list[ComicBookmarkResponse] = []
    author: AuthorBrief | None = None
    series: SeriesBrief | None = None
    formats: list[str] = []
    files: list[BookFileResponse] = []
    cover_image_id: str | None = None
    progress: BookProgressResponse | None = None
    created_at: datetime


class AuthorListItem(BaseModel):
    id: str
    name: str
    sort_name: str | None = None
    book_count: int = 0


class AuthorListResponse(BaseModel):
    items: list[AuthorListItem]
    total: int
    limit: int
    offset: int


class AuthorDetail(BaseModel):
    id: str
    name: str
    sort_name: str | None = None
    books: list[BookListItem] = []


class BookSeriesListItem(BaseModel):
    id: str
    name: str
    book_count: int = 0


class BookSeriesListResponse(BaseModel):
    items: list[BookSeriesListItem]
    total: int
    limit: int
    offset: int


class BookSeriesDetail(BaseModel):
    id: str
    name: str
    books: list[BookListItem] = []


class BookSearchResponse(BaseModel):
    items: list[BookListItem]
    total: int


# ------------------------------------------------------------- conversion helpers


def _to_book_list_item(
    item: MediaItem,
    progress: BookProgress | None = None,
    state: UserItemState | None = None,
) -> BookListItem:
    book = item.book
    author_brief = (
        AuthorBrief(id=book.author.id, name=book.author.name) if book and book.author else None
    )
    series_brief = (
        SeriesBrief(
            id=book.series.id,
            name=book.series.name,
            index=book.series_index,
        )
        if book and book.series
        else None
    )
    formats = sorted({f.container for f in item.files if f.container and f.missing_since is None})
    prog_resp = _book_progress_response(progress) if progress else None
    watch_state = watch_state_response(state)
    # Reading progress is the source of truth for a book's completed flag; keep
    # the generic watch state aligned for books that have no UserItemState row.
    if progress and progress.completed:
        watch_state.watched = True
    return BookListItem(
        id=item.id,
        library_id=item.library_id,
        title=item.title,
        sort_title=item.sort_title,
        year=item.year,
        overview=item.overview,
        isbn=book.isbn if book else None,
        publisher=book.publisher if book else None,
        published_date=book.published_date if book else None,
        page_count=book.page_count if book else None,
        language=book.language if book else None,
        author=author_brief,
        series=series_brief,
        formats=formats,
        cover_image_id=_primary_image_id(item),
        progress=prog_resp,
        watch_state=watch_state,
    )


# ------------------------------------------------------------- endpoints


@router.get("/books", response_model=BookListResponse)
async def list_books(
    user: RequireUser,
    session: SessionDep,
    library_id: Annotated[str | None, Query()] = None,
    author_id: Annotated[str | None, Query()] = None,
    series_id: Annotated[str | None, Query()] = None,
    sort: Annotated[
        str,
        Query(description="Sort field: title, -title, author, -author, date, -date, added, -added"),
    ] = "title",
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> BookListResponse:
    """List catalogued books with optional filtering, sorting, and pagination."""
    if library_id:
        lib = await session.get(Library, library_id)
        if lib is None or not await user_can_access_library(session, user, library_id):
            raise NotFoundError("Library not found", code="library_not_found")

    q = (
        select(MediaItem)
        .where(is_visible())
        .join(Book, Book.item_id == MediaItem.id)
        .options(
            selectinload(MediaItem.book).selectinload(Book.author),
            selectinload(MediaItem.book).selectinload(Book.series),
            selectinload(MediaItem.files),
            selectinload(MediaItem.images),
        )
        .where(MediaItem.type == "book")
    )
    q = restrict_to_accessible_libraries(q, user)

    if library_id:
        q = q.where(MediaItem.library_id == library_id)
    if author_id:
        q = q.where(Book.author_id == author_id)
    if series_id:
        q = q.where(Book.series_id == series_id)

    # Count total
    count_q = (
        select(func.count(MediaItem.id))
        .join(Book, Book.item_id == MediaItem.id)
        .where(MediaItem.type == "book")
    )
    count_q = restrict_to_accessible_libraries(count_q, user)
    if library_id:
        count_q = count_q.where(MediaItem.library_id == library_id)
    if author_id:
        count_q = count_q.where(Book.author_id == author_id)
    if series_id:
        count_q = count_q.where(Book.series_id == series_id)
    total = (await session.scalar(count_q)) or 0

    # Sorting
    if sort == "-title":
        q = q.order_by(MediaItem.sort_title.desc().nullslast())
    elif sort == "author":
        q = q.outerjoin(Author, Book.author_id == Author.id).order_by(
            Author.sort_name.asc().nullslast(), MediaItem.sort_title.asc()
        )
    elif sort == "-author":
        q = q.outerjoin(Author, Book.author_id == Author.id).order_by(
            Author.sort_name.desc().nullslast(), MediaItem.sort_title.asc()
        )
    elif sort == "date":
        q = q.order_by(Book.published_date.asc().nullslast(), MediaItem.sort_title.asc())
    elif sort == "-date":
        q = q.order_by(Book.published_date.desc().nullslast(), MediaItem.sort_title.asc())
    elif sort == "added":
        q = q.order_by(MediaItem.added_at.asc())
    elif sort == "-added":
        q = q.order_by(MediaItem.added_at.desc())
    else:
        q = q.order_by(MediaItem.sort_title.asc())

    q = q.offset(offset).limit(limit)
    items = list(await session.scalars(q))

    # Fetch progress for these books
    item_ids = [it.id for it in items]
    prog_map: dict[str, BookProgress] = {}
    if item_ids:
        progs = await session.scalars(
            select(BookProgress).where(
                BookProgress.user_id == user.id,
                BookProgress.book_id.in_(item_ids),
            )
        )
        prog_map = {p.book_id: p for p in progs}
    state_map = await watch_states(session, user.id, item_ids)

    return BookListResponse(
        items=[_to_book_list_item(it, prog_map.get(it.id), state_map.get(it.id)) for it in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/books/search", response_model=BookSearchResponse)
async def search_books(
    user: RequireUser,
    session: SessionDep,
    q: Annotated[str | None, Query(max_length=255)] = None,
    query: Annotated[str | None, Query(max_length=255)] = None,
    library_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> BookSearchResponse:
    """Search books by title, author name, ISBN, or series name."""
    term = (q or query or "").strip()
    if not term:
        raise ValidationError("Search query cannot be empty", code="query_required")
    pattern = f"%{term}%"

    if library_id:
        lib = await session.get(Library, library_id)
        if lib is None or not await user_can_access_library(session, user, library_id):
            raise NotFoundError("Library not found", code="library_not_found")

    search_q = (
        select(MediaItem)
        .where(is_visible())
        .join(Book, Book.item_id == MediaItem.id)
        .outerjoin(Author, Book.author_id == Author.id)
        .outerjoin(BookSeries, Book.series_id == BookSeries.id)
        .options(
            selectinload(MediaItem.book).selectinload(Book.author),
            selectinload(MediaItem.book).selectinload(Book.series),
            selectinload(MediaItem.files),
            selectinload(MediaItem.images),
        )
        .where(
            MediaItem.type == "book",
            or_(
                MediaItem.title.ilike(pattern),
                Author.name.ilike(pattern),
                Book.isbn.ilike(pattern),
                BookSeries.name.ilike(pattern),
            ),
        )
    )
    search_q = restrict_to_accessible_libraries(search_q, user)
    if library_id:
        search_q = search_q.where(MediaItem.library_id == library_id)

    search_q = search_q.order_by(MediaItem.sort_title.asc()).limit(limit)
    items = list(await session.scalars(search_q))

    item_ids = [it.id for it in items]
    prog_map: dict[str, BookProgress] = {}
    if item_ids:
        progs = await session.scalars(
            select(BookProgress).where(
                BookProgress.user_id == user.id,
                BookProgress.book_id.in_(item_ids),
            )
        )
        prog_map = {p.book_id: p for p in progs}
    state_map = await watch_states(session, user.id, item_ids)

    return BookSearchResponse(
        items=[_to_book_list_item(it, prog_map.get(it.id), state_map.get(it.id)) for it in items],
        total=len(items),
    )


@router.get("/books/{book_id}", response_model=BookDetail)
async def get_book_detail(
    book_id: str,
    user: RequireUser,
    session: SessionDep,
) -> BookDetail:
    """Get full details of a single book including files and reading progress."""
    q = (
        select(MediaItem)
        .where(is_visible())
        .options(
            selectinload(MediaItem.book).selectinload(Book.author),
            selectinload(MediaItem.book).selectinload(Book.series),
            selectinload(MediaItem.files),
            selectinload(MediaItem.images),
        )
        .where(MediaItem.id == book_id, MediaItem.type == "book")
    )
    q = restrict_to_accessible_libraries(q, user)
    item = await session.scalar(q)
    if item is None:
        raise NotFoundError("Book not found", code="book_not_found")

    book = item.book
    author_brief = (
        AuthorBrief(id=book.author.id, name=book.author.name) if book and book.author else None
    )
    series_brief = (
        SeriesBrief(
            id=book.series.id,
            name=book.series.name,
            index=book.series_index,
        )
        if book and book.series
        else None
    )
    active_files = [f for f in item.files if f.missing_since is None]
    formats = sorted({f.container for f in active_files if f.container})
    files_resp = [
        BookFileResponse(
            id=f.id,
            container=f.container or "unknown",
            size_bytes=f.size_bytes,
            mtime=f.mtime,
        )
        for f in active_files
    ]

    progress = await session.get(BookProgress, (user.id, item.id))
    prog_resp = _book_progress_response(progress) if progress else None

    double_pages, raw_bookmarks = resolve_comic_page_annotations(book.comic_pages if book else None)
    comic_bookmarks = [
        ComicBookmarkResponse(page=page_num, label=label) for page_num, label in raw_bookmarks
    ]

    return BookDetail(
        id=item.id,
        library_id=item.library_id,
        title=item.title,
        sort_title=item.sort_title,
        year=item.year,
        overview=item.overview,
        rating=item.rating,
        content_rating=item.content_rating,
        genres=[g.name for g in item.genres],
        isbn=book.isbn if book else None,
        publisher=book.publisher if book else None,
        published_date=book.published_date if book else None,
        page_count=book.page_count if book else None,
        language=book.language if book else None,
        reading_direction=book.reading_direction if book else None,
        volume=book.volume if book else None,
        issue_count=book.issue_count if book else None,
        double_pages=double_pages,
        comic_bookmarks=comic_bookmarks,
        author=author_brief,
        series=series_brief,
        formats=formats,
        files=files_resp,
        cover_image_id=_primary_image_id(item),
        progress=prog_resp,
        created_at=item.created_at,
    )


@router.get(
    "/books/{book_id}/file/{format}",
    response_class=Response,
    responses={
        200: {
            "description": "Full book file",
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}},
            },
        },
        206: {
            "description": "Partial book file (range request)",
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}},
            },
        },
    },
)
async def download_book_file(
    book_id: str,
    format: str,
    request: Request,
    viewer: ViewerDep,
    settings: SettingsDep,
    session: SessionDep,
) -> Response:
    """Download or stream a book format with HTTP Range and Content-Disposition."""
    q = (
        select(MediaItem)
        .where(is_visible())
        .where(MediaItem.id == book_id, MediaItem.type == "book")
    )
    q = restrict_to_accessible_libraries(q, viewer.user)
    item = await session.scalar(q)
    if item is None:
        raise NotFoundError("Book not found", code="book_not_found")

    # Find the matching format file
    fmt = format.lower().lstrip(".")
    files = list(
        await session.scalars(
            select(MediaFile).where(
                MediaFile.item_id == book_id,
                MediaFile.container == fmt,
                MediaFile.missing_since.is_(None),
            )
        )
    )
    if not files:
        raise NotFoundError(f"Format {fmt} not available for book", code="format_not_found")

    media_file = files[0]
    filename = f"{item.title}.{fmt}"
    return await stream_media_file(
        media_file.id,
        request.method,
        request.headers,
        viewer,
        settings.stream_chunk_bytes,
        session,
        download_filename=filename,
    )


@router.get(
    "/books/{book_id}/pages/{page_number}",
    response_class=Response,
    responses={
        200: {
            "description": "Extracted comic page image",
            "content": {
                "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
                "image/webp": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
async def get_comic_page(
    book_id: str,
    page_number: Annotated[int, FastAPIPath(ge=1)],
    viewer: ViewerDep,
    settings: SettingsDep,
    session: SessionDep,
    width: Annotated[int | None, Query(ge=50, le=4000)] = None,
) -> Response:
    """Extract and serve the nth (1-indexed) page from a comic with caching and resizing."""
    if viewer.item_id is not None and viewer.item_id != book_id:
        raise NotFoundError("Book not found", code="book_not_found")

    q = (
        select(MediaItem)
        .where(is_visible())
        .options(selectinload(MediaItem.files), selectinload(MediaItem.book))
        .where(MediaItem.id == book_id, MediaItem.type == "book")
    )
    q = restrict_to_accessible_libraries(q, viewer.user)
    item = await session.scalar(q)
    if item is None or not is_rating_permitted(item.content_rating, viewer.user.max_rating):
        raise NotFoundError("Book not found", code="book_not_found")

    candidate_files = [
        f for f in item.files if f.container in ("cbz", "cbr", "pdf") and f.missing_since is None
    ]
    if not candidate_files:
        raise NotFoundError("No comic file found for book", code="comic_not_found")

    media_file = candidate_files[0]
    file_path = Path(media_file.path)
    roots = list(
        await session.scalars(
            select(LibraryPath.path).where(LibraryPath.library_id == item.library_id)
        )
    )
    if not await asyncio.to_thread(
        path_is_within_roots, file_path, roots
    ) or not await asyncio.to_thread(file_path.is_file):
        raise NotFoundError("Comic file missing on disk", code="file_not_found")

    # Cache file path; snap resized widths to 64px buckets to limit cache growth.
    cache_dir = settings.comics_dir / book_id
    await asyncio.to_thread(cache_dir.mkdir, parents=True, exist_ok=True)
    snapped_width = max(64, min(4000, round(width / 64) * 64)) if width is not None else None
    cache_file = (
        cache_dir / f"p{page_number}_w{snapped_width}.jpg"
        if snapped_width is not None
        else cache_dir / f"p{page_number}.bin"
    )
    mime_sidecar = cache_file.with_suffix(".mime") if snapped_width is None else None

    if await asyncio.to_thread(cache_file.is_file):
        cached_data = await asyncio.to_thread(cache_file.read_bytes)
        if snapped_width is not None:
            cached_mime = "image/jpeg"
        elif mime_sidecar is not None and await asyncio.to_thread(mime_sidecar.is_file):
            cached_mime = (
                await asyncio.to_thread(mime_sidecar.read_text, "utf-8")
            ).strip() or "image/jpeg"
        else:
            cached_mime = "image/jpeg"
        return Response(
            content=cached_data,
            media_type=cached_mime,
            headers={"Cache-Control": "private, max-age=86400", "X-Cache": "HIT"},
        )

    deleted_indices = deleted_page_indices(item.book.comic_pages if item.book else None)
    try:
        data, mime = await asyncio.to_thread(
            extract_comic_page,
            file_path,
            page_number,
            deleted_indices=deleted_indices or None,
        )
    except IndexError:
        raise NotFoundError(f"Page {page_number} not found", code="page_not_found") from None
    except Exception as exc:  # noqa: BLE001 - extraction failure is logged, then reported as page_extraction_error
        logger.warning(
            "Failed to extract comic page",
            extra={"book_id": book_id, "page_number": page_number, "error": str(exc)},
        )
        raise NotFoundError("Failed to extract page", code="page_extraction_error") from None

    if snapped_width is not None:
        data, mime = await asyncio.to_thread(_resize_image_page, data, snapped_width)

    await asyncio.to_thread(cache_file.write_bytes, data)
    if mime_sidecar is not None:
        await asyncio.to_thread(mime_sidecar.write_text, mime, "utf-8")
    return Response(
        content=data,
        media_type=mime,
        headers={"Cache-Control": "private, max-age=86400", "X-Cache": "MISS"},
    )


@router.get("/books/{book_id}/progress", response_model=BookProgressResponse)
async def get_reading_progress(
    book_id: str,
    user: RequireUser,
    session: SessionDep,
) -> BookProgressResponse:
    """Get the current user's reading progress for a book."""
    q = (
        select(MediaItem)
        .where(is_visible())
        .where(MediaItem.id == book_id, MediaItem.type == "book")
    )
    q = restrict_to_accessible_libraries(q, user)
    item = await session.scalar(q)
    if item is None:
        raise NotFoundError("Book not found", code="book_not_found")

    prog = await session.get(BookProgress, (user.id, book_id))
    if prog is None:
        raise NotFoundError("Reading progress not found", code="progress_not_found")

    return _book_progress_response(prog)


@router.put("/books/{book_id}/progress", response_model=BookProgressResponse)
async def record_reading_progress(
    book_id: str,
    body: BookProgressRequest,
    user: RequireUser,
    session: SessionDep,
) -> BookProgressResponse:
    """Record reading progress (last-write-wins) for a book."""
    q = (
        select(MediaItem)
        .where(is_visible())
        .where(MediaItem.id == book_id, MediaItem.type == "book")
    )
    q = restrict_to_accessible_libraries(q, user)
    item = await session.scalar(q)
    if item is None:
        raise NotFoundError("Book not found", code="book_not_found")

    prog = await session.get(BookProgress, (user.id, book_id))
    is_completed = body.completed if body.completed is not None else (body.percentage >= 99.0)
    now = utcnow()

    if prog is None:
        prog = BookProgress(
            user_id=user.id,
            book_id=book_id,
            locator=body.locator,
            percentage=body.percentage,
            device_name=body.device_name,
            completed=is_completed,
            updated_at=now,
        )
        session.add(prog)
    else:
        prog.locator = body.locator
        prog.percentage = body.percentage
        prog.device_name = body.device_name
        prog.completed = is_completed
        prog.updated_at = now

    user_state = await session.get(UserItemState, (user.id, book_id))
    if user_state is None:
        user_state = UserItemState(
            user_id=user.id,
            item_id=book_id,
            played=is_completed,
            last_played_at=now,
        )
        session.add(user_state)
    else:
        user_state.played = is_completed
        user_state.last_played_at = now

    await session.commit()
    return _book_progress_response(prog)


# ------------------------------------------------------------- author endpoints


@router.get("/authors", response_model=AuthorListResponse)
async def list_authors(
    user: RequireUser,
    session: SessionDep,
    library_id: Annotated[str | None, Query()] = None,
    sort: Annotated[str, Query(description="name, -name, count, -count")] = "name",
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AuthorListResponse:
    """List authors who have books in accessible libraries."""
    if library_id:
        lib = await session.get(Library, library_id)
        if lib is None or not await user_can_access_library(session, user, library_id):
            raise NotFoundError("Library not found", code="library_not_found")

    # Author with count of books in accessible libraries
    base_q = (
        select(
            Author.id,
            Author.name,
            Author.sort_name,
            func.count(MediaItem.id).label("book_count"),
        )
        .join(Book, Book.author_id == Author.id)
        .join(MediaItem, MediaItem.id == Book.item_id)
        .where(MediaItem.type == "book")
        .group_by(Author.id, Author.name, Author.sort_name)
    )
    base_q = restrict_to_accessible_libraries(base_q, user)
    if library_id:
        base_q = base_q.where(MediaItem.library_id == library_id)

    # Subquery for total count
    total_q = select(func.count()).select_from(base_q.subquery())
    total = (await session.scalar(total_q)) or 0

    if sort == "-name":
        base_q = base_q.order_by(Author.sort_name.desc().nullslast())
    elif sort == "count":
        base_q = base_q.order_by(func.count(MediaItem.id).asc(), Author.sort_name.asc())
    elif sort == "-count":
        base_q = base_q.order_by(func.count(MediaItem.id).desc(), Author.sort_name.asc())
    else:
        base_q = base_q.order_by(Author.sort_name.asc().nullslast())

    base_q = base_q.offset(offset).limit(limit)
    rows = (await session.execute(base_q)).all()

    items = [
        AuthorListItem(
            id=r.id,
            name=r.name,
            sort_name=r.sort_name,
            book_count=r.book_count,
        )
        for r in rows
    ]
    return AuthorListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/authors/{author_id}", response_model=AuthorDetail)
async def get_author_detail(
    author_id: str,
    user: RequireUser,
    session: SessionDep,
) -> AuthorDetail:
    """Get an author and their books in accessible libraries."""
    author = await session.get(Author, author_id)
    if author is None:
        raise NotFoundError("Author not found", code="author_not_found")

    book_q = (
        select(MediaItem)
        .where(is_visible())
        .join(Book, Book.item_id == MediaItem.id)
        .options(
            selectinload(MediaItem.book).selectinload(Book.author),
            selectinload(MediaItem.book).selectinload(Book.series),
            selectinload(MediaItem.files),
            selectinload(MediaItem.images),
        )
        .where(MediaItem.type == "book", Book.author_id == author_id)
        .order_by(MediaItem.sort_title.asc())
    )
    book_q = restrict_to_accessible_libraries(book_q, user)
    books = list(await session.scalars(book_q))
    if not books and user.role != "admin":
        raise NotFoundError("Author not found", code="author_not_found")

    book_ids = [b.id for b in books]
    prog_map: dict[str, BookProgress] = {}
    if book_ids:
        progs = await session.scalars(
            select(BookProgress).where(
                BookProgress.user_id == user.id,
                BookProgress.book_id.in_(book_ids),
            )
        )
        prog_map = {p.book_id: p for p in progs}
    state_map = await watch_states(session, user.id, book_ids)

    return AuthorDetail(
        id=author.id,
        name=author.name,
        sort_name=author.sort_name,
        books=[_to_book_list_item(b, prog_map.get(b.id), state_map.get(b.id)) for b in books],
    )


# ------------------------------------------------------------- series endpoints


@router.get("/book-series", response_model=BookSeriesListResponse)
@router.get("/series", response_model=BookSeriesListResponse)
async def list_series(
    user: RequireUser,
    session: SessionDep,
    library_id: Annotated[str | None, Query()] = None,
    sort: Annotated[str, Query(description="name, -name, count, -count")] = "name",
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> BookSeriesListResponse:
    """List book series with book counts in accessible libraries."""
    if library_id:
        lib = await session.get(Library, library_id)
        if lib is None or not await user_can_access_library(session, user, library_id):
            raise NotFoundError("Library not found", code="library_not_found")

    base_q = (
        select(
            BookSeries.id,
            BookSeries.name,
            func.count(MediaItem.id).label("book_count"),
        )
        .join(Book, Book.series_id == BookSeries.id)
        .join(MediaItem, MediaItem.id == Book.item_id)
        .where(MediaItem.type == "book")
        .group_by(BookSeries.id, BookSeries.name)
    )
    base_q = restrict_to_accessible_libraries(base_q, user)
    if library_id:
        base_q = base_q.where(MediaItem.library_id == library_id)

    total_q = select(func.count()).select_from(base_q.subquery())
    total = (await session.scalar(total_q)) or 0

    if sort == "-name":
        base_q = base_q.order_by(BookSeries.name.desc())
    elif sort == "count":
        base_q = base_q.order_by(func.count(MediaItem.id).asc(), BookSeries.name.asc())
    elif sort == "-count":
        base_q = base_q.order_by(func.count(MediaItem.id).desc(), BookSeries.name.asc())
    else:
        base_q = base_q.order_by(BookSeries.name.asc())

    base_q = base_q.offset(offset).limit(limit)
    rows = (await session.execute(base_q)).all()

    items = [
        BookSeriesListItem(
            id=r.id,
            name=r.name,
            book_count=r.book_count,
        )
        for r in rows
    ]
    return BookSeriesListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/book-series/{series_id}", response_model=BookSeriesDetail)
@router.get("/series/{series_id}", response_model=BookSeriesDetail, include_in_schema=False)
async def get_series_detail(
    series_id: str,
    user: RequireUser,
    session: SessionDep,
) -> BookSeriesDetail:
    """Get a series with its books ordered by series_index."""
    series = await session.get(BookSeries, series_id)
    if series is None or not await user_can_access_library(session, user, series.library_id):
        raise NotFoundError("Series not found", code="series_not_found")

    book_q = (
        select(MediaItem)
        .where(is_visible())
        .join(Book, Book.item_id == MediaItem.id)
        .options(
            selectinload(MediaItem.book).selectinload(Book.author),
            selectinload(MediaItem.book).selectinload(Book.series),
            selectinload(MediaItem.files),
            selectinload(MediaItem.images),
        )
        .where(MediaItem.type == "book", Book.series_id == series_id)
        .order_by(Book.series_index.asc().nullslast(), MediaItem.sort_title.asc())
    )
    book_q = restrict_to_accessible_libraries(book_q, user)
    books = list(await session.scalars(book_q))
    if not books and user.role != "admin":
        raise NotFoundError("Series not found", code="series_not_found")

    book_ids = [b.id for b in books]
    prog_map: dict[str, BookProgress] = {}
    if book_ids:
        progs = await session.scalars(
            select(BookProgress).where(
                BookProgress.user_id == user.id,
                BookProgress.book_id.in_(book_ids),
            )
        )
        prog_map = {p.book_id: p for p in progs}
    state_map = await watch_states(session, user.id, book_ids)

    return BookSeriesDetail(
        id=series.id,
        name=series.name,
        books=[_to_book_list_item(b, prog_map.get(b.id), state_map.get(b.id)) for b in books],
    )
