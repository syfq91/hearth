# Hearth Architecture

Hearth is a single-node, self-hosted media server for movies, TV, music,
books, and comics. The backend is API-first; the SvelteKit SPA in `web/` is one
client of that API, served by FastAPI as a static build.

## Runtime topology

```text
                       reverse proxy / LAN
                              │
                     ┌────────▼────────┐
                     │  hearth api     │  FastAPI + uvicorn
                     │  (UID 1000)     │
                     └───┬────────┬────┘
        read/write       │        │        read-only
       /config (SQLite)  │        │        /media
                         │        │
                     ┌───▼────┐   │   ┌────▼──────────┐
                     │ SQLite │   │   │ media library │
                     │  WAL   │   │   └───────────────┘
                     └────────┘   │
                                  │  /transcode (tmpfs)
                     ┌────────────▼────────────┐
                     │ ffmpeg (VAAPI or x264)  │
                     └─────────────────────────┘

                     ┌─────────────────────────┐
                     │ hearth worker           │  same image, asyncio
                     │ jobs + plugin manager   │  polls SQLite
                     └─────────────────────────┘
```

The API and worker run from the same image with different commands
(`hearth api`, `hearth worker`). Each process loads its own `PluginManager` at
startup and passes it to job handlers, so scans and manual matches resolve
metadata providers from plugin configuration. A single node with a handful of
concurrent streams is the design target; there is no horizontal scaling or Redis.

## Module layout

```text
app/
  main.py              FastAPI app factory, exception handlers, lifespan
  cli.py               Typer: api, worker, migrate, create-admin, backup, restore
  core/
    config.py          pydantic-settings, HEARTH_* environment
    logging.py         JSON logs, request-ID ContextVar
    middleware.py      request ID + access log
    errors.py          AppError hierarchy and unified handlers
    deps.py            auth, roles, library access, settings/session dependencies
    passwords.py       Argon2id hashing and credential policy
    secrets.py         persistent secret and purpose-derived keys
    tokens.py          access JWT, media HMAC token, refresh helpers
    ratelimit.py       login sliding-window limiter
    ids.py             UUIDv7 generator
    system.py          ffmpeg/VAAPI/database health probes
    locks.py           process-local async locks
    metrics.py         Prometheus text exposition counters
    spa.py             static SPA file serving helpers
    plugins/           plugin manager, manifest parser, capability contracts, storage
  api/
    v1/                admin, attachments, auth, books, collections, events, hls,
                       home, images, items, jobs, libraries, metadata, music,
                       playback, playlists, plugins, search, shows, stream,
                       subtitles, system, trickplay, users
  db/
    base.py            declarative base, UTC datetime type, naming conventions
    models.py          users, tokens, libraries, catalog (items/files/people),
                       music, books, playlists, collections, jobs, audit, settings
    session.py         async engine, SQLite pragmas, request sessions
    migrate.py         locked Alembic upgrade runner
    migrations/        Alembic environment and revisions
  services/
    audit.py           append-only admin audit entries
    backup.py          online SQLite backup/restore archives
    events.py          SSE event construction over the jobs table
    libraries.py       media-root path validation
    playback_state.py  progress/watch-state writes and locks
    playback_sessions.py active playback session tracking
    ratings.py         item ratings
    runtime_settings.py DB-persisted runtime settings overlay
    shows.py           series/season/episode read helpers
    streaming.py       direct-stream helpers
    subtitles.py       subtitle extraction and delivery helpers
    scanner/           walker, watcher, hashing, filename/tag parsing, scheduler
    metadata/          registry, local provider, matching, provider cache, URL parsing
                       (online providers are plugins)
    media/             ffprobe wrapper, tags/titles/genres, attachments, segments,
                       availability, book helpers
    transcode/         capabilities, codecs, profile/targets, decision engine,
                       builder, sessions
    images/            fetch, resize, cache, BlurHash pipeline
    jobs/              handler registry, job types, durable worker
    notifications/     server-event fan-out to notification plugins
    scrobbling/        ListenBrainz submission and scrobbler-plugin dispatch
    trickplay/         hover-preview sprite generation jobs and access checks
  workers/             placeholder package; the worker lives in services/jobs/worker.py
plugins/               built-in standalone plugins (TMDB, MusicBrainz, Open Library,
                       Google Books)
tests/
  unit/ integration/ security/ e2e/ fixtures/
docker/                Dockerfile, compose.yaml, examples/ (Caddy, Traefik)
docs/                  guides/, development/, reference/, decisions/, design/,
                       archive/, assets/, attribution.md, openapi.json
scripts/               OpenAPI/client/endpoint-index export, verify.sh, e2e.sh,
                       generate_e2e_fixtures.sh, load_test.py
```

## Request lifecycle

1. Uvicorn receives an HTTP request.
2. `RequestIDMiddleware` validates or generates an `X-Request-ID`, stores it in a
   `ContextVar`, and starts a monotonic timer.
3. FastAPI resolves dependencies (`SettingsDep` reads the settings bound to
   `app.state`) and runs the route.
4. Domain code raises `AppError` subclasses for expected failures. Handlers
   serialize everything to `{"error": {"code", "message", "details"}}`:
   `AppError`, `RequestValidationError`, framework `HTTPException`, and a
   catch-all that logs a stack trace but never leaks it.
5. The middleware emits one structured JSON access log line (method, path,
   status, duration) and returns the request ID in the response header.

All logs go to stdout as single-line JSON; the container runtime collects them.

## Authentication and authorization

