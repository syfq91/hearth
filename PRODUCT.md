# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Senjya serves a household sharing one self-hosted server:

- **Household members** watch movies and TV, listen to music, and read books and comics in a web browser on desktop or mobile. Each person has an account with personal watch/reading progress, favorites, and access to the libraries granted to them.
- **The self-hosting operator** (often the same person) runs Senjya on a spare PC, NAS, or home server and handles first-run setup, libraries, scans, users, plugins, metadata matching, and monitoring of jobs and transcodes.

Inferred from `README.md`, `AGENTS.md`, and the users/admin routes; the repo contains no interview-confirmed personas or testimonials.

## Product Purpose

Senjya turns the folders of movies, TV shows, music, books, and comics on the operator's own hardware into a fast, good-looking web app for the whole household. Files stay on that hardware, and there is no subscription. It runs as a single Docker container and falls back to CPU transcoding when there is no GPU. Success means household members can find and resume their media from any browser while the operator keeps administration simple.

## Positioning

A complete local media server distributed as one Docker image: FastAPI API, background worker, and static SvelteKit web app over SQLite with no external infrastructure services (no Redis, Postgres, or message broker). It is local-first for metadata and playback, extensible through out-of-tree plugins (metadata providers, scrobbling, notifications, API adapters such as Jellyfin compatibility), and scoped to one node and a handful of concurrent streams rather than horizontal scaling.

## Operating Context

- **Deployment:** Docker Compose v2 on Linux; one container at `http://localhost:8000`; media mounted read-only at `/media`; writable `/config` holds the SQLite database and signing secret; optional GPU device mapping with automatic CPU fallback; TLS and streaming examples for Caddy, Traefik, and Nginx in `docs/guides/reverse-proxy.md`.
- **First run:** the setup wizard creates the first administrator account; there are no default credentials.
- **Library setup:** an administrator adds a library, picks a type (Movies, TV shows, Music, Books) and a folder inside `/media`, then scans. Senjya reads common file/folder naming, embedded tags, local `.nfo` / `metadata.opf` / ComicInfo sidecars, and sidecar artwork; online metadata comes from toggleable plugins.
- **Everyday use:** home shelves offer Continue watching, Continue reading, and favorites; playback runs in the browser with per-device resume; unified search spans every library.
- **Administration:** dashboard areas cover libraries, scans, users, plugins, unmatched metadata fixes, active transcodes and jobs, logs, and backup/restore.
- **Maintenance:** updates pull the image and run migrations automatically; backups cover `/config`.
- **Integrations:** optional ListenBrainz scrobbling from a user profile; external plugins from the `senjya-plugins` repository provide Simkl sync and a Jellyfin-compatible API adapter.

## Capabilities and Constraints

### Capabilities

- **Movies and TV:** HLS fMP4 streaming with VA-API hardware transcoding or software fallback, resume, subtitle and audio-track selection, SSA/ASS subtitle rendering, chapter navigation and skip segments, opt-in trickplay previews, and next-episode prompts.
- **Music:** queue playback with album artwork, track lyrics, playlists, and optional ListenBrainz scrobbling.
- **Books and comics:** in-browser EPUB, PDF, and CBZ/CBR reading with reading-position sync across devices.
- **Household accounts:** separate users, per-user watch/reading progress, favorites, history, per-library access, and admin/user roles; the first admin is created by setup and further users are managed by admins.
- **Discovery:** unified cross-library search by title and cast, home shelves, library browsing, and curated collections.
- **Plugins:** metadata providers (TMDB, MusicBrainz, Open Library, Google Books), scrobbling (Simkl), notifications, and client API adapters (Jellyfin compatibility) configured and toggled from **Admin → Plugins**; plugin settings live in the database.
- **Administration:** libraries, scanning, users, plugins, unmatched/metadata fixes, active transcodes and jobs, logs, and backup/restore (CLI and API).
- **System:** PWA manifest and icons (`web/static/manifest.webmanifest`, `web/static/icons/`), SSE events, and a generated typed OpenAPI client.