1. `POST /api/v1/auth/setup` creates the first administrator only while the
   `users` table is empty. Subsequent calls return 409.
2. `POST /api/v1/auth/login` verifies an Argon2id hash and returns a 15-minute
   HS256 access JWT plus an opaque refresh token. Refresh tokens are stored as
   SHA-256 hashes and rotate on every use; replaying a revoked token revokes the
   entire family.
3. Every authenticated request decodes the JWT and reloads the user, so
   `disabled` and `token_version` changes take effect immediately.
4. `POST /api/v1/auth/media-tokens` mints a separate HMAC token for `<video>`,
   `<img>` and `<audio>` URLs. It is scoped to a user (optionally an item), lasts
   six hours by default, and cannot authenticate management endpoints.
5. `require_user`, `require_admin` and `require_library_access` centralise role
   and library grants. Missing and ungranted libraries both return 404.
6. Login failures are throttled per IP and per username with a process-local
   sliding window (5 per 60 seconds by default).
7. Administrative actions append to `audit_log`; `GET /api/v1/admin/audit`
   exposes them to admins.

## Jobs and events

The `jobs` table is the queue. The worker claims one row with a conditional
`UPDATE ... RETURNING`, respecting per-type and global concurrency limits. On
startup any `running` row is returned to `pending`, which recovers work after a
crash. Handler failures retry with capped exponential backoff; cancellation is
cooperative through a callback. `GET /api/v1/events` streams job snapshots and
updates as SSE by polling the table, so it works across the API/worker process
boundary. Enqueuing, inspecting, and cancelling jobs require an administrator;
the events stream accepts any authenticated user (broadcast playback events
are filtered to the caller's own user id for non-admins).

## Catalog read API

`GET /api/v1/libraries/{id}/items` lists a library's movies with keyset
(cursor) pagination. The cursor is the base64url-encoded sort key plus item id;
it is validated against the requested `sort`/`order`, so a cursor cannot be
replayed under a different ordering. Sort keys are title, added date, year and
rating; null years and ratings are coalesced to a sentinel so `NULL`s order last
in both directions. Filters are genre (case-insensitive), year and watched
state, the last resolved per user through `user_item_state`.

`GET /api/v1/items/{id}` returns the detail shape (movie fields, credits,
versions, artwork and the caller's watch state). `GET /api/v1/images/{id}`
serves a resized WebP/JPEG/PNG variant of a cached original. Both enforce
library access and return 404 rather than 403 for items the caller may not see.

Image URLs cannot send an `Authorization` header, so the image route accepts
either a bearer token or a media token in the query string (`ViewerDep`). Media
tokens may be scoped to one item and are never accepted as bearer credentials,
so they cannot reach the JSON read or management endpoints.

## Configuration

`Settings` is loaded once per process from `HEARTH_*` variables (optionally a
`.env` file) and cached. The app factory accepts explicit settings so tests use
temporary paths. Defaults assume the container filesystem contract:
`/config` persistent, `/transcode` tmpfs, `/media` read-only, and
`/dev/dri/renderD128` optional.

## Security boundaries

- The container runs as UID/GID 1000 with a read-only root filesystem, all
  Linux capabilities dropped, `no-new-privileges`, and only `/config` writable.
- Media is mounted read-only and every served path is a registered
  `media_file` inside a library root; item and artwork routes return 404 unless
  the caller has a grant (or is an administrator).
- No shell string interpolation: subprocesses always receive argument lists
  (`asyncio.create_subprocess_exec`).
- Errors return stable codes without internal details; health checks are
  read-only and never create the database.
- Secrets belong in environment variables or `/config`, never the repository.
- Authentication, roles, media access tokens, login throttling, the durable job
  queue, scanning, metadata matching, direct byte-range streaming and VAAPI/x264
  transcoding are all implemented. Playback negotiation is the pure decision
  engine in `app/services/transcode/decision.py`; see `api.md` §3 and the
  playback ADRs for details.

## Health contract

`GET /api/v1/health` returns:

```json
{
  "status": "ok",
  "version": "1.0.0",
  "database": {"status": "ok", "detail": null},
  "ffmpeg": {"status": "ok", "detail": null, "version": "7.1.5-0+deb13u1"},
  "vaapi": {"status": "ok", "detail": null, "device": "/dev/dri/renderD128",
            "driver": "Intel iHD driver for Intel(R) Gen Graphics - 25.2.3 ()"}
}
```

`status` is `degraded` only when ffmpeg is unusable or an existing database is
unreadable. VAAPI is optional because software transcoding is supported. Startup
runs migrations, so a healthy server normally reports `database.status = ok`; a
missing database is still accepted as `not_initialized` because health checks
themselves never create or migrate it.

## Testing and CI

- Unit tests cover pure logic and the health/error contracts with temporary
  paths and stubbed probes.
- Integration tests use a temp SQLite database, generated fixture media and the
  real ffprobe where the claim under test is about probing (scanner, matching,
  read API). Acceptance tests for scan cost and duration live in
  `tests/integration/test_phase2_acceptance.py`.
- Hardware-dependent tests are marked `@pytest.mark.vaapi`
  (`tests/integration/test_phase7_acceptance.py`).
- CI runs ruff (lint and format), strict mypy, pytest and a wheel build on
  Python 3.12; a web job (type check, unit tests, static build); a container
  job that builds the image, asserts the CPU-only health contract and
  non-root identity, and round-trips backup/restore through `tests/e2e/`; and
  a Playwright job against a fresh container.
- Hardware verification is manual on the real server; results are recorded in
  `docs/archive/progress.md`.