### Constraints

- Single node, a handful of concurrent streams; no external infrastructure services. The `jobs` table is the queue for the `senjya worker`.
- SQLite in WAL mode with Alembic migrations; transactions stay short and never span network or ffmpeg I/O.
- Container defaults stay hardened: UID/GID 1000, read-only root filesystem, dropped capabilities, no-new-privileges, read-only `/media`, writable `/config` only.
- Secrets never appear in the repository, logs, or API responses. Media tokens are scoped and short-lived, valid only as media credentials.
- Every served path must resolve to a registered media file inside a library root; inaccessible resources return 404.
- Health checks are read-only and never create or migrate the database.
- CORS is configured by `SENJYA_CORS_ORIGINS` (default `["*"]` for LAN use).
- Keyboard and screen-reader affordances, including visible focus, are preserved in the player and shelves; the 10-foot TV mode was removed and its spatial-navigation code is gone.
- License: MIT; TMDB and third-party attribution is recorded in `docs/attribution.md`.

### Not recorded

- A formal accessibility conformance standard (e.g., WCAG level) is not stated in the repository.
- No hosted, managed, paid, or support offering exists or is planned in the repository.

## Brand Commitments

- **Name:** Senjya.
- **Tagline:** "Your media, your server."
- **Voice:** plain, direct, second-person, household-oriented; benefits and concrete steps over jargon (as in `README.md`).
- **Existing assets:** app icons and PWA manifest in `web/static/` and `web/static/manifest.webmanifest`; normative visual tokens live in `DESIGN.md`, and static reference mockups live in `docs/design/*.html` (pre-dusk design doc archived in `docs/archive/design-system.md`).
- **Attribution:** third-party notices (TMDB and others) in `docs/attribution.md`.

## Evidence on Hand

- `README.md` — operator-facing overview, quick start, everyday use, hardware acceleration, long-term operation.
- `AGENTS.md` — product design target, architecture constraints, environment defaults.
- `docs/guides/` — configuration, hardware transcoding, backup and upgrade, reverse proxy, troubleshooting, plugins.
- `docs/development/` — architecture, API reference, endpoint index, frontend decision, reader integration, generated artifacts.
- `DESIGN.md` and `docs/design/*.html` — normative design tokens and static reference mockups for login, setup, home, library, and admin (pre-dusk doc archived in `docs/archive/design-system.md`).
- `docs/decisions/decisions.md` — architecture decision records with index.
- `docs/assets/` — images referenced by documentation.
- `CHANGELOG.md` — released and unreleased behavior changes.
- `web/` — SvelteKit 3 / Svelte 5 static SPA; `tests/` — pytest unit/integration suite; `web/e2e/` — Playwright specs with fixtures in `web/e2e/fixtures/media`.

Absent: user testimonials, press, case studies, or pricing claims. No benchmark claims beyond what `docs/development/hardware-tests.md` records.

## Product Principles

1. **Your media stays yours.** Local files, local-first metadata sidecars, and no external service required to play or read.
2. **One node, minimal moving parts.** One container, SQLite, an in-process worker and job queue; avoid new infrastructure dependencies.
3. **Built for a household.** Separate accounts, personal progress and favorites, per-library access, and honest 404s that never leak inaccessible resources.
4. **Playback first, on any browser.** Fast browsing and resume, hardware acceleration when present with automatic CPU fallback, and preserved keyboard and screen-reader access.
5. **Extensible without bloat.** Online metadata and integrations ship as toggleable plugins outside the core image.

## Accessibility & Inclusion

- Keyboard operation, screen-reader affordances, and visible focus must be preserved in the player and shelves.
- Mobile web access is part of the household use case; the SPA is static and served by FastAPI.
- No formal accessibility conformance level or assistive-technology test matrix is recorded; this is an open decision.
