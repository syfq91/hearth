# Architecture Decision Records (ADRs)

## ADR index

One line per decision. Read the full ADR only when the line is not enough.
Numbers 052 and 059 were never assigned.

### Foundations and infrastructure

- [ADR 001: Package and Environment Management with uv](#adr-001-package-and-environment-management-with-uv)
- [ADR 002: Render Group GID Configuration for Container](#adr-002-render-group-gid-configuration-for-container)
- [ADR 003: Observable Core Primitives](#adr-003-observable-core-primitives)
- [ADR 004: Health Endpoint Semantics in Phase 0](#adr-004-health-endpoint-semantics-in-phase-0)
- [ADR 005: Request ID Trust and Propagation](#adr-005-request-id-trust-and-propagation)
- [ADR 006: CLI Stub Behavior](#adr-006-cli-stub-behavior)
- [ADR 007: Container Image and Runtime Hardening](#adr-007-container-image-and-runtime-hardening)
- [ADR 008: CI Gates and Local Hooks](#adr-008-ci-gates-and-local-hooks)
- [ADR 009: Async SQLite Foundation, UUIDv7 and Migration Locking](#adr-009-async-sqlite-foundation-uuidv7-and-migration-locking)
- [ADR 020: OpenAPI Snapshot and Drift Check](#adr-020-openapi-snapshot-and-drift-check)
- [ADR 035: Developer Test Player Delivery and Scope](#adr-035-developer-test-player-delivery-and-scope)
- [ADR 070: Move Container Base Image to Debian 13 (Trixie)](#adr-070-move-container-base-image-to-debian-13-trixie)
- [ADR 086: Persistent Data Volume for Regenerable Caches](#adr-086-persistent-data-volume-for-regenerable-caches)
- [ADR 088: Drop Python 3.12 and Upgrade to Python 3.14](#adr-088-drop-python-312-and-upgrade-to-python-314)

### Identity and access

- [ADR 010: Phase 1 Identity and Library Schema](#adr-010-phase-1-identity-and-library-schema)
- [ADR 011: Argon2id Parameters and Credential Input Bounds](#adr-011-argon2id-parameters-and-credential-input-bounds)
- [ADR 012: Authentication Flow and Token Semantics](#adr-012-authentication-flow-and-token-semantics)
- [ADR 013: Token Validation Details](#adr-013-token-validation-details)
- [ADR 014: Media Access Token Format](#adr-014-media-access-token-format)
- [ADR 015: Library Authorization Returns 404 and Admins Bypass Grants](#adr-015-library-authorization-returns-404-and-admins-bypass-grants)
- [ADR 016: User Management Safeguards](#adr-016-user-management-safeguards)
- [ADR 017: Library Path Containment and Visibility](#adr-017-library-path-containment-and-visibility)
- [ADR 018: Login Throttling and Audit Visibility](#adr-018-login-throttling-and-audit-visibility)

### Jobs, events, and observability

- [ADR 019: Durable Jobs, Claiming and SSE Delivery](#adr-019-durable-jobs-claiming-and-sse-delivery)
- [ADR 028: Scan Jobs, Scheduling and Watching](#adr-028-scan-jobs-scheduling-and-watching)
- [ADR 048: Music Play Tracking and ListenBrainz Scrobbling](#adr-048-music-play-tracking-and-listenbrainz-scrobbling)
- [ADR 062: Administrative Transcode Diagnostics, Session Management, and Log Tailing](#adr-062-administrative-transcode-diagnostics-session-management-and-log-tailing)
- [ADR 075: Scrobbler Plugins Receive Durable Watch Events](#adr-075-scrobbler-plugins-receive-durable-watch-events)
- [ADR 076: Generic Plugin Tasks and Schedulers](#adr-076-generic-plugin-tasks-and-schedulers)
- [ADR 077: Lazy, Bounded Trickplay Sprites](#adr-077-lazy-bounded-trickplay-sprites)
- [ADR 083: Bearer-Only SSE Authentication](#adr-083-bearer-only-sse-authentication)

### Catalog, scanning, and metadata

- [ADR 021: Typed ffprobe Boundary](#adr-021-typed-ffprobe-boundary)
- [ADR 022: Catalog Shape, FTS5 and Move Identity](#adr-022-catalog-shape-fts5-and-move-identity)
- [ADR 023: Scanner Reconciliation and Safeguards](#adr-023-scanner-reconciliation-and-safeguards)
- [ADR 024: Filename Parsing Rules](#adr-024-filename-parsing-rules)
- [ADR 025: Metadata Providers and Caching](#adr-025-metadata-providers-and-caching)
- [ADR 026: Matching, Scoring and Retry Policy](#adr-026-matching-scoring-and-retry-policy)
- [ADR 027: Artwork Caching and Variants](#adr-027-artwork-caching-and-variants)
- [ADR 029: Phase 2 Acceptance Fixtures and Real-Probe Measurement](#adr-029-phase-2-acceptance-fixtures-and-real-probe-measurement)
- [ADR 030: Catalog Read API, Cursor Design and Artwork Authentication](#adr-030-catalog-read-api-cursor-design-and-artwork-authentication)
- [ADR 037: TV Shows Data Model Hierarchy and MediaFile Linkage](#adr-037-tv-shows-data-model-hierarchy-and-mediafile-linkage)
- [ADR 038: TV Episode Parsing Rules and Folder Hints](#adr-038-tv-episode-parsing-rules-and-folder-hints)
- [ADR 039: TMDB TV Metadata Mapping and Episode Groups Policy](#adr-039-tmdb-tv-metadata-mapping-and-episode-groups-policy)
- [ADR 040: TV Series Scanner, Cascade Reconciliation and Manual Rematch](#adr-040-tv-series-scanner-cascade-reconciliation-and-manual-rematch)
- [ADR 041: TV Shows API Endpoints, Next-Up Progression, and Shelf Integration](#adr-041-tv-shows-api-endpoints-next-up-progression-and-shelf-integration)
- [ADR 042: Local TV Metadata Discovery via tvshow.nfo and episode.nfo](#adr-042-local-tv-metadata-discovery-via-tvshownfo-and-episodenfo)
- [ADR 043: Music Catalog and Playlist Models](#adr-043-music-catalog-and-playlist-models)
- [ADR 044: Mutagen Tag Reading and Music Scanner Integration](#adr-044-mutagen-tag-reading-and-music-scanner-integration)
- [ADR 045: MusicBrainz and Cover Art Archive Metadata Enrichment](#adr-045-musicbrainz-and-cover-art-archive-metadata-enrichment)
- [ADR 046: Native Music and Playlist API Architecture](#adr-046-native-music-and-playlist-api-architecture)
- [ADR 047: Direct Audio Streaming and Gapless-Friendly Range Support](#adr-047-direct-audio-streaming-and-gapless-friendly-range-support)
- [ADR 049: Book Catalog and Reading Progress Data Model](#adr-049-book-catalog-and-reading-progress-data-model)
- [ADR 050: In-Process Book Readers and PDF Cover Extraction Licensing](#adr-050-in-process-book-readers-and-pdf-cover-extraction-licensing)
- [ADR 051: Open Library and Google Books Metadata Providers](#adr-051-open-library-and-google-books-metadata-providers)
- [ADR 065: Database-Overridden Metadata Provider API Keys](#adr-065-database-overridden-metadata-provider-api-keys)
- [ADR 066: Jellyfin-Style Plugin System and Metadata Provider Decoupling](#adr-066-jellyfin-style-plugin-system-and-metadata-provider-decoupling)
- [ADR 072: Visibility of Soft-Deleted Media](#adr-072-visibility-of-soft-deleted-media)
- [ADR 082: Reject Overlapping Library Roots](#adr-082-reject-overlapping-library-roots)

### Playback and transcoding

- [ADR 031: Direct Streaming, Range Semantics and Path Containment](#adr-031-direct-streaming-range-semantics-and-path-containment)
- [ADR 032: Playback State Writes and Auto-Watched Semantics](#adr-032-playback-state-writes-and-auto-watched-semantics)
- [ADR 033: Home Shelf Membership and Ordering](#adr-033-home-shelf-membership-and-ordering)
- [ADR 034: Subtitle IDs, Live Discovery and WebVTT Conversion](#adr-034-subtitle-ids-live-discovery-and-webvtt-conversion)
- [ADR 036: Playback-Info Request/Response Contract](#adr-036-playback-info-requestresponse-contract)
- [ADR 053: VAAPI Capability Probe and Hardware Encoder Verification](#adr-053-vaapi-capability-probe-and-hardware-encoder-verification)
- [ADR 054: Client Capability Profiles and Preset Resolution](#adr-054-client-capability-profiles-and-preset-resolution)
- [ADR 055: Pure-Function Playback Decision Engine and Transcode Matrix](#adr-055-pure-function-playback-decision-engine-and-transcode-matrix)
- [ADR 056: Deterministic FFmpeg Command Builder and Pipeline Snapshots](#adr-056-deterministic-ffmpeg-command-builder-and-pipeline-snapshots)
- [ADR 057: Transcode Session Manager, Concurrency Caps, and Hardware Crash Fallback](#adr-057-transcode-session-manager-concurrency-caps-and-hardware-crash-fallback)
- [ADR 058: HLS fMP4 Delivery and Token Propagation](#adr-058-hls-fmp4-delivery-and-token-propagation)
- [ADR 060: Direct On-the-Fly Music Transcoding Pipeline](#adr-060-direct-on-the-fly-music-transcoding-pipeline)
- [ADR 061: Developer Test Player Transcoding and HLS Integration](#adr-061-developer-test-player-transcoding-and-hls-integration)
- [ADR 064: Remove AMD Hardware Transcoding Support](#adr-064-remove-amd-hardware-transcoding-support)
- [ADR 069: Ordered Conditional Transcode Targets](#adr-069-ordered-conditional-transcode-targets)
- [ADR 071: Quality Selection via Negotiated Ceilings](#adr-071-quality-selection-via-negotiated-ceilings)
- [ADR 080: Live-Read Track Lyrics (Sidecar Over Embedded)](#adr-080-live-read-track-lyrics-sidecar-over-embedded)
- [ADR 081: Remove Per-User Item Ratings](#adr-081-remove-per-user-item-ratings)

### Web client

- [ADR 063: Frontend Framework Selection (Phase 9, Step 1)](#adr-063-frontend-framework-selection-phase-9-step-1)
- [ADR 067: Migration from Video.js to Native HTML5 Video, hls.js, and Jellyfin ASS Subtitle Pipeline](#adr-067-migration-from-videojs-to-native-html5-video-hlsjs-and-jellyfin-ass-subtitle-pipeline)
- [ADR 068: Remove Legacy Compatibility Shims Before Public Release](#adr-068-remove-legacy-compatibility-shims-before-public-release)
- [ADR 073: ReplayGain Is Opt-In to Preserve Background Playback](#adr-073-replaygain-is-opt-in-to-preserve-background-playback)
- [ADR 074: Web Build Target ES2022](#adr-074-web-build-target-es2022)
- [ADR 078: Remove 10-Foot TV Mode](#adr-078-remove-10-foot-tv-mode)
- [ADR 079: Configurable Album Genre Source](#adr-079-configurable-album-genre-source)
- [ADR 084: Client Token Storage in localStorage](#adr-084-client-token-storage-in-localstorage)
- [ADR 085: Optional Session-Only Token Storage](#adr-085-optional-session-only-token-storage)
- [ADR 087: Adopt Dusk Brand System, Self-Hosted Outfit Font, and Light Theme](#adr-087-adopt-dusk-brand-system-self-hosted-outfit-font-and-light-theme)

## Current constraints

Check these before proposing a change in the affected area.

- Hidden libraries and items return 404, never 403 (ADR 015).
- The committed OpenAPI schema is a CI gate; regenerate it with the client
  types and endpoint index when a route or model changes (ADR 020).
- AMD VAAPI support was removed; Intel QuickSync and software x264 are the
  supported transcode paths (ADR 064).
- Online provider credentials and enabled state come only from plugin config in
  the `settings` table. No environment-variable fallback and no legacy
  `/api/v1/admin/metadata/settings` API (ADRs 066, 068).
- Playback uses native HTML5 video, hls.js, and JASSUB for ASS subtitles.
  Video.js is removed (ADR 067).
- Legacy compatibility shims were removed before public release. Do not add
  aliases, tolerant parsing, or a second source of truth (ADR 068).
- Plugin network work belongs in durable jobs, not request handlers (ADRs 075,
  076).
- Web build target is ES2022 (ADR 074).
- The 10-foot TV mode, its `html.tv` scaling, and the spatial-focus/gamepad
  navigation were removed. Do not reintroduce a separate TV-only focus layer;
  keyboard support and visible focus stay global (ADR 078).

---

## ADR 001: Package and Environment Management with uv

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Fast, reproducible, and lockfile-backed dependency management is required for both local development and multi-stage container builds.
- **Decision:** Use Astral's `uv` with `pyproject.toml` and PEP 735 `[dependency-groups]` for development dependencies.
- **Alternatives Considered:** Poetry (slower resolver/installs, less standard PEP 735 support), pip + venv (lacks native lockfile and fast caching).

## ADR 002: Render Group GID Configuration for Container

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Access to `/dev/dri/renderD128` inside unprivileged Docker containers requires membership in the host's `render` group, but the render GID varies across Linux distributions (e.g., 105 on Ubuntu/Debian, 992 on Arch, etc.).
- **Decision:** Parameterize `RENDER_GID` in `compose.yaml` with a default of `105` and document host GID detection (`getent group render`).
- **Alternatives Considered:** Running container as root (violates security-by-default rule), chmod 666 on `/dev/dri` on host (insecure host modification).

## ADR 003: Observable Core Primitives

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Every request must be traceable and every error must be machine-readable before any feature endpoints exist. The plan fixes the error envelope and requires JSON logs with a request ID.
- **Decision:** Emit single-line JSON to stdout via a custom `logging.Formatter`, and carry the request ID in a `ContextVar` so it propagates through async tasks without passing it explicitly. Errors are raised as `AppError` subclasses and serialized centrally to `{"error": {"code", "message", "details"}}`; FastAPI request-validation errors are mapped to the same shape with `jsonable_encoder` for safe serialization, and uncaught exceptions are logged with a stack trace but returned without internal details.
- **Alternatives Considered:** `structlog`/`python-json-logger` (extra dependency for a small formatter), per-endpoint error responses (inconsistent shapes), returning exception text to clients (leaks internals).

## ADR 004: Health Endpoint Semantics in Phase 0

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** The Phase 0 acceptance criteria require the health endpoint to report the ffmpeg version and honest VAAPI availability, but the database schema does not exist until Phase 1.
- **Decision:** `/api/v1/health` reports `database`, `ffmpeg` and `vaapi` components. Overall `status` is `ok` when ffmpeg works and the database is either `ok` or `not_initialized`; a missing database is expected until Phase 1 and is not degraded. VAAPI is informational only and never degrades health, because software transcoding is a supported fallback. Health checks open an existing database read-only and never create one.
- **Alternatives Considered:** Failing health when the DB is absent (breaks Phase 0 container checks), treating VAAPI as required (fails on every non-GPU host), probing capabilities deeply here (duplicates the Phase 4 probe and slows every health check).

## ADR 005: Request ID Trust and Propagation

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Logs need one correlation ID per request, and clients/proxies often supply `X-Request-ID`.
- **Decision:** Accept an incoming `X-Request-ID` only when it matches `[A-Za-z0-9._-]{1,64}`; otherwise generate a UUID4 hex value. Store it in a `ContextVar` for the lifetime of the request and echo it in the response header. This bounds untrusted header content before it reaches logs.
- **Alternatives Considered:** Always generating server-side IDs (loses proxy correlation), trusting arbitrary headers (log injection and unbounded values), storing the ID on `request.state` only (does not reach log records emitted by libraries).

## ADR 006: CLI Stub Behavior

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Phase 0 delivers the CLI contract before the database and job runner exist.
- **Decision:** `senjya api` runs uvicorn with our JSON logging and disables uvicorn's duplicate access log. `senjya worker` idles on a signal-driven asyncio loop so compose orchestration and shutdown handling can be verified now. `senjya migrate` logs its pending status and exits 0 (safe, idempotent stub), while `senjya create-admin` exits 1 because reporting success for an uncreated admin would be misleading.
- **Alternatives Considered:** Failing every stub (breaks compose startup before Phase 1), silently exiting 0 for `create-admin` (hides an unimplemented security-critical path).

## ADR 007: Container Image and Runtime Hardening

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** The image must carry ffmpeg, the Intel non-free VAAPI driver and the AMD/Mesa driver on a Debian base, while running unprivileged. The plan fixes Debian 12, non-root, tini and a parameterized render GID.
- **Decision:** Use a two-stage build on `python:3.12-slim-bookworm`: uv 0.10.7 installs the locked environment into `/app/.venv` (non-editable), then the runtime stage copies only the venv and adds ffmpeg, `vainfo`, `libva-drm2`, `mesa-va-drivers`, `intel-media-va-driver-non-free` and tini. Enable Debian's `non-free`/`non-free-firmware` components explicitly. Run as UID/GID 1000 `senjya` with a read-only root filesystem, all capabilities dropped, `no-new-privileges`, a writable `/config` volume, and tmpfs for `/transcode` (4 GB) and `/tmp`. Media is a read-only bind mount. The image healthcheck calls `/api/v1/health` with the stdlib so curl is not installed. GPU passthrough lives in the base compose file; `docker/compose.cpu.yaml` removes `devices` and `group_add` with Compose `!override` for hosts without a render node.
- **Alternatives Considered:** Alpine (musl driver gaps called out in the plan), running as root or privileged (rejected by the security rule), installing `curl` just for the healthcheck, hard-coding the render GID (varies by host), making GPU passthrough mandatory (breaks CPU-only hosts and the graceful-degradation criterion).

## ADR 008: CI Gates and Local Hooks

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** CI must prove lint, strict typing, tests and a runnable image, and the plan asks for pre-commit hooks.
- **Decision:** GitHub Actions runs a `quality` job (ruff check, ruff format check, mypy, pytest, wheel build) on Python 3.12 with uv 0.10.7 and `--locked` installs. A dependent `container` job builds the Dockerfile, starts it without a GPU, asserts the health contract (ffmpeg present, VAAPI unavailable, DB not initialized) and checks UID/GID 1000. Local hooks use ruff 0.17.1 plus basic hygiene hooks via `uvx pre-commit`; `check-yaml` excludes `compose.cpu.yaml` because Compose's `!override` tag is not plain YAML.
- **Alternatives Considered:** Running pytest inside the container (slower and duplicates the smoke test), using `prek` (viable, but pre-commit keeps contributor setup standard), making the container job independently buildable without tests (delays feedback and doubles runner cost).

## ADR 009: Async SQLite Foundation, UUIDv7 and Migration Locking

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Phase 1 needs a time-sortable identifier scheme, SQLite durability and concurrency pragmas, and schema creation that is safe when the API and worker start at the same time. Python 3.12 has no `uuid.uuid7`.
- **Decision:** Implement UUIDv7 directly (48-bit millisecond timestamp, RFC 9562 version/variant bits, random tail) and store IDs as 36-character text. Use SQLAlchemy 2.0 async with `aiosqlite`; every connection applies `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000` and `synchronous=NORMAL`. Use a custom `UTCDateTime` type because SQLite drops timezone information. Alembic runs from an async `env.py`, and `run_migrations_async` executes it in a worker thread because Alembic owns an event loop. Startup upgrades are serialised with `fcntl.flock` on `/config/.migrations.lock`, and the database URL is passed through Alembic `config.attributes` so tests never fall back to process-wide settings. The initial `0001_initial` revision is an empty baseline; Phase 1 tables arrive in the next revision.
- **Alternatives Considered:** `uuid6`/`uuid-utils` dependency (unnecessary for a small, well-specified function), naive `DateTime` columns with manual timezone handling (error-prone), running Alembic in-process (raises "asyncio.run() cannot be called from a running event loop"), SQLite `BEGIN IMMEDIATE` for migrations (does not cover pre-connection schema work), a separate migration container (compose complexity without a second writer).

## ADR 010: Phase 1 Identity and Library Schema

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Auth, per-user library grants and durable jobs need a schema that stays correct under SQLite while remaining Postgres-compatible.
- **Decision:** Usernames are normalized to lowercase and constrained by application validation, so the unique index is portable and login is case-insensitive. Access tokens carry a `token_version` claim; disabling a user is checked against the database on every request (immediate revocation) and password resets increment the version to invalidate outstanding access tokens. Refresh tokens store only a SHA-256 hash plus a `family_id`; rotation revokes the presented row and reuse of a revoked row revokes the family. Libraries own `library_paths` and `library_access` with cascade deletes and uniqueness per pair. `settings` is a JSON-encoded key/value table. Jobs carry claim, retry, cancellation and progress fields with a composite `(status, run_after)` index for the polling claim query. Audit rows are append-only and keep a nullable actor so deleting a user does not erase history.
- **Alternatives Considered:** Case-sensitive usernames with a lower() expression index (less portable), JWT-only revocation (cannot satisfy immediate disable), plaintext refresh tokens (credential leak), separate audit database (overkill for a single node), one table per job type (does not support a generic worker).

## ADR 011: Argon2id Parameters and Credential Input Bounds

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Password storage and login input need safe defaults without a tuning exercise.
- **Decision:** Use Argon2id at 19 MiB memory, 2 iterations and 1 lane (OWASP baseline), with per-hash random salts and `check_needs_rehash` support. Verification treats malformed hashes as a failed login. Passwords have a documented minimum (8, configurable) and a hard maximum of 1024 characters to bound hashing cost. Usernames are trimmed, lowercased and restricted to `[a-z0-9][a-z0-9_.-]{2,63}`.
- **Alternatives Considered:** bcrypt (memory-hardness and 72-byte truncation), PBKDF2 (weaker GPU resistance), unbounded password length (cheap denial of service against the hasher).

## ADR 012: Authentication Flow and Token Semantics

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Phase 1 needs a first-run admin, short-lived access tokens that can be revoked immediately, and refresh rotation resistant to replay.
- **Decision:** Setup is allowed only while `users` is empty and returns a token pair on success. Login normalizes usernames and verifies against a real dummy Argon2 hash when the user is unknown to equalize timing. Access tokens are HS256 JWTs (15 minutes) carrying `sub`, `role`, `tv` (token version), `type`, `iss`, `iat`, `exp` and `jti`; every authenticated request reloads the user so `disabled` and `token_version` take effect immediately. Refresh tokens are 48-byte URL-safe random strings stored only as SHA-256 hashes, share a `family_id` across rotations, and rotate on every use. A revoked token presented again revokes every still-live token in its family and returns 401 `refresh_token_reuse`. Rotation uses a conditional `UPDATE ... WHERE revoked_at IS NULL` so concurrent refreshes cannot both win. Logout revokes the presented token's family but leaves the access token valid until expiry (15 minutes) to avoid logging out other devices.
- **Alternatives Considered:** Storing refresh tokens in plaintext (leak risk), refresh reuse returning a generic 401 without family revocation (does not meet the phase criterion), incrementing `token_version` on logout (logs out all devices), server-side access-token sessions (more state than a home server needs), opaque access tokens (extra lookup on every request).

## ADR 013: Token Validation Details

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Access tokens and refresh tokens need tightly defined validation so a token minted for one purpose cannot be replayed as another.
- **Decision:** Access tokens are validated for signature, issuer, audience (`senjya-api`), expiry, required claims and `type=access`. Token timestamps are truncated to whole seconds so the returned `expires_at` matches the JWT `exp` exactly. Refresh tokens are never stored raw; tests assert the database contains only 64-character SHA-256 digests.
- **Alternatives Considered:** Relying on signature alone (allows cross-purpose replay), accepting tokens without an audience (harder to separate future token types), returning microsecond-precision expiry that does not match the encoded claim.

## ADR 014: Media Access Token Format

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** `<video>`, `<img>` and `<audio>` cannot send an Authorization header, so media URLs need a separate, narrowly scoped credential. This is needed before Phase 3 streaming exists so the contract is stable.
- **Decision:** Tokens are `base64url(payload).base64url(HMAC-SHA256(media_key, payload))`, where the media key is derived from the installation secret with a separate domain string from the JWT key. The payload carries `sub`, optional `item`, `tv`, `scope=media`, `iat`, `exp` and `jti`. Default lifetime is 6 hours (`SENJYA_MEDIA_TOKEN_SECONDS`). Verification is constant-time, checks scope and expiry, and a dependency re-checks the user's disabled flag and token version on every media request. Minting requires a normal bearer token at `POST /api/v1/auth/media-tokens`. Media tokens cannot authenticate management endpoints because they are never accepted as bearer credentials and their scope is checked.
- **Alternatives Considered:** Signed URLs with JWT (larger and shares the access-token validation path), cookies (not usable by every native media element/client), long-lived API keys (cannot be revoked or scoped per item), putting access tokens in query strings (leaks a management credential into logs and history).

## ADR 015: Library Authorization Returns 404 and Admins Bypass Grants

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** The phase requires a user without library access to receive 404 rather than 403, and every later item/stream route must apply the same rule.
- **Decision:** `require_library_access(library_id)` loads the library, returns 404 `library_not_found` for both missing libraries and libraries the user has no grant for, and returns the ORM object otherwise. Administrators implicitly access every library; normal users require a `library_access` row. `GET /api/v1/libraries` filters rather than 404s because it is a collection. Later item and stream endpoints must depend on this helper (or an item-level equivalent) instead of checking access inline.
- **Alternatives Considered:** 403 for ungranted libraries (reveals existence and violates the criterion), admin-only implicit access disabled (makes administration require self-grants), per-route inline checks (easy to forget and hard to audit).

## ADR 016: User Management Safeguards

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Admin user management can lock a household out or silently leave old credentials valid.
- **Decision:** Admin-only `/api/v1/users` supports create, list, read, patch (username, role, enabled, bitrate cap, transcode permission, max rating, library grants) and password reset. Grants are replaced atomically on update and unknown library ids return 404. Creating or re-enabling an account checks `SENJYA_MAX_ENABLED_USERS` (default 15). Disabling bumps `token_version` and revokes all live refresh tokens, so re-enabling cannot resurrect a previously issued access token. Password reset bumps `token_version` and revokes refresh tokens. Admins cannot disable or demote themselves, and an update that would remove the final enabled admin is rejected. Audit entries record actions and changed field names but never passwords or hashes.
- **Alternatives Considered:** Soft deleting accounts (unnecessary now), letting admins disable themselves (easy lockout), leaving refresh tokens alive after reset/disable (violates immediate-revocation intent), deleting grants through separate endpoints (chatty and hard to keep atomic).

## ADR 017: Library Path Containment and Visibility

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Library roots come from administrators but must never allow a scan or stream to escape the read-only media mount. Normal users also do not need host filesystem layout.
- **Decision:** `validate_library_paths` requires absolute paths, resolves them with `strict=True`, requires a directory, checks it is inside `SENJYA_MEDIA_DIR` using `Path.is_relative_to` after resolution, and checks `R_OK|X_OK`. This blocks `..` segments and symlinks that point outside the mount. Duplicate paths are collapsed; an empty list is invalid. Admin CRUD lives on `/api/v1/libraries`; root paths are returned only to admins, while normal users receive id, name and type. Deleting a library cascades its path and access rows but never touches media files.
- **Alternatives Considered:** `os.path.commonpath` on unresolved strings (symlink bypass), trusting admin input (a typo could expose `/` to the scanner), exposing paths to every user (unnecessary information disclosure), rejecting the mount root itself (legitimate single-root setups).

## ADR 018: Login Throttling and Audit Visibility

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Login is the only unauthenticated credential endpoint, and the audit table needs an operator-facing read path.
- **Decision:** Failed logins are counted in a process-local sliding window for both `ip:<addr>` and `user:<lowercased username>`, with defaults of 5 failures per 60 seconds. Checks happen before password verification and raise 429 with a `Retry-After` header; a successful login clears the username counter (the IP counter ages out naturally). Client IPs come from the socket unless `SENJYA_TRUST_PROXY_HEADERS=true`, because `X-Forwarded-For` is spoofable. `GET /api/v1/admin/audit` exposes newest-first entries with a limit (1-200) and optional action filter to admins only. Audit details never contain passwords or hashes.
- **Alternatives Considered:** Persistent throttle counters (extra writes on every failed login), only per-IP limiting (allows distributed guessing of one account), only per-username limiting (allows spraying many accounts), trusting proxy headers by default (trivial bypass), a separate audit UI (frontend is out of scope until Phase 9).

## ADR 019: Durable Jobs, Claiming and SSE Delivery

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Background work must survive process restarts, avoid duplicate execution, support per-type concurrency and expose progress without Redis. The API and worker run in separate containers sharing one SQLite file.
- **Decision:** Jobs live in the `jobs` table. A worker claims work with a single conditional `UPDATE ... WHERE status='pending' ... RETURNING id`, so two processes cannot run the same row. Startup requeues every `running` row (including rows claimed by a dead process); graceful shutdown cancels handlers and requeues rows claimed by that worker id. Concurrency is enforced per job type by the handler registry plus a global `SENJYA_JOB_WORKER_CONCURRENCY`. Failures retry with capped exponential backoff until `max_attempts`; handlers observe cancellation through a callback and raise `JobCancelled`. Handlers receive a `JobContext` with progress and cancellation callbacks and never hold a session across work. SSE at `/api/v1/events` polls the jobs table (1s) rather than using an in-process queue, so events work when the job runs in the worker container; it sends an initial active-job snapshot, updates, and 15s keepalives. Only admins may stream events, and clients must use `fetch`-based SSE because `EventSource` cannot set the bearer header. Compose gains a `worker` service using the same image and config volume.
- **Alternatives Considered:** In-memory `asyncio.Queue` (loses jobs on restart and does not cross containers), Redis (explicitly out of scope), `SELECT ... FOR UPDATE SKIP LOCKED` (SQLite has no such lock; conditional update is portable), SSE via in-process pub/sub (worker events invisible to the API process), WebSockets (extra protocol for one-way progress).

## ADR 020: OpenAPI Snapshot and Drift Check

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** The phase requires the OpenAPI schema to be generated and committed by a script, and a stale snapshot silently misleads client authors.
- **Decision:** `scripts/export_openapi.py` builds the app with isolated settings and writes `docs/openapi.json` with sorted keys and stable indentation. `--check` compares the committed file with a fresh render. CI runs `--check` before tests, and a unit test asserts both freshness and the presence of every Phase 1 route. The script never opens the database.
- **Alternatives Considered:** Writing the schema from a running server (requires Docker and a live process), committing the schema without a verification step (drifts immediately), generating at request time (adds latency and non-determinism).

## ADR 021: Typed ffprobe Boundary

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Playback and scanning need stable, typed stream information, and a corrupt or slow file must not fail a library scan or block the event loop.
- **Decision:** `services/media/probe.py` invokes `ffprobe` with an argument list and a configurable timeout, parses a deliberately small subset of `-show_format/-show_streams/-show_chapters` into Pydantic models, and raises `ProbeError` for missing binaries, timeouts, non-zero exits and malformed JSON. HDR is classified only from concrete tags/side data (`smpte2084` → HDR10, `arib-std-b67` → HLG, Dolby Vision tags/side data), never inferred from bit depth or resolution. The full model is stored as JSON on the media file so playback decisions do not re-probe unchanged files; scanner-level concurrency and error isolation are the scanner's responsibility.
- **Alternatives Considered:** Keeping raw ffprobe dicts (untyped and unstable across ffmpeg versions), using ffmpeg-python/ffprobe-python wrappers (extra dependency over a simple argument list), raising application errors from the media layer (would turn one bad file into a failed scan).

## ADR 022: Catalog Shape, FTS5 and Move Identity

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Scanning must be idempotent, files may be versions of one movie, renames must not lose state, and Phase 8 needs fast title search. SQLite remains the only store.
- **Decision:** A generic `media_items` row owns files, artwork, genres, credits and per-user state; `movies` holds movie-only columns. `media_files.path` is unique and rows are soft-deleted with `missing_since`, then removed after a grace period. Every file stores a SHA-256 `partial_hash` over its size plus the first/last 64 KiB, indexed with size, so a vanished path and a new path can be paired as a move without re-probing. Titles are indexed by an external-content FTS5 table (`media_items_fts`) with insert/update/delete triggers; queries join on the implicit `media_items.rowid`. `UserItemState` is pulled forward from Phase 3 so the Phase 2 acceptance test can prove that moves preserve watch progress.
- **Alternatives Considered:** One table per media type with duplicated state (loses shared user state), deleting missing files immediately (a temporarily unmounted library would lose history), application-only FTS synchronization (misses bulk/admin writes and is easy to forget), standalone FTS storage (doubles title storage).

## ADR 023: Scanner Reconciliation and Safeguards

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** A scan must be cheap when nothing changed, must not lose watch state on a rename, must tolerate corrupt files, and must not wipe a library because a mount was temporarily unavailable.
- **Decision:** The scanner walks in a thread, then hashes new/changed files and probes only those, with a configurable concurrency limit. It pairs a new path with an absent catalog path when size and the 64 KiB-edge SHA-256 match; the existing file row and item are updated in place, so item ids and user state survive. Unchanged files are not hashed or probed. Removals are soft (`missing_since`) for a configurable grace period, then file rows and empty items are deleted. If more than 30% of at least 10 active files in the scanned scope would disappear, the scan aborts before any writes and records an `aborted` status and reason. Watcher-driven scans limit both the walk and removal detection to the changed directories. Probe/hash failures are per-file errors; the database transaction is only opened after all I/O and holds no external operations.
- **Alternatives Considered:** Full-content hashes (too slow on large libraries), inode-only move detection (not stable across filesystems/backups), immediate hard deletes (loses state on transient unmounts), aborting the whole scan on one corrupt file (one bad file would hide the rest of the library), holding a transaction during probing (would block SQLite writers for seconds/minutes).

## ADR 024: Filename Parsing Rules

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Release names are inconsistent, and a parser that guesses too aggressively loses parts of real titles. Folders are often more trustworthy than scene-style file names.
- **Decision:** `guessit` parses movie names after converting dot/underscore separators to spaces. Hyphens are preserved so titles such as `Spider-Man` survive; guessit's `alternative_title` is joined back with ` - `. A leading `Part N` marker is extracted before guessing and reattached, preventing it from truncating titles such as `Mission Impossible - Dead Reckoning`. Numeric titles (`1984`, `1917`) are never treated as release years unless another year is present. Folder names are used only when the file has no year or is generically named (`movie.mkv`), while obvious root names (`Movies`, `Films`, `Downloads`) are ignored. Any guessit failure falls back to the deterministic year/token parser instead of failing a scan.
- **Alternatives Considered:** Hand-written regex only (brittle across release conventions), trusting guessit's title verbatim (loses hyphenated/part titles), always preferring folder names (breaks flat libraries and multi-film folders).

## ADR 025: Metadata Providers and Caching

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Metadata is optional external data. A missing key, network outage or provider error must never fail a scan, and repeated scans must not hammer TMDB. NFO files are user intent and must win when present.
- **Decision:** `MetadataProvider` exposes `search`, `fetch_details`, `fetch_images` and returns normalized `MovieMetadata`/`ProviderImage` models. `LocalProvider` parses Kodi-style NFO and local sidecar images/subtitles; remote URLs in NFO images are ignored so an NFO cannot trigger arbitrary downloads. `TMDBProvider` supports a v3 key or v4 bearer token, paces requests, retries 429 once with `Retry-After`, maps 401/403 to `ProviderUnavailable`, and caches successful JSON responses in `provider_cache` with a TTL. Credentials and request URLs are never included in errors or logs. Matching will treat `ProviderError`/`ProviderUnavailable` as retryable and leave items pending; that policy lands with the matcher. TMDB attribution is in `docs/attribution.md` and `GET /api/v1/about`.
- **Alternatives Considered:** Calling TMDB on every scan (slow and rate-limited), caching only in memory (lost on worker restart), trusting NFO artwork URLs (SSRF risk), failing scans on provider errors (violates the Phase 2 acceptance criterion), fetching images inside the provider (couples network I/O to metadata mapping and complicates caching).

## ADR 026: Matching, Scoring and Retry Policy

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Catalog items must attach to metadata without hammering providers on every scan, while remaining resilient to missing keys, outages and ambiguous titles. Renames and rescans must not trigger redundant provider work.
- **Decision:** `MetadataMatcher` resolves due `pending`/`unmatched` items only. Local NFO always wins with zero remote calls. Otherwise it searches, ranks candidates with a weighted score (title 0.60, year 0.25, runtime 0.15) against a configurable threshold (default 0.80), fetches details for the top three and accepts the best. Provider failures (including a missing key) leave the item `pending` with `match_error` and an exponential retry (`base 6h`, capped `72h`); an ambiguous result becomes `unmatched` with a `24h` retry. Matched and not-yet-due items are never queried, so an unchanged rescan makes zero provider calls. A local NFO edit is an exception: the scanner checks sidecar mtimes against `matched_at` before matching and requeues items whose NFO changed (TV changes are attributed to the series), so local-first matching re-reads the file; unchanged rescans still make zero provider calls. The scanner accepts an optional matcher and merges match counters; unexpected matcher errors are logged and counted without failing the scan. Images are stored through an optional artwork callback so the image pipeline stays decoupled. Manual `POST /items/{id}/match` bypasses scoring and is audited; `GET /metadata/search` is admin-only and returns 502 on provider errors.
- **Alternatives Considered:** matching during the scan transaction (would hold SQLite while doing network I/O), always re-querying providers (violates the zero-provider-rescan criterion), treating every no-result as a hard failure (ambiguous titles are normal and should be retryable/manually fixable), coupling image download into the matcher (mixes concerns and blocks metadata on slow downloads).

## ADR 027: Artwork Caching and Variants

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Posters and backdrops arrive from TMDB as remote URLs and from NFOs as local files. Clients need small, modern images without re-downloading originals, and an NFO must not be able to make Senjya fetch arbitrary URLs.
- **Decision:** `ImagePipeline` is the matcher's artwork callback. It accepts `ProviderImage`s, copies local files or downloads remote ones into `data_dir/cache/images/originals/<item>/`, and records an `images` row with dimensions, BlurHash and the origin (`source_url` holds the URL or local path). Downloads are http(s)-only, restricted to `image_allowed_hosts` (default `image.tmdb.org`), capped by `image_max_download_bytes`, and never follow redirects. Duplicate origins are skipped per item, and a new primary image clears the previous primary of the same kind. Variants are rendered on demand into `variants/<image>/<width>w.<ext>` for WebP/JPEG/PNG at 16–4096 px, using a shared `ProcessPoolExecutor` (thread fallback if a process pool is unavailable) with atomic temp-file replacement; cached variants are reused. BlurHash and dimension inspection also run in the pool and are best effort, so a blurhash failure never fails a match.
- **Alternatives Considered:** storing originals next to media files (writes into user libraries and can fail on read-only mounts), downloading on every request (slow, rate-limited, offline-hostile), following redirects (SSRF pivot), rendering variants during the scan (delays scans and wastes work for sizes nobody requests), generating all sizes eagerly (storage and CPU waste).

## ADR 028: Scan Jobs, Scheduling and Watching

- **Date:** 2026-10-21
- **Status:** Accepted
- **Context:** Scans need to happen on demand, every six hours by default, and shortly after local files change, without duplicate work or unbounded job queues. The API and worker are separate processes, so scheduling and watching belong to the worker.
- **Decision:** Scans are durable `scan.library` jobs. The handler builds the matcher through the metadata factory, runs `LibraryScanner`, merges progress/cancellation with the job worker, and closes the matcher. A shared `enqueue_scan` helper allows at most one pending/running scan per library; manual `POST /libraries/{id}/scan` reuses an active job (202, `created=false`) and is audited. The scheduler runs in the worker and queues libraries whose `last_scan_at` is missing or older than `scan_interval_hours`; its tick is also idempotent. `watchfiles` watches existing movie roots with a 10-second debounce, groups each batch by the most specific root, and enqueues one targeted scan per library whose `targets` are the affected directories; irrelevant extensions and paths outside roots are ignored. Roots are refreshed periodically so newly added libraries are watched and unmounted roots stop producing scans. Watcher and scheduler failures are logged and retried rather than killing the worker.
- **Alternatives Considered:** scanning inside an API request (blocks HTTP and duplicates jobs), a separate scheduler process (more deployment surface for little benefit), per-file jobs (queue storms and repeated library loads), watching the filesystem from the API process (two watchers when scaled), treating every watcher event as a full scan (wasteful), following foreign keys/parents outside a library root (could scan unrelated data).

## ADR 029: Phase 2 Acceptance Fixtures and Real-Probe Measurement

- **Date:** 2026-10-24
- **Status:** Accepted
- **Context:** Two Phase 2 acceptance criteria make claims the existing tests could only approximate: "zero ffprobe calls" and "50 generated files under 30 seconds". The scanner tests inject scripted probes for speed, and section 3 of the plan specifies a shared `scripts/make_fixtures.py` that does not exist yet. Verifying with fakes would prove the reconciliation logic but not the claim, and building the shared generator now would be unplanned scope.
- **Decision:** Add `tests/integration/test_phase2_acceptance.py`, which encodes one real 1-second H.264 file with ffmpeg, copies it into 50 uniquely named library files, and scans with a thin `CountingProbe` wrapper around the production `probe_media` call. That makes the probe count a measured fact rather than an injected one, and the 30-second budget an assertion instead of an observation. The suite skips when ffmpeg/ffprobe are absent. In-test generation is the interim fixture strategy; `scripts/make_fixtures.py` remains owed and must be built when Phase 3/4 need richer media (multi-audio, subtitle, HDR variants). The new tests also close the "retried later" half of the provider-failure criterion by moving `next_match_at` into the past and proving a successful retry, which the existing tests only asserted as a future timestamp.
- **Alternatives Considered:** counting only through a fake probe (does not verify the real claim), downloading fixtures (violates the plan's no-downloaded-media rule and is flaky), making the benchmark a skipped-by-default slow test (would let the criterion rot), building `scripts/make_fixtures.py` during verification (mixes verification with new feature scope and delays the phase gate).

## ADR 030: Catalog Read API, Cursor Design and Artwork Authentication

- **Date:** 2026-10-24
- **Status:** Accepted
- **Context:** Phase 2 closes with a browse/detail/artwork API that later phases extend. It must paginate stably under concurrent scans, keep the 404-not-403 rule from ADR 015, feed `<img>` elements that cannot send headers, and not leak host paths.
- **Decision:** Listing uses keyset pagination over `(sort_key, id)`. The cursor is base64url JSON carrying the sort key, direction and item id; it is bound to the requested `sort`/`order` and rejected with 422 `invalid_cursor` otherwise, so a client cannot silently page a differently ordered result set. Allowed sorts are title (`sort_title`), added date, year and rating; null years and ratings are coalesced to sentinels (`±9999`, `±11.0`) so `NULL`s sort last in both directions and cursor comparisons stay total. Filters are genre (case-insensitive via `lower()`), year and watched state; `watched=false` includes items with no state row. Responses never expose `media_files.path`; files surface as ids plus container/bitrate/duration for Phase 3.
  Access control reuses `require_library_access` for the collection and a shared `user_can_access_library` helper for item and image lookups, all returning 404. A new `ViewerDep` resolves either a bearer token or a media token from `?token=`; only the image route uses it, so media tokens cannot reach JSON or management endpoints. Image variants reuse the Phase 2 pipeline (shared process pool) with `private, immutable` caching. Genres are sorted in responses so payloads are deterministic.
- **Alternatives Considered:** offset pagination (drifts when scans insert items and gets slower deep into a library), a cursor opaque server-side cache (state for a read-only API), exposing file paths (host layout disclosure and a path-traversal surface), accepting media tokens on every read endpoint (expands a narrow media credential into a general one), returning 403 for ungranted items (violates ADR 015 and reveals existence), unsorted genre lists (nondeterministic payloads and ETags).

## ADR 031: Direct Streaming, Range Semantics and Path Containment

- **Date:** 2026-10-24
- **Status:** Accepted
- **Context:** Direct play must support seeking in browser players, survive a slow disk or network mount without stalling the event loop, authenticate media elements that cannot send headers, and never serve a file outside a library root even if a database row is tampered with.
- **Decision:** `GET|HEAD /api/v1/stream/{file_id}` resolves the `media_file` row, re-checks item scope for media tokens, resolves library access, then resolves the file path and requires it to be inside one of the item's library roots (both sides `resolve(strict=True)`), so `..`/symlink escapes and forged rows return 404. Range parsing is a pure function with explicit semantics: a single `bytes` range only; unknown units, multiple ranges and syntactically invalid specs are ignored (full 200), while a valid range starting at or beyond EOF, or a zero-length suffix, returns 416 with `Content-Range: bytes */size`. Suffix ranges longer than the file and ends past EOF are clamped. Responses carry `Accept-Ranges`, `Content-Length`, `Content-Range`, `ETag` from the stored partial hash, `Last-Modified`, `nosniff` and private revalidation caching; `If-None-Match` yields 304 and a non-matching `If-Range` falls back to a full 200. Bodies stream in `stream_chunk_bytes` (512 KiB) chunks with seek/read/close in `asyncio.to_thread`, and HEAD returns headers only without opening the file.
- **Alternatives Considered:** `FileResponse` (Starlette does ranges but gives no control over ETag/containment or chunking and reports `stat`-based metadata), synchronous `open().read()` in the generator (blocks the loop on slow mounts), multipart/byteranges support (no browser player needs it; significant complexity), signing file ids (access is already enforced per request; ids are random UUIDv7 and scoped by library), trusting the stored path (a DB write could otherwise expose arbitrary files), `sendfile` (not available through ASGI portably).

## ADR 032: Playback State Writes and Auto-Watched Semantics

- **Date:** 2026-10-24
- **Status:** Accepted
- **Context:** Phase 3 must remember where each user stopped, let them correct the watched flag, favorite and rate items, and finish an item without the client guessing when the credits start. `UserItemState` already existed from Phase 2 (pulled forward for move detection), so this task defines behaviour rather than schema.
- **Decision:** All writes are per user and keyed by `(user_id, item_id)`: `POST /items/{id}/progress` stores a clamped `position_ms` plus `last_played_at`; `POST /items/{id}/watched` sets or clears `played`, and clearing also resets `position_ms` to 0 so a rewatch starts at the beginning; `POST /items/{id}/favorite` and `PUT /items/{id}/rating` set boolean/`1..10` values, with `null` clearing a rating. Every write returns the same `WatchStateResponse` shape used by item detail so clients can render state without a second request. Access follows the catalog rule: missing items and items in ungranted libraries return 404, and media tokens are not accepted on writes.
  Watched is derived by a pure function, not by the client: a positive position counts as watched when it reaches a chapter whose title matches credits/outro (earliest such chapter wins) or when it reaches `watched_threshold` (0.90) of a known duration. Positions are clamped to the duration and a position of 0 never auto-marks. Duration comes from the request's `duration_ms` when supplied, otherwise the catalog `runtime_seconds`, otherwise the longest probed file. Chapters come from the longest probed file that has any in `streams_json`. Auto-watch only ever sets `played`; it never clears it, so finishing a rewatch cannot un-finish an item.
  `play_count` increments when a `playing` report arrives after at least `playback_session_gap_seconds` (300) without any report; continuous checkpoints do not inflate it. Progress reports carry an optional `state` (`playing`/`paused`/`stopped`) and report `auto_watched`/`watched_reason` so the UI can acknowledge the transition.
- **Alternatives Considered:** client-decided watched flags (every client would need the same chapter and threshold logic), marking watched at 100% only (credits make that unreachable in practice), storing the last state string (a column whose only use was play-count debouncing), unmarking on a low progress report (breaks rewatches and late-arriving out-of-order reports), resetting position when marking watched (loses resume data for a rewatch), accepting media tokens on writes (turns a read credential into a mutation credential).

## ADR 033: Home Shelf Membership and Ordering

- **Date:** 2026-10-24
- **Status:** Accepted
- **Context:** The client needs three cheap home rows without duplicating catalog queries, and the shelves must obey the same per-user access rule as the browse API (ADR 015) without leaking the existence of other libraries.
- **Decision:** `GET /home/continue-watching` returns items with a state row for the caller where `played` is false, `position_ms > 0` and `last_played_at` is set, ordered by `last_played_at` descending. Finished items (including items auto-marked at the credits) and freshly opened items with no position are excluded, so the row only contains genuine resumables. `GET /home/recently-added` orders by `added_at` then id, both descending, and optionally scopes to `?library_id=`; an unknown or ungranted library returns 404 `library_not_found` through the same `require_library_access` helper as the catalog. `GET /home/favorites` joins the caller's favorite state rows and orders by `user_item_state.updated_at` descending, which is the closest available proxy for "recently favorited" (there is no dedicated favorite timestamp; any state write bumps it). `GET /home/continue-reading` returns books with a `book_progress` row for the caller where `completed` is false and `percentage > 0`, ordered by `book_progress.updated_at` descending, and reuses the catalog's `BookListItem` (including its `progress` block) so book cards match `/books`. Non-admin shelf queries are constrained to libraries with a `LibraryAccess` grant, including continue-watching, continue-reading and favorites rows, so revoking access removes an item from every shelf. All shelves accept `limit` (1–100, default 20), fetch one extra row to report `has_more`, and reuse `item_summary` and the caller's watch state so cards match the catalog payloads.
- **Alternatives Considered:** a dedicated favorite timestamp column (a migration for ordering only, when state `updated_at` already moves on favorite changes), filtering shelves client-side from the catalog (extra data and duplicated access logic), returning continue-watching for watched items with a position (fills the row with finished rewatches), including items with position 0 (cards that restart from the beginning look like resume failures), offset pagination on shelves (the client only needs the first screen; the catalog endpoint has keyset pagination for See All).

## ADR 034: Subtitle IDs, Live Discovery and WebVTT Conversion

- **Date:** 2026-10-24
- **Status:** Accepted
- **Context:** Browser players need WebVTT, but libraries contain SRT, ASS/SSA and occasional VTT sidecars whose names and presence can change without a rescan. Subtitle URLs are consumed by `<track>` elements, which cannot send an Authorization header, and ids must not become a path-traversal surface.
- **Decision:** Item detail lists sidecars discovered live next to each file (not the scanner's cached `sidecar_subtitles` column), exposing an opaque id, basename, format, language tag and URL. The id is base64url JSON `{"f": file_id, "n": basename}`; decoding rejects non-JSON, missing fields, absolute paths, separators and dotfiles. `GET /subtitles/{id}.vtt` resolves the file row, applies item scope for media tokens and the usual library-access rule, requires the registered video path to resolve inside its library roots, and then requires the requested basename to appear in a *fresh* `find_sidecar_subtitles` result. Deleting or replacing a sidecar therefore invalidates old URLs (404) instead of serving stale or renamed content. The sidecar path is containment-checked again before reading.
  Conversion is pure: SRT keeps cue text and indexes while normalizing timestamps to `HH:MM:SS.mmm`; VTT passes through when it already has a `WEBVTT` header; ASS/SSA parses the `Format:` field order (with SSA defaults when absent), ignores comments and malformed/backwards cues, strips `{...}` override blocks, expands `\N`/`\n`/`\h`, and HTML-escapes text. Styling, positioning and karaoke tags are intentionally dropped: the plan asks for playable WebVTT, not a renderer. Bytes are decoded as UTF-8 (BOM tolerated) with a Windows-1252 fallback. Files above `subtitle_max_bytes` (4 MiB) return 413. MicroDVD `.sub` is discovered by the scanner but not exposed because it is not text-timestamped and would need a different converter.
- **Alternatives Considered:** serving the cached `sidecar_subtitles` list (stale after a rename or new file until the next scan), an exposed host path or signed path (path traversal and host-layout disclosure), numeric subtitle table (schema for data that is already on disk and cheap to rediscover), ffmpeg conversion (process spawn per request and an ffmpeg dependency for a task that is pure text), passing ASS through unconverted (browsers do not play it), preserving ASS styles by mapping every tag (large surface for cosmetic parity), keeping `.sub` with a best-effort parser (frequently encoded in legacy code pages and not timestamp-compatible).

## ADR 035: Developer Test Player Delivery and Scope

- **Date:** 2026-10-24
- **Status:** Accepted
- **Context:** Phase 3 needs an end-to-end way to log in, list items, seek, switch subtitles and prove progress reporting without committing to a frontend stack that Phase 7 owns.
- **Decision:** `tools/testplayer/index.html` is a single static file with inline CSS and JavaScript, no build step and no dependencies. The application mounts it at `/testplayer/` only when `tools/testplayer/index.html` exists relative to the working directory or the source checkout, so an installed deployment without the directory simply has no route. The Docker image copies `tools/` so the container parity is the same. The page is labelled a throwaway developer tool, keeps the access token in memory only (no `localStorage`), logs every request outcome in a collapsible panel, logs in through `/auth/login`, lists the caller's libraries and their items, and plays the first non-missing file with a native `<video>` element. The page asks `/items/{id}/playback-info` for a decision and plays the tokenized direct-play URL it returns, using the same response for its subtitle tracks; that exercises the query-string authentication and the final Phase 4 branch shape real clients will use. Playback reports progress on a 5-second interval plus pause and ended events, resumes from the stored position, and exposes watched, favorite, rating and subtitle controls. Range seeking comes from the browser's native controls.
- **Alternatives Considered:** a separate JavaScript project with a bundler (scope and maintenance for a tool that is meant to be thrown away), `file://` use (the API is on another origin and browser CORS blocks it), embedding the HTML as a Python string (the plan asks for a real static file and it would be harder to edit), serving it from the installed `app` package (loses the documented `tools/testplayer` location), storing tokens in `localStorage` (a dev convenience that teaches the wrong pattern), hiding the route in production via a setting (the page contains no secrets and the directory check already keeps it out of stripped deployments).

## ADR 036: Playback-Info Request/Response Contract

- **Date:** 2026-10-24
- **Status:** Accepted
- **Context:** Phase 4 will add remuxing and transcoding, and clients should not need a breaking change when that happens. The decision engine also needs a full client capability profile, while Phase 3 can only serve the original file.
- **Decision:** `POST /items/{id}/playback-info` accepts an optional body with `file_id` and a `capabilities` object (preset name, containers, video codecs and profiles, audio codecs, max width/height/bitrate, subtitle formats, HDR and HLS-fMP4 support). The capability fields are validated but deliberately unused in Phase 3; they exist so Phase 4's decision engine can start consuming them without reshaping requests. The response always names a `mode` from a closed set that already includes the Phase 4 modes: `direct_play`, `remux_hls`, `transcode_hls`. `url` carries the direct stream URL, while `hls_url` and `session_id` are present but null until HLS exists, so clients can implement the final branch structure now. Every response also includes the selected `file` (id, container, duration, size), tokenized subtitle URLs, human-readable `reasons`, and the media token's `expires_at`.
  File selection is explicit: `file_id` must be a non-missing version of the requested item, otherwise 404; omitting it picks the first playable version by path so the choice is deterministic. The selected path is re-resolved against the library roots before any URL is minted, matching the stream route's containment rule. URLs are relative (like image URLs) and carry an item-scoped media token in `?token=`, so `<video>` and `<track>` can use them without headers. The route itself requires a bearer token: media tokens are for media elements, not for minting more URLs.
- **Note (2026-11-18):** the "deliberately unused in Phase 3" clause described the original implementation window only. ADR 055's pure decision engine now consumes the capability fields; ADR 068 further narrowed the request to snake_case body keys only. The `hls_fmp4` flag was removed because Senjya only emits fMP4 HLS, so it never gated anything. The closed `mode` enum, relative tokenized URLs and bearer-only route rule remain in force.
- **Alternatives Considered:** a Phase 3-only response and a breaking Phase 4 response (the task explicitly forbids it), a boolean `direct_play` plus separate fields for every later mode (ambiguous and duplicative; one enum is the decision), absolute URLs (the server does not know the public origin behind a proxy), returning the raw media token separately (two sources of truth for the same credential), accepting a media token on this route (a URL credential should not mint URLs), using the stored `sidecar_subtitles` cache (live discovery keeps subtitle URLs correct after a rename).

## ADR 037: TV Shows Data Model Hierarchy and MediaFile Linkage

- **Date:** 2026-10-26
- **Status:** Accepted
- **Context:** Phase 4 introduces TV shows with a hierarchy of Series, Seasons, and Episodes. Media files on disk may represent a single episode, multiple episodes (e.g. `S01E01E02`), or multiple versions of an episode (e.g. 1080p and 4K). User watch progress, artwork, and library access must integrate seamlessly with existing models.
- **Decision:** Model `Series`, `Season`, and `Episode` as type-specific extensions attached 1-to-1 to generic `MediaItem` rows (`type in ('series', 'season', 'episode')`). `Series` owns `seasons` and `episodes`. `Season` references `series.item_id` with a uniqueness constraint on `(series_id, season_number)`. `Episode` references `series.item_id`, optional `season.item_id` (allowing unmatched/special episodes without a defined season), and links to `media_files.id` via nullable `file_id` (foreign key with `ondelete='SET NULL'`). Single-episode files store `media_files.item_id = episode.item_id`; multi-episode files store `media_files.item_id = first_episode.item_id` (ensuring library containment and streaming continue to work), while all constituent episode rows reference the shared file via `file_id`.
- **Alternatives Considered:** Separate standalone tables not inheriting from `MediaItem` (loses unified watch progress, FTS indexing, and library access rules), a dedicated many-to-many join table for episode files (unnecessary complexity since direct foreign key on episode covers multi-episode files and `media_files.item_id` covers multiple versions).

## ADR 038: TV Episode Parsing Rules and Folder Hints

- **Date:** 2026-10-26
- **Status:** Accepted
- **Context:** TV episodes follow varied release naming conventions: standard `S01E01`, multi-episode `S01E01E02` / `1x01-02`, specials `S00E01` / `SP01` / `Specials/`, date-based daily shows `YYYY-MM-DD` / `YYYY.MM.DD`, and anime absolute numbering.
- **Decision:** `parse_episode_path` pairs `guessit` with targeted regexes and directory hierarchy hints. When an episode resides inside a series directory, the series directory establishes `series_title` and `series_year`. If guessit misassigns an episode title as the show title (e.g. `Fringe/1x04 - The Arrival.mkv`), the folder sets `series_title` and the filename token becomes `episode_title`. Multi-episode patterns yield sorted tuples of episode numbers. Daily shows extract ISO `YYYY-MM-DD` dates and clear year-as-season confusion. Specials detect season 0, `Specials` folders, and `SP(\d+)` markers. Anime releases without season indicators preserve `absolute_number`.
- **Alternatives Considered:** Relying on guessit alone without folder context (fails on generic filenames like `S01E01.mkv` and confuses episode titles with show titles), separate parsers per format (complex routing before reading filename tokens).
## ADR 039: TMDB TV Metadata Mapping and Episode Groups Policy

- **Date:** 2026-10-26
- **Status:** Accepted
- **Context:** TV shows on TMDB require fetching series, season, and episode details, stills, cast/crew credits, and artwork. TMDB also offers alternative "episode groups" (e.g. production order, DVD order, absolute numbering). We need to determine how TMDB TV metadata is fetched, structured, and cached, and decide on the handling of TMDB episode groups.
- **Decision:** Extend `MetadataProvider` with `search_tv`, `fetch_tv_details`, `fetch_tv_season`, `fetch_tv_episode`, and `fetch_tv_images`, returning typed `SeriesMetadata`, `SeasonMetadata`, and `EpisodeMetadata`. In `TMDBProvider`, query TMDB endpoints (`/search/tv`, `/tv/{id}`, `/tv/{id}/season/{s}`, `/tv/{id}/season/{s}/episode/{e}`, `/tv/{id}/images`) with caching in `provider_cache` using structured keys (`tv:{id}`, `tv:{id}:season:{s}`, etc.). Season 0 is preserved for specials. Season calls eagerly parse constituent episode lists including stills, runtime, and credits, reducing subsequent network lookups.
  Per the implementation plan instructions, TMDB episode groups are skipped for the initial build. Standard aired order (season + episode number) aligns with the vast majority of media server libraries (Kodi, Jellyfin, Plex conventions). Supporting episode groups requires complex user selection UI and disambiguation, which can be evaluated in future iterations if user demand arises.
- **Alternatives Considered:** Supporting episode group selection in the initial build (adds substantial complexity and configuration surface before the core TV scanner/library experience is stable), making separate network calls for every single episode detail (excessive TMDB API rate-limiting; fetching full seasons eagerly is significantly more efficient).

## ADR 040: TV Series Scanner, Cascade Reconciliation and Manual Rematch

- **Date:** 2026-10-26
- **Status:** Accepted
- **Context:** When scanning a TV library, media files represent episodes belonging to seasons of a series. Reconciliations must handle new episodes, multi-episode files, deleted episodes, removed seasons, removed series, specials, date-based episodes, and series manual re-matches without orphaning rows or breaking user watch states.
- **Decision:**
  - Group files in TV libraries by series directory. Create or update `Series` items under the library.
  - Parse episode paths using `parse_episode_path` and probe media files with `ffprobe`.
  - For each parsed episode, create or update `Season` and `Episode` items. For multi-episode files (e.g. `S01E01E02`), create an `Episode` item for each episode number in the file, both pointing `Episode.file_id` to the single `MediaFile.id`, and pointing `MediaFile.item_id` to the primary (first) episode item to preserve library containment and direct streaming.
  - Unknown/unmatched episodes (e.g. unrecognizable filenames) create an episode item with `match_state="unmatched"`, `season_id=None`, `season_number=None`, `episode_number=None`.
  - Cascade orphan cleanup: when episode files are removed, delete their `Episode` and `MediaItem` records. If a `Season` has no remaining active episodes, delete the season. If a `Series` has no remaining active seasons or episodes, delete the series.
  - Series matching (`match_pending`): match series to TMDB TV entries, fetch series details and all season details eagerly, and map episodes by `(season_number, episode_number)` or `air_date`.
  - Manual series re-match (`manual_match`): update the series metadata, then match and update existing constituent episode items in-place where episode numbers still exist, preserving all `user_item_states` (playback position, watched flag, favorites) tied to those episode items.
- **Alternatives Considered:**
  - Deleting all episodes and re-creating them on series re-match (destroys watch state and progress for users).
  - Leaving empty seasons or empty series when all files are deleted (leaves ghost entries in the library).

## ADR 041: TV Shows API Endpoints, Next-Up Progression, and Shelf Integration

- **Date:** 2026-10-26
- **Status:** Accepted
- **Context:** TV show browsing requires hierarchy navigation (Series -> Seasons -> Episodes), a deterministic "Next Up" algorithm capable of handling season boundaries, skips, out-of-order watching, and re-watches, merged continue watching with movies, and batch watch-state marking (seasons and series).
- **Decision:**
  - Expose `GET /series/{id}`, `GET /series/{id}/seasons`, `GET /seasons/{id}`, `GET /seasons/{id}/episodes`, and `GET /episodes/{id}`. Top-level `GET /libraries/{id}/items` returns series when `library.type == "tv"`.
  - Next-Up calculation (`select_next_up_episode`): prioritizes regular seasons (season 1+) over specials (season 0) unless only specials exist. For unplayed series, returns S01E01. For active series, finds the last watched episode by most recent `last_played_at` (or `updated_at`), then selects the first unwatched episode after it in canonical `(season_number, episode_number)` order. If later episodes were watched ahead leaving earlier episodes skipped, it falls back to the earliest unwatched episode in the series once trailing episodes are watched.
  - Surface `GET /shows/next-up` for active series on home feeds and `GET /series/{id}/next-up` for show detail pages.
  - Merge movies and in-progress episodes in `GET /home/continue-watching` by `last_played_at.desc()`.
  - `POST /seasons/{id}/watched` and `POST /series/{id}/watched` cascade watched status to all constituent episodes and update parent season/series records.
- **Alternatives Considered:**
  - Using simple highest episode number for next up (fails when users re-watch earlier episodes or skip ahead).
  - Separate next-up shelves for movies vs TV (unifies the home feed experience and matches standard media server client expectations).

## ADR 042: Local TV Metadata Discovery via tvshow.nfo and episode.nfo

- **Date:** 2026-10-26
- **Status:** Accepted
- **Context:** Kodi and Emby/Jellyfin libraries frequently supply local metadata via `tvshow.nfo` in the series directory, `<episodename>.nfo` alongside video files, and sidecar images (`poster.jpg`, `fanart.jpg`, `seasonXX.jpg`, `<episodename>-thumb.jpg`). When local metadata is present, scanners should be capable of 100% offline matching without external TMDB API requests.
- **Decision:**
  - Extend `LocalProvider` with `find_series(series_dir)` and `find_episode(episode_file_path)`.
  - Parse `<tvshow>` Kodi XML: title, year, premiered, plot, status, studio, rating, genres, external IDs (`tmdb`, `tvdb`, `imdb`), actors, and series-level posters/backdrops.
  - Discover season-level posters (`season01.jpg`, `season-specials.jpg`, etc.) via `find_season_poster`.
  - Parse `<episodedetails>` Kodi XML: title, season, episode, aired date, plot, runtime, rating, actors, directors, writers, and episode stills (`<base>-thumb.jpg`, `<base>-still.jpg`, `<base>.jpg`).
  - Integrate `LocalProvider` into `SeriesMatcher`: check for local series NFO before online TMDB lookups. If found, yield a match candidate with confidence 1.0. During episode metadata application, check for episode NFOs to populate episode plots, titles, ratings, and credits.
- **Alternatives Considered:**
  - Always requiring online TMDB lookups even when NFO exists (fails for offline environments, home movies, and airings not cataloged on TMDB).
  - Separate NFO parser classes for series vs episodes (keeping them on `LocalProvider` unifies local file-based metadata handling alongside existing movie NFO support).

## ADR 043: Music Catalog and Playlist Models

- **Date:** 2026-10-26
- **Status:** Accepted
- **Context:** Phase 5 introduces music support: artists, albums, tracks, and user playlists. We need a normalized schema that integrates with the generic `MediaItem` catalog, supports multi-disc albums, compilations ("Various Artists"), track vs album artists, ReplayGain tags, MusicBrainz identifiers, file streaming links, and ordered playlists.
- **Decision:**
  - Model `Artist`, `Album`, and `Track` as type-specific extension tables 1-to-1 attached to `MediaItem` (`type in ('artist', 'album', 'track')`).
  - `Artist` stores optional `musicbrainz_id`, `sort_name`, `country`, and `disambiguation`.
  - `Album` references `artists.item_id` (cascading on delete), with optional `album_artist` text (supporting Various Artists and compilations), `musicbrainz_id` (release MBID), `musicbrainz_release_group_id`, `release_date`, `total_discs`, and `total_tracks`.
  - `Track` references `albums.item_id` (cascading on delete), `artists.item_id` (`ondelete="SET NULL"` for guest/track artists), and `media_files.id` (`ondelete="SET NULL"`). It stores `disc_number` (default 1), `track_number`, `duration_seconds`, `bitrate`, `sample_rate`, `channels`, ReplayGain fields (`replaygain_track_gain`, `replaygain_track_peak`, `replaygain_album_gain`, `replaygain_album_peak`), and MusicBrainz recording/track/artist/album IDs.
  - Model `Playlist` owned by `User` (`ondelete="CASCADE"`) with name, description, and timestamps.
  - Model `PlaylistItem` linking `Playlist` to `MediaItem` with a unique ordering position constraint `(playlist_id, position)` and cascade on deletion of playlist or item.
  - Set `lazy="joined"` on 1-to-1 extension relations (`Artist.item`, `Album.item`, `Track.item`, `PlaylistItem.item`, `Playlist.user`) to ensure async attribute accesses resolve eagerly without MissingGreenlet exceptions.
- **Alternatives Considered:**
  - Standalone tables detached from `MediaItem` (would prevent reusing `UserItemState` for music track watch/play progress, favorites, and FTS5 search).
  - Storing playlists as a JSON array of item IDs on `User` (unsuitable for large playlists, ordering queries, and relational integrity with cascade deletes).

## ADR 044: Mutagen Tag Reading and Music Scanner Integration

- **Date:** 2026-10-26
- **Status:** Accepted
- **Context:** Music catalog scanning requires reading technical stream properties (duration, bitrate, sample rate, channels, container), metadata tags (title, artist, album, album artist, track/disc numbers, year, genre, ReplayGain, MusicBrainz identifiers), and embedded artwork without spawning external processes (like ffprobe) on every file, ensuring it easily achieves the performance budget (< 2 minutes for 5,000 tracks).
- **Decision:**
  - Use `mutagen` for in-process audio metadata extraction supporting MP3 (ID3v2/ID3v1), FLAC/Ogg (Vorbis comment), MP4/M4A (`covr`, iTunes tags), and APEv2.
  - Bypass external `ffprobe` in `LibraryScanner` when `library.type == "music"`, taking technical properties directly from mutagen in microseconds.
  - Implement robust path and directory structure fallback heuristics in `apply_path_fallbacks`: parsing filenames matching track patterns (`{track} - {title}`, `{track} - {artist} - {title}`, `{disc}-{track} - {title}`), multi-disc directories (`CD 1`, `Disc 2`), compilation directories (`Various Artists`, `Compilations`), and album folders with optional release years (`Album Title (YYYY)`).
  - Extract embedded front cover art (ID3 APIC type 3, Vorbis PICTURE, MP4 covr) directly into the image pipeline using a new `ProviderImage.data: bytes` attribute, supplemented by local sidecar artwork discovery (`cover.jpg`, `folder.png`, etc.).
  - Implement cascade orphan cleanup in `LibraryScanner` for music libraries: when tracks are removed or expired, empty albums and artists are automatically cleaned up.
- **Alternatives Considered:**
  - Using `ffprobe` for audio metadata (too slow: spawns 5,000 subprocesses, which would fail the 2-minute scan budget).
  - Discarding embedded cover art in favor of online metadata lookups only (fails for unreleased, private, offline, or compilation albums).

## ADR 045: MusicBrainz and Cover Art Archive Metadata Enrichment

- **Date:** 2026-10-26
- **Status:** Accepted
- **Context:** Music catalog items benefit from rich metadata (artist biography, country, disambiguation, genres, release date, label, release group MBID) and remote album artwork from Cover Art Archive. MusicBrainz mandates strict compliance with rate limiting (max 1 req/sec) and identification with a descriptive User-Agent header. Enrichment must be non-blocking and degrade gracefully when MusicBrainz is offline, rate-limited, or disabled.
- **Decision:**
  - Implement `MusicBrainzProvider` implementing `MetadataProvider` with artist lookups/search and release lookups/search.
  - Enforce strict 1 req/sec pacing with `asyncio.Lock` and elapsed monotonic clock timing.
  - Send structured `User-Agent: SenjyaMediaServer/1.0.0 ( https://github.com/syfq91/senjya )` on all HTTP requests.
  - Cache responses in `provider_cache` using namespace prefixes `mb:artist:`, `mb:release:`, `mb:artist_search:`, `mb:release_search:`.
  - Wire Cover Art Archive (`https://coverartarchive.org/release/{mbid}/front`) into `AlbumMetadata.images` as fallback artwork when embedded cover art is absent.
  - Update `ImagePipeline` to allow `coverartarchive.org` and `archive.org` hosts, supporting subdomain redirects (e.g. `iaXXXXXX.us.archive.org`).
  - Implement local `artist.jpg` / `artist.png` discovery in `walker.py` and `MetadataMatcher._match_artist`.
  - Integrate music matching into `MetadataMatcher`: `match_pending` processes `artist` and `album` items, enriching database fields and genres non-blockingly. On network failure or missing records, items gracefully remain intact with their embedded tag metadata.
- **Alternatives Considered:**
  - Blocking scanner execution to wait for MusicBrainz (would violate the 2-minute scan budget for 5,000 tracks).
  - Fetching artwork from unverified search engine scrapers (Cover Art Archive is the official, permanent, licensed archive for MusicBrainz releases).

## ADR 046: Native Music and Playlist API Architecture

- **Date:** 2026-10-26
- **Status:** Accepted
- **Context:** Clients require fast, ergonomic, and secure endpoints for browsing artists, albums, tracks, disc-grouped tracklists, shelves (random, recently-added, most-played), cross-entity music search, and full user-isolated playlist lifecycle management (create, read, reorder, delete items, update metadata).
- **Decision:**
  - Implement native REST endpoints in `app/api/v1/music.py`:
    - `GET /artists`: pagination, sort by name or added, filtering, and aggregated album/track counts.
    - `GET /artists/{id}`: artist detail with sorted discography and top tracks.
    - `GET /albums`: filter by artist, genre, or title query, with track counts and duration totals.
    - `GET /albums/{id}`: disc-grouped tracklists (`discs: [{disc_number, tracks: [...]}]`).
    - `GET /tracks`: track list with album/artist filters.
    - `GET /tracks/{id}`: track technical details (bitrate, sample rate, channels, container, ReplayGain tags, stream URL).
    - `GET /music/random`: randomized album and track suggestions with customizable `albums_limit` and `tracks_limit`.
    - `GET /music/recently-added`: recently ingested albums with full summaries.
    - `GET /music/most-played`: ranked albums and tracks based on `UserItemState.play_count`.
    - `GET /music/search`: search matching artists, albums, and tracks across titles and artist names.
    - Playlist CRUD: `POST /playlists`, `GET /playlists`, `GET /playlists/{id}`, `PATCH /playlists/{id}`, `DELETE /playlists/{id}`, `POST /playlists/{id}/items`, `DELETE /playlists/{id}/items/{item_id}`, `PUT /playlists/{id}/items/reorder`.
  - Use a two-phase negative temporary index update for playlist item reordering and compacting to satisfy SQLite's immediate evaluation of the `UNIQUE(playlist_id, position)` constraint.
  - Enforce user isolation and library permission boundaries across all music and playlist endpoints; non-accessible tracks cannot be added to playlists or viewed by ungranted users.
- **Alternatives Considered:**
  - Flat un-grouped tracklists on album detail (inferior UX for multi-disc boxsets and soundtracks).
  - Deferring unique position constraint checks via SQLite pragmas (not supported in SQLite standard tables without schema rebuilds; two-phase negative updates are safe and idiomatic).

## ADR 047: Direct Audio Streaming and Gapless-Friendly Range Support

- **Date:** 2026-10-26
- **Status:** Accepted
- **Context:** Music streaming clients demand gapless audio playback, quick track scrubbing, byte-accurate resume, low-latency streaming without re-encoding, and flexible authorization (HTTP Bearer headers as well as query string `?token=` for standard HTML5 `<audio>` elements).
- **Decision:**
  - Route audio streaming through `/api/v1/stream/audio/{track_id}` (and underlying `/api/v1/stream/{file_id}`) with:
    - Accurate `Content-Length`, `Accept-Ranges: bytes`, and media content types (`audio/flac`, `audio/mpeg`, `audio/mp4`, `audio/ogg`, `audio/wav`).
    - Standard HTTP 206 Partial Content range requests (`start-end`, `start-`, `-suffix`), and HTTP 416 for unsatisfiable ranges (`Range: bytes=X-` where `X >= size`).
    - HTTP 304 Not Modified responses for conditional GETs with matching `If-None-Match` ETags.
    - HEAD requests returning exact technical headers without opening the file reader stream.
    - Authentication support via both `Authorization: Bearer <jwt>` and item-scoped media tokens in `?token=<media_token>`, validating track ownership and user library access permissions.
- **Alternatives Considered:**
  - Transcoding all audio files to HLS audio streams (unnecessary overhead and loss of gapless fidelity for natively supported audio formats like FLAC, MP3, AAC, and Opus).
  - Serving audio files with standard monolithic static file handlers (lacks library root boundary validation, token revocation, and item-scoped permission enforcement).

## ADR 048: Music Play Tracking and ListenBrainz Scrobbling

- **Date:** 2026-10-26
- **Status:** Accepted
- **Context:** Music play tracking requires tracking progress checkpoints, updating play counts, last played timestamps, favorites, and ratings for tracks, albums, and artists, as well as submitting scrobbles to ListenBrainz without delaying playback responses or losing scrobbles during network interruptions.
- **Decision:**
  - Integrate music progress into `POST /api/v1/items/{item_id}/progress`:
    - Automatically marks tracks as watched and increments `play_count` once playback reaches `settings.watched_threshold` (e.g. 90%).
    - Updates parent album and artist `last_played_at` timestamps on active listening sessions.
    - Automatically marks the parent album watched and increments its `play_count` when all tracks on the album have been played.
  - Implement album-wide watched status toggling via `POST /api/v1/items/{item_id}/watched`, which cascades watched status to all child tracks.
  - Support per-user ListenBrainz scrobbling:
    - Add `listenbrainz_token` to `User` table (migration `0006_listenbrainz`).
    - Provide user configuration endpoints: `GET /api/v1/users/me/listenbrainz`, `PUT /api/v1/users/me/listenbrainz`, `DELETE /api/v1/users/me/listenbrainz`.
    - When a track reaches the completion threshold, enqueue a durable `scrobble.listenbrainz` background job with `user_id`, `track_id`, and `listened_at`.
    - `scrobble_listenbrainz_job` builds full metadata (track, artist, album, MusicBrainz recording/release/artist MBIDs) and posts to `https://api.listenbrainz.org/1/submit-listens`. Retries transient errors (HTTP 429, 5xx, timeouts) with exponential backoff up to `max_attempts=3`.
- **Alternatives Considered:**
  - Synchronous HTTP call to ListenBrainz during playback progress request (would stall client UI on network latency or API downtime).
  - Storing third-party tokens in unencrypted local client storage only (fails headless or multi-client listening where the server manages scrobbles).

## ADR 049: Book Catalog and Reading Progress Data Model

- **Date:** 2026-10-27
- **Status:** Accepted
- **Context:** Phase 6 requires cataloguing written works (ebooks and comics) with support for authors, series, multiple file formats per book (EPUB, PDF, CBZ, CBR, MOBI, AZW3), and cross-device reading progress tracking.
- **Decision:**
  - Create `Author` and `BookSeries` tables with UUIDv7 primary keys and search indexes on names and sort names.
  - Create `Book` table keyed by `item_id` referencing `media_items.id` (cascade delete), with nullable foreign keys to `authors.id` and `book_series.id` (`ondelete="SET NULL"`), series index, ISBN, publisher, publication date, page count, and language.
  - Multiple file formats for a single book attach as `MediaFile` rows associated with the `MediaItem`, distinguished by their `container` attribute (`epub`, `pdf`, `cbz`, `cbr`, `mobi`, `azw3`).
  - Implement `BookProgress` table keyed by composite `(user_id, book_id)` referencing `users.id` and `media_items.id`, storing `locator` (CFI string for EPUB, page index for PDF/comic), `percentage` (bounded between 0.0 and 100.0), `device_name`, `completed`, and UTC timestamp `updated_at` with last-write-wins semantics.
- **Alternatives Considered:**
  - Storing reading progress in `user_item_state` position_ms (incompatible with string locators like EPUB CFIs).
  - Creating a separate item for every format file of the same title (fragments book metadata and prevents unified progress sync across formats).

## ADR 050: In-Process Book Readers and PDF Cover Extraction Licensing

- **Date:** 2026-10-27
- **Status:** Accepted
- **Context:** Phase 6 requires reading embedded metadata and cover images from EPUB, CBZ, CBR, and PDF book files in-process. For PDF first-page cover rendering, the plan suggests `pdfium` or `pymupdf` and requires recording the licensing choice in `decisions.md`.
- **Decision:**
  - EPUB: Parse metadata and Calibre series tags directly from `META-INF/container.xml` and the OPF package via standard library `zipfile` and `xml.etree.ElementTree`. Extract cover images referenced by `<meta name="cover">` or `<item properties="cover-image">`.
  - CBZ: Parse `ComicInfo.xml` and sort image entries using natural alphanumeric ordering (`1`, `2`, `10`), treating the first image as the cover.
  - PDF: Extract metadata and page count using `pypdf` (BSD-3-Clause). Render page 0 as a JPEG cover image using `pypdfium2` (Apache-2.0 / BSD-3-Clause). We explicitly select `pypdfium2` over `pymupdf` because PyMuPDF is licensed under AGPL-3.0 (with commercial licensing options), which imposes copyleft obligations that conflict with Senjya's permissive MIT open-source license.
  - CBR: Attempt reading via `rarfile` when available, falling back gracefully to path-based metadata when unrar tooling is not installed.
- **Alternatives Considered:**
  - PyMuPDF / `fitz` (rejected due to AGPL-3.0 copyleft license).
  - External command-line `pdftoppm` via subprocess (requires external system package dependencies not guaranteed in minimal environments).

## ADR 051: Open Library and Google Books Metadata Providers

- **Date:** 2026-10-27
- **Status:** Accepted
- **Context:** Books require external metadata enrichment from public APIs when embedded metadata or local OPF sidecars do not supply full author, series, ISBN, or overview details.
- **Decision:**
  - Implement `OpenLibraryProvider` using Open Library Search API (`/search.json`) and Works/Editions APIs (`/works/{id}.json`) with cover downloads via `covers.openlibrary.org`. Rate limit to 1 req/sec in production.
  - Implement `GoogleBooksProvider` using the Google Books Volumes API (`/books/v1/volumes`) with thumbnail downloads via `books.google.com`. Rate limit to 1 req/sec.
  - Precedence in matcher: Local sidecar OPF/cover > Open Library > Google Books fallback.
  - Configurable allowed image hostnames added to settings (`covers.openlibrary.org`, `books.google.com`) with SSRF validation.

## ADR 053: VAAPI Capability Probe and Hardware Encoder Verification

- **Date:** 2026-10-27
- **Status:** Accepted
- **Context:** Hardware acceleration varies by GPU generation and driver capabilities. Rather than assuming capabilities based solely on device presence or driver strings, Phase 7 requires querying `vainfo` profile and entrypoints, testing real 1-second encodes per codec with ffmpeg, and safely falling back to CPU mode.
- **Decision:**
  - `parse_vainfo_output` extracts `VAEntrypointVLD` for decoding and `VAEntrypointEncSlice` / `VAEntrypointEncSliceLP` for encoding across H.264, HEVC, AV1, VP9, MPEG2, and VC1.
  - Run a 1-second test encode (`lavfi testsrc` -> `format=nv12,hwupload` -> `<codec>_vaapi` -> `null`) for each reported hardware encoder. Only encoders that exit 0 within timeout are marked `test_encode_ok=True`.
  - Cache results in `ServerTranscodeCapabilities` singleton with asynchronous thread-safe lock.
  - Provide `SENJYA_TRANSCODE_FORCE_SOFTWARE` setting allowing operators to disable hardware transcoding explicitly.
  - Expose `GET /api/v1/admin/transcoding/capabilities` for administrative inspection.
- **Alternatives Considered:**
  - Running test encodes on every playback request (would introduce unacceptable startup latency).
  - Trusting vainfo strings without executing actual test encodes (fails if driver crashes or permissions lack render access).

## ADR 054: Client Capability Profiles and Preset Resolution

- **Date:** 2026-10-27
- **Status:** Accepted
- **Context:** Playback decisions must align server output with client device capabilities. Rather than requiring clients to provide extensive codec, profile, and container specifications on every request, Senjya provides standard presets with optional parameter overrides.
- **Decision:**
  - Define built-in presets: `chrome` (H.264, VP9, AV1, VTT, WebM, MP4, HLS fMP4), `firefox` (H.264, VP9, AV1, VTT, WebM, MP4, HLS fMP4), `safari` (H.264, HEVC, Main 10, VTT, MP4, HLS fMP4, HDR), `android_tv` (H.264, HEVC, VP9, AC3, EAC3, DTS, SRT, VTT, MKV, MP4, HLS fMP4), and `unknown` (conservative MP4, H.264 baseline/main/high, AAC, 1080p, 4 Mbps limit).
  - Clients can specify `preset="chrome"` and selectively override specific constraints (e.g. `max_bitrate=8_000_000` or `max_width=1920`).
  - Helper methods on `ClientCapabilities` (`supports_container`, `supports_video_codec`, `supports_audio_codec`, `supports_subtitle`) handle container and codec aliases (e.g., `avc1` -> `h264`, `hev1`/`hvc1` -> `hevc`, `ec-3` -> `eac3`, `mov`/`m4v` -> `mp4`).
- **Alternatives Considered:**
  - Requiring clients to submit full raw capability strings every request without presets (burdensome and error-prone for web and lightweight clients).

## ADR 055: Pure-Function Playback Decision Engine and Transcode Matrix

- **Date:** 2026-10-27
- **Status:** Accepted
- **Context:** Deciding whether to direct play, remux to HLS, or transcode to HLS involves many intersecting dimensions: media containers, video codecs/profiles, resolution constraints, bitrate caps, HDR color transfers, audio formats and layouts, subtitle types (text vs bitmap), client device profiles, user permissions, and server hardware acceleration capabilities.
- **Decision:**
  - Implement `evaluate_playback_plan` as a pure, side-effect-free function returning a typed `TranscodePlan`.
  - Modes:
    - `direct_play`: All streams and container natively supported, bitrate within client/user limits, no bitmap subtitle burn-in.
    - `remux_hls`: Video codec compatible with client, but container unsupported (e.g. MKV on Chrome) or audio codec requires transcode (e.g. DTS -> AAC) without touching video.
    - `transcode_hls`: Video codec unsupported, resolution downscale required, bitrate clamped, HDR to SDR tonemapping required, or bitmap/styled subtitle (PGS, VOBSUB, ASS) burn-in requested.
  - Video dimensions: Preserves source aspect ratio while enforcing client `max_width`/`max_height` and snapping both dimensions to even integers (required for H.264/NV12/YUV420p).
  - Hardware selection: Uses VAAPI (`h264_vaapi`) only when hardware is available, forced software is off, the GPU can decode the source video codec, and any required tonemapping is supported; otherwise falls back gracefully to software (`libx264`).
  - Unit tested with a comprehensive 48-case table-driven matrix.
- **Alternatives Considered:**
  - Embedding decision logic directly into HTTP route handlers (untestable in isolation and prone to edge-case bugs).

## ADR 056: Deterministic FFmpeg Command Builder and Pipeline Snapshots

- **Date:** 2026-10-27
- **Status:** Accepted
- **Context:** Transcoding pipelines require complex combinations of hardware acceleration, fast container seeking, filter graphs, subtitle overlays, rate control, and HLS fMP4 segmenting. Constructing command lines across multiple layers introduces risk of argument injection, incorrect filter ordering, or inconsistent flag usage.
- **Decision:**
  - Implement `build_ffmpeg_hls_command` as a pure function generating structured argument lists with no shell string interpolation.
  - Seeking: Places `-ss <start_offset>` prior to `-i` to achieve fast keyframe/container seeking rather than slow frame decoding.
  - VAAPI pipeline: Uses `-hwaccel vaapi -hwaccel_output_format vaapi -vaapi_device <dev>` and `scale_vaapi=format=nv12`, with hardware tonemapping (`tonemap_vaapi`) when needed.
  - Subtitle burn-in with VAAPI: Uses an explicit software overlay filter bridge (`hwdownload,format=nv12,subtitles='...':si=...,hwupload,scale_vaapi=format=nv12`) enabling hardware encoding while rendering complex bitmap and ASS subtitles.
  - Software pipeline: Uses `scale` + optional `tonemap=mobius` + `format=yuv420p` with `libx264` (`preset=veryfast`, `crf=23`).
  - HLS packaging: Configures `-f hls -hls_segment_type fmp4 -hls_time 4 -hls_playlist_type event -hls_fmp4_init_filename init.mp4` for modern fragmented MP4 delivery.
  - Snapshot test coverage verifies exact argument sequences for all pipelines.
- **Alternatives Considered:**
  - Using third-party python ffmpeg wrapper libraries (unnecessary dependencies; often hide crucial VAAPI flags).

## ADR 057: Transcode Session Manager, Concurrency Caps, and Hardware Crash Fallback

- **Date:** 2026-10-27
- **Status:** Accepted
- **Context:** Transcoding creates active system load (CPU, GPU, memory, and disk I/O in `/transcode`). Without strict session lifecycle supervision, runaway or dead client tabs cause resource exhaustion, orphaned subprocesses, and disk exhaustion. Additionally, hardware driver crashes should not abort user playback.
- **Decision:**
  - Implement `SessionManager` managing `TranscodeSession` subprocesses:
    - Dedicated session directory `<transcode_dir>/<session_id>` storing fMP4 segments and playlists.
    - Global concurrency limits: separate caps for hardware sessions (`transcode_max_hw_sessions=2`) and software sessions (`transcode_max_sw_sessions=2`). Exceeding caps immediately returns `HTTP 503` with a `Retry-After: 5` header via `TranscodeCapacityExceededError`.
    - Real-time stderr parsing: captures `frame`, `fps`, and `speed` progress metrics and stores the last 200 stderr lines in a ring buffer for administrative diagnostics.
    - Automatic hardware-to-software fallback: if a VAAPI hardware process exits with a non-zero code mid-stream, the supervisor automatically switches `hwaccel="none"` and restarts ffmpeg with `libx264` software encoding without dropping the session.
    - Idle reaper background loop: reaps sessions exceeding `transcode_idle_timeout_seconds` (default 60s) without client activity.
    - Startup sweep: purges abandoned session directories on server boot.
    - User revocation cascade: disabling an account or revoking credentials immediately terminates all active transcode sessions belonging to that user.
- **Alternatives Considered:**
  - Relying on external process managers (introduces unneeded process complexity outside python's native asyncio supervision).

## ADR 058: HLS fMP4 Delivery and Token Propagation

- **Date:** 2026-10-27
- **Status:** Accepted
- **Context:** Delivering video via HTTP Live Streaming (HLS) fragmented MP4 requires serving playlists (`master.m3u8`, `media.m3u8`), initialization segments (`init.mp4`), and media data fragments (`seg_N.m4s`). Video tags and players like `hls.js` cannot pass `Authorization: Bearer` headers for subsequent playlist and segment downloads. Furthermore, client playback fails if playlists are requested before the first segment is written to disk.
- **Decision:**
  - `GET /api/v1/hls/{session_id}/master.m3u8` delays responding (`wait_for_first_segment`) until both `init.mp4` and `media.m3u8` exist on disk (bounded by `settings.transcode_first_segment_timeout_seconds`), eliminating initial 404 segment races.
  - Media token propagation: when authenticated via `?token=<media_token>`, the server rewrites relative segment references inside `master.m3u8` and `media.m3u8` (e.g., `#EXT-X-MAP:URI="init.mp4?token=..."` and `seg_000.m4s?token=...`), ensuring all child segment requests remain authenticated without extra client configuration.
  - Strict segment filename validation (`^seg_\d+\.m4s$`) prevents path traversal.
  - Provide `POST /api/v1/hls/{session_id}/stop` endpoint allowing players to cleanly terminate transcoding when switching videos or closing tabs.
- **Alternatives Considered:**
  - Returning playlists immediately and letting players retry 404s (causes player startup stalls and false errors).

## ADR 060: Direct On-the-Fly Music Transcoding Pipeline

- **Date:** 2026-10-27
- **Status:** Accepted
- **Context:** Music collections frequently contain lossless audio formats (FLAC, ALAC, high-resolution WAV/AIFF) that consume significant bandwidth over mobile connections or are unsupported by certain web and mobile player environments. Unlike multi-gigabyte video files requiring segmented HLS with downscaling and tonemapping, audio streams can be efficiently transcoded on-the-fly and piped directly via standard HTTP chunked streaming.
- **Decision:**
  - Implement direct audio transcoding endpoints: `GET /api/v1/stream/audio/{track_id}/transcode` and `GET /api/v1/stream/{file_id}/transcode`.
  - Parameterize target audio format (`opus`, `mp3`, `aac`, default `opus`) and audio bitrate (`bitrate` between 64 and 320 kbps, default 128 kbps).
  - Execute a lightweight single-pass FFmpeg subprocess streaming directly to stdout (`pipe:1`) using `StreamingResponse`. Set standard MIME types (`audio/ogg; codecs=opus`, `audio/mpeg`, `audio/aac`).
  - Graceful teardown: Generator cleanup in an async context ensures SIGTERM/SIGKILL is sent to the FFmpeg subprocess upon client disconnect, avoiding orphaned processes.
  - Media token authentication: Supports `?token=<media_token>` alongside standard Bearer authentication.
- **Alternatives Considered:**
  - HLS segmented audio delivery (unnecessary complexity, segmentation latency, and filesystem churn for single-track music playback).

## ADR 061: Developer Test Player Transcoding and HLS Integration

- **Date:** 2026-10-27
- **Status:** Accepted
- **Context:** Developers need to inspect transcoding decisions, test client profiles, switch audio and subtitle tracks, and verify HLS fMP4 streaming directly without a full frontend build.
- **Decision:**
  - Upgrade `tools/testplayer/index.html` with `hls.js` (v1.5.17) integration for MSE-compatible HLS fMP4 playback with native Safari fallback.
  - Expose client profile preset selector (`chrome`, `firefox`, `safari`, `android_tv`, `unknown`), bitrate caps, and resolution limits.
  - Dynamically populate audio tracks and subtitle tracks (embedded stream indices and external sidecar VTTs) from `playback-info`.
  - Add an interactive diagnostics debug panel showing mode badges (`direct_play`, `remux_hls`, `transcode_hls`), hardware acceleration badge (`VAAPI` vs `CPU Software`), plan summary cards, decision reasons list, and exact server FFmpeg command.
  - Clean lifecycle teardown: terminating HLS playback or navigating away explicitly stops the transcode session via `POST /api/v1/hls/{session_id}/stop` (including `navigator.sendBeacon` on unload).
- **Alternatives Considered:**
  - Building a full React/Vue frontend (unnecessary build complexity for a developer tool that runs as a static single file).

## ADR 062: Administrative Transcode Diagnostics, Session Management, and Log Tailing

- **Date:** 2026-10-27
- **Status:** Accepted
- **Context:** Operators need visibility into running transcoding sessions, active resource utilization (hardware vs software, fps, speed, frame), the ability to terminate stuck or unwanted transcode jobs, and access to live ffmpeg stderr logs without host SSH access.
- **Decision:**
  - Implement administrative session diagnostic endpoints:
    - `GET /api/v1/admin/transcoding/sessions`: enumerates active sessions managed by `SessionManager` with real-time progress metrics (`fps`, `speed`, `frame`, `is_hardware`, `uptime_seconds`, `cmd`).
    - `POST /api/v1/admin/transcoding/sessions/{session_id}/stop` and `DELETE /api/v1/admin/transcoding/sessions/{session_id}`: immediately terminates the underlying ffmpeg subprocess, purges temporary output files, and unregisters the session.
    - `GET /api/v1/admin/transcoding/sessions/{session_id}/logs`: returns the rolling 200-line stderr ring buffer for real-time and post-mortem diagnosis.
  - Enforce `RequireAdmin` dependency across all diagnostic endpoints, returning 401 for unauthenticated calls and 403 for non-administrative accounts.
- **Alternatives Considered:**
  - Inspecting host process tables (`ps` / `procfs`): fragile, platform-dependent, and bypasses the application supervisor.

## ADR 063: Frontend Framework Selection (Phase 9, Step 1)

- **Date:** 2026-10-28
- **Status:** Accepted — approved by the human on 2026-10-28 as **Option B: SvelteKit as an SPA**, overriding the agent's React recommendation (the plan assigns the final choice to the human; full evidence in `docs/development/frontend-decision.md`).
- **Context:** Phases 0–8 delivered an API-first backend with a stable OpenAPI schema, a generated typed client (`packages/client/src/schema.d.ts`), HLS fMP4 playback and framework-agnostic reader integrations (foliate-js, pdf.js). Phase 9 requires choosing a frontend before scaffolding `web/`, judged on HLS playback, TV D-pad navigation, EPUB/PDF reader ecosystem, bundle size, typed client generation, and long-term maintainability for a small project.
- **Decision:** Build **SvelteKit as a client-only SPA** with `@sveltejs/adapter-static` (SPA mode, `ssr = false`), Svelte 5 (runes), TypeScript strict, Vite build target ES2019 for 2020+ TV Chromium (later raised to ES2022 in ADR 074), an in-house Svelte spatial-focus action for 10-foot mode (no dedicated Svelte TV library exists), foliate-js/pdf.js integrated directly as web components, and FastAPI serving `web/dist` at `/` with an SPA fallback. Scorecard evidence: React 27/30, Vue 25/30, SvelteKit 24/30; bundle sizes measured locally (React 67.4 KB vs Vue 25.8 KB vs Svelte 16.0 KB gzip app shell; hls.js 181.7 KB and pdf.js 137.6 KB lazy-loaded under any option).
- **Alternatives Considered:**
  - React 19 + Vite (agent's recommendation, 27/30): deepest TV/reader ecosystem and library availability; declined by the human in favor of Svelte's smaller runtime and developer experience.
  - Vue 3 + Vite (25/30): calmest, most stable core and smallest mainstream runtime; runner-up, reversal trigger recorded in the decision doc.
  - SolidJS, Angular, Astro, vanilla TS + Web Components: set aside for ecosystem weight, ceremony, or hand-rolled scope reasons documented in `docs/development/frontend-decision.md` §3.

## ADR 064: Remove AMD Hardware Transcoding Support

- **Date:** 2026-11-08
- **Status:** Accepted
- **Context:** Initial hardware acceleration support included configuration for AMD Radeon GPUs via VA-API (`radeonsi`), passing `/dev/kfd` alongside `/dev/dri/renderD128` and installing `mesa-va-drivers`. In practice, AMD VA-API transcoding requires additional kernel device nodes, complex supplemental video group permissions, and driver compatibility varies widely across AMD architectures. Senjya prioritizes a clean, predictable, single-node architecture with low maintenance overhead.
- **Decision:** Drop support and documentation for AMD hardware transcoding (`radeonsi`, `/dev/kfd`, `VIDEO_GID`). Remove `mesa-va-drivers` from the container image. Intel QuickSync (`iHD` / `i965`) remains the only supported hardware acceleration platform; non-Intel hosts automatically fall back to CPU software transcoding (`libx264`).
- **Alternatives Considered:**
  - Maintaining untested AMD compose configurations (leads to user confusion and bug reports on unsupported hardware).
  - Adding AMD ROCm/AMF pipelines (substantially bloats image size and introduces external driver complexities).


## ADR 065: Database-Overridden Metadata Provider API Keys

- **Date:** 2026-11-08
- **Status:** Accepted
- **Context:** Online metadata providers are configured through environment variables, which forces operators to edit Compose files and restart both the API and worker to change a TMDB or Google Books key. The admin UI already exposes runtime transcoding settings, and the `settings` key/value table exists for forward-compatible runtime configuration.
- **Decision:**
  - Add `GET` and `PUT /api/v1/admin/metadata/settings`, restricted to administrators, that list every online metadata provider with a non-secret status (`configured`, masked hint, source, availability) and accept API keys for TMDB and Google Books.
  - Persist overrides in the existing `settings` table under a `metadata.` prefix, JSON-encoded so an explicit `null` can mean "cleared" rather than "fall back to the environment".
  - Apply stored overrides onto the shared `Settings` object at API startup and again before each scan job builds its metadata matcher. The API applies a saved value immediately, and the separate worker process picks it up on the next scan without a restart.
  - Never return raw keys: responses only expose whether a key is configured and the last four characters.
- **Alternatives Considered:**
  - Editing the Compose environment and restarting both processes (poor operator experience, requires host access).
  - Storing keys in a new dedicated table or secrets file (duplicates the existing `settings` table and complicates backup/restore).
  - Keeping keys only in process memory (lost on restart, and the worker would still miss updates from the API process).


## ADR 066: Jellyfin-Style Plugin System and Metadata Provider Decoupling

- **Date:** 2026-11-10
- **Status:** Accepted
- **Context:**
  Senjya was originally built with online metadata providers (TMDB, MusicBrainz, Open Library, Google Books) hardcoded directly into `app/services/metadata/`. This tightly coupled external APIs and schema details to core server logic, preventing modular extensions such as custom scrobblers, notification services, alternative metadata sources, or API adapters (Subsonic / Jellyfin shims). Additionally, operators needed a clean, extensible way to configure external services without touching core server code.
- **Decision:**
  - Implement a Jellyfin-inspired, modular plugin architecture in `app/core/plugins/` consisting of:
    1. **Manifest Contract (`plugin.json`)**: Validated via Pydantic (`PluginManifest`), specifying unique reverse-DNS ID, semantic versioning, author, capabilities, entrypoint, and a JSON schema for configuration (`config_schema`).
    2. **Storage Layout**:
       - Built-in plugins located in `plugins/` (`/app/plugins/` in container).
       - Custom user plugins mounted in `/config/plugins/` (mapped to `SENJYA_DATA_DIR/plugins`).
    3. **Lifecycle & Dependency Injection**:
       - `BasePlugin` base class with typed configuration (`BaseModel`), initialized with `PluginContext` (settings, sessionmaker, logger, data_dir).
       - Safe dynamic loading via `importlib` with fault isolation; failing plugins enter `FAILED` status without degrading the server or other plugins.
       - Option 4A vendoring support: plugins can bundle pure-Python dependencies in `<plugin_dir>/vendor/`, automatically injected into `sys.path`.
    4. **Decoupled Metadata Registry & Library Priorities**:
       - Replaced hardcoded provider branches with a dynamic `MetadataRegistry` mapping providers by media type (`movie`, `series`, `artist`, `album`, `book`).
       - Supported per-library provider priority ordering persisted in the `settings` table (`library.<id>.metadata_providers`), allowing distinct prioritization across different libraries.
       - Built-in `LocalProvider` remains in core as the non-removable local baseline.
    5. **Configuration Storage & Secret Masking**:
       - Persist enabled state and configuration in SQLite `settings` table under `plugin.<id>`.
       - Sensitive properties marked `"secret": true` in the schema are masked in API responses (`…tail` or `****`) and preserved on partial updates.
    6. **Unified Management API & UI**:
       - Expose `/api/v1/plugins` endpoints for discovery, detail, configuration, hot-reload, and runtime enable/disable.
       - Supersede the legacy `/admin/metadata` UI with a unified `/admin/plugins` dashboard with schema-driven configuration modals, while maintaining backwards compatibility for existing `/api/v1/admin/metadata/settings` endpoints.
- **Alternatives Considered:**
  - Subprocess or RPC-based plugin isolation (gRPC/IPC): Rejected due to excessive latency, serialization overhead, and complexity for a single-node media server.
  - Runtime `pip install` inside containers: Rejected because Senjya enforces a read-only root filesystem and dropped privileges; runtime package installations introduce non-deterministic network dependencies and startup delays.
  - Keeping online metadata providers hardcoded in core: Rejected because it prevents community extensibility and clutters the core codebase with third-party API quirks.


## ADR 067: Migration from Video.js to Native HTML5 Video, hls.js, and Jellyfin ASS Subtitle Pipeline

- **Date:** 2026-11-14
- **Status:** Accepted
- **Context:**
  Senjya's web client implemented video playback via `video.js` and Video.js HTTP Streaming (VHS). While functional, Video.js added substantial bundle weight and legacy DOM layers that complicated custom TV/D-pad spatial navigation, subtitle canvas synchronization, and error recovery ladders. Furthermore, complex anime and foreign-language ASS/SSA subtitles suffered from missing embedded container fonts and lacked real-time sync adjustments.
- **Decision:**
  - **Player Engine Migration**: Deprecate and remove `video.js` and `video-js.css`. Drive playback directly through native `<HTMLVideoElement>` (for DirectPlay and Safari native HLS) and `hls.js` (for transcoded fMP4 HLS streams).
  - **Native Svelte 5 UI**: Implement all OSD playback controls, timeline scrubbers, quality selectors, and TV spatial D-pad navigation natively using Svelte 5 runes (`$state`, `$derived`, `$effect`), eliminating Video.js component wrappers.
  - **Container Font Extraction**: Extract embedded font attachments (`application/x-truetype-font`, `font/otf`, `font/ttf`, `font/woff`, `font/woff2`) on-the-fly using FFmpeg, cache them on disk under `SENJYA_TRANSCODE_DIR/fonts/`, and serve them via `/api/v1/media/{file_id}/attachments/{idx}` to JASSUB's WebAssembly canvas renderer.
  - **Automated Fallback Ladder**: On JASSUB/WASM crashes or initialization failures, immediately re-negotiate playback with `force_burn_in_subtitles: true` to seamlessly resume playback with FFmpeg server-side burn-in.
  - **Dynamic Subtitle Synchronization**: Compensate for HLS transcode start offsets and allow manual user offset adjustment ($\pm 5.0\text{ s}$), persisting offsets per item in browser `localStorage`.
  - **High-Bitrate 4K Buffer Clamping**: Clamp `hls.js` maximum buffer length to 6 seconds for streams $\ge 25\text{ Mbps}$ on Chromium and Firefox to avoid memory pressure and crashes.
- **Alternatives Considered:**
  - Retaining Video.js: Rejected due to bundle overhead, styling rigidity, and impedance mismatch with Svelte 5 reactive state.
  - Scan-time font extraction: Rejected because it penalizes scanner performance and bloats disk/database storage for unwatched media.
  - Ephemeral (in-memory) subtitle sync: Rejected because users lose their calibration if they pause, refresh, or resume later.


## ADR 068: Remove Legacy Compatibility Shims Before Public Release

- **Date:** 2026-11-17
- **Status:** Accepted
- **Context:**
  Several earlier refactors deliberately preserved backward compatibility: the metadata providers moved from core into plugins while thin adapter classes, `SENJYA_*` credential variables, and `/api/v1/admin/metadata/settings` remained; the playback API accepted case-insensitive query aliases; capability profiles accepted Jellyfin-style PascalCase keys; the metadata registry treated `tv` as an alias for `series`; playback-info silently re-probed rows written before attachment metadata was persisted; and `video-resilience.ts` retained a Video.js VHS interceptor after Video.js itself was removed (ADR 067). Senjya is still in private development with no external consumers, so these surfaces only added complexity and a second source of truth for provider configuration.
- **Decision:**
  - **Single plugin-config source:** Online provider API keys and enabled state come only from persisted plugin configuration under `plugin.<id>` in the `settings` table. Remove `tmdb_api_key`, `google_books_api_key`, `musicbrainz_enabled`, `openlibrary_enabled`, and `google_books_enabled` from `Settings`, the `metadata.*` credential override layer, and the backward-compatible adapter modules. The matcher registers active `MetadataPlugin` instances directly.
  - **Plugin-aware worker:** Both the API and `senjya worker` load their own `PluginManager` at startup and pass it through `JobContext`, so scans and manual matches resolve the same providers.
  - **One management API:** Remove `GET`/`PUT /api/v1/admin/metadata/settings`; **Admin → Plugins** is the only configuration path.
  - **Canonical playback contract:** `POST /api/v1/items/{id}/playback-info` accepts only its validated body. Remove legacy query aliases, replace tolerant stored-probe parsing with validation plus column fallbacks (no re-probe), accept only snake_case capability keys, and drop the `tv` media-type alias.
  - **Dead code:** Remove the vestigial Video.js VHS retry interceptor; keep the hls.js retry loader and stop beacon.
  - **Retained workarounds:** SQLite `batch_alter_table` migrations, the fixed-UID e2e configuration accommodation, JWT clock leeway, `token_version`, versioned key purposes, and subtitle live re-discovery remain — they solve platform or correctness constraints, not legacy compatibility.
- **Alternatives Considered:**
  - Keep the shims until public release: Rejected because there are no in-repo or external consumers and two configuration sources invited drift.
  - Keep environment variables as an operator convenience: Rejected because plugin DB config is authoritative and the fallback made it unclear which value was active.
  - Migrate old `metadata.*` setting rows and repair stored probes: Rejected because private development allows a hard cutover; orphan key/value rows are inert and a rescan repopulates attachment metadata.
  - Remove the retained platform/correctness workarounds as well: Rejected because SQLite, UID, and clock constraints still apply.


## ADR 069: Ordered Conditional Transcode Targets

- **Date:** 2026-11-18
- **Status:** Accepted
- **Context:**
  ADR 036 and ADR 054 established a client-owned capability profile and ADR 055 a pure decision engine, but until Phase 1 the engine always produced H.264 video and AAC audio. A reference study of Jellyfin's `StreamBuilder` showed that an ordered transcoding-profile list, evaluated in two stages (relevance conditions, then ranking by stream-copy potential and codec match), expresses cases a flat codec list cannot: preferring H.264 up to 1080p and HEVC above it, or keeping six audio channels in AAC rather than downmixing a FLAC source that the client only accepts in stereo. Senjya also only emits HLS fMP4, and ADR 064 confines hardware encoding to Intel VA-API H.264. The richer capability document must therefore be additive, snake_case-only (ADR 068), and must not reopen the closed playback `mode` enum or the bearer-only playback-info route.
- **Decision:**
  - `ClientCapabilities` gains an optional `transcode_targets` list of `TranscodeTarget` objects, ordered by client preference. Each target carries a container, ordered `video_codecs` and `audio_codecs`, and typed ceilings: `max_width`, `max_height`, `max_bitrate`, `max_video_level`, `max_audio_channels`. No general condition-expression tree is accepted.
  - Evaluation is two-stage and pure (`app/services/transcode/targets.py`). **Applicability** rejects a target whose container is not an fMP4-compatible alias (`mp4`/`fmp4`/`m4s`) or for which neither codec list contains a codec the server can encode and HLS can carry. **Ranking** prefers a target whose video codec matches the source (unless the source exceeds that target's own ceilings) and then one whose audio codec matches the source, with list order as the tie-breaker. Equal ranks keep client order.
  - The chosen target's ceilings shape output: aspect-preserving, even-dimension resolution, a bitrate cap combined with the client/user/request caps, and an audio-channel downmix. If no target is applicable, Senjya falls back to the flat `video_transcode_codecs`/`audio_transcode_codecs` lists from Phase 1.
  - `TranscodeTargetNotSupported` is appended to `reasons` when a requested target could not be honoured. It is added *after* the mode is computed, so it is diagnostic only and cannot turn a direct-play or remux into a transcode. The closed `mode` enum is unchanged.
  - Codec strings for encoders Senjya cannot describe are omitted from the HLS master playlist rather than fabricated (INV-2). Hardware encoding stays scoped to H.264 (`HARDWARE_VIDEO_FAMILIES`), and the HLS codec allow-lists remain centralized in one module so selection and output cannot disagree.
- **Alternatives Considered:**
  - Import Jellyfin's full `DeviceProfile` with `ProfileCondition` trees: Rejected because it conflicts with the snake_case-only, preset-plus-override contract of ADR 054/068 and adds an unbounded rule language for a single-node server. The typed ceilings cover the useful cases with a fixed schema.
  - A server-side table mapping clients to codecs: Rejected per the reference report; capability must stay client-owned so a device can report a new codec without a server release.
  - A numeric scoring formula across targets: Rejected in favour of ordered lists plus two rank dimensions, which make priority visible in the data and reproducible from the inputs.
  - Persistent per-device profiles: Rejected again (as in T04); the cached browser detection and per-request profile are sufficient.
  - Exposing encoder level/profile flags for non-H.264 software targets: Deferred. The builder applies x264-specific flags only to `libx264`, and the master playlist omits unknown CODECS rather than guessing them.


## ADR 070: Move Container Base Image to Debian 13 (Trixie)

- **Date:** 2026-11-18
- **Status:** Accepted
- **Context:**
  ADR 005 established a two-stage build on `python:3.12-slim-bookworm`, which pins the runtime to Debian 12's FFmpeg 5.1. That branch dates from 2022 and predates VA-API AV1 encoding (6.1), VAAPI 10/12-bit 4:2:2 and 4:4:4 HEVC/VP9 (6.0), the `libx264` `P_SKIP` speedup (6.1), and newer VAAPI filters and codec fixes. Debian 13 (trixie) ships FFmpeg `7.1.5-0+deb13u1` with `tonemap_vaapi` still available, Intel's non-free iHD driver 25.2.x, libva 2.22, and Python 3.12 remains available as an official image, so the CI/toolchain pin is unaffected. The fMP4 HLS flags Senjya relies on were already smoke-tested against exactly this FFmpeg version (Phase 3 verification evidence), so the upgrade aligns runtime and evidence. Hardware support stays Intel VA-API only per ADR 064.
- **Decision:**
  - Change both the builder and runtime stages in `docker/Dockerfile` to `python:3.12-slim-trixie`. They move together because a builder linked against an older glibc must not feed a newer runtime; the Node web-build stage stays on bookworm because it is independent and gains nothing from the change.
  - Keep the existing deb822 component enablement for `contrib non-free non-free-firmware`, the amd64-only `intel-media-va-driver-non-free` install, the non-root UID/GID 1000 user, the read-only root filesystem, and the stdlib healthcheck. No ADR 064 hardware scope is reopened.
  - No application code changes: binary paths are bare names resolved through `PATH`, ffprobe's typed models ignore unfamiliar JSON fields, and the health version regex accepts Debian version strings. Update the sample health version in `docs/development/architecture.md`, the hardware guide, and `CHANGELOG.md`.
  - The newer iHD driver can require a newer host kernel. CI has no GPU and cannot validate hardware paths, so a manual render-node check (health `vaapi: ok`, capability probe reports H.264 encode, a session negotiates `h264_vaapi` without falling back to `libx264`, and an HDR sample exercises `tonemap_vaapi`) is required before rollout.
- **Alternatives Considered:**
  - Stay on bookworm: Rejected. Debian backports carries no FFmpeg for bookworm, so this permanently pins Senjya to FFmpeg 5.1 and forgoes the codec and VAAPI fixes.
  - Adopt jellyfin-ffmpeg: Rejected for now. Its remaining unique value is HDR/DV tone mapping (`tonemapx`, OpenCL/CUDA), not the 7.x codec and VAAPI improvements, which mainline already provides. Taking a fork plus a new download source and libva pairing is unnecessary to get to FFmpeg 7.1.
  - Ship a static FFmpeg 9.0 build: Rejected. It has the newest features but needs manual version pinning, checksum management, and a matching libva/driver set — a much larger supply-chain and validation burden for a single-node image.



## ADR 071: Quality Selection via Negotiated Ceilings

- **Date:** 2026-11-18
- **Status:** Accepted
- **Context:**
  The web player already exposed a "quality" `<select>`, but it drove hls.js ABR levels while the HLS master playlist contains exactly one rendition (`hls.py` emits a single `#EXT-X-STREAM-INF`). The control was therefore never visible in normal playback. Users still need a simple way to cap streaming quality for bandwidth or CPU reasons, expressed in familiar terms (SD/HD/FHD/4K) rather than raw resolution or bitrate numbers. ADR 069 supplies conditional transcode targets, but those are a client capability contract, not a user preference, and the single-node design target permits only a handful of concurrent ffmpeg processes.
- **Decision:**
  - Add a `quality` field to `PlaybackInfoRequest` with the closed values `auto`, `sd`, `hd`, `fhd`, and `4k`, defaulting to `auto`. It is snake_case-only and follows ADR 068's canonical body contract.
  - Keep the label-to-ceiling mapping on the server in one place (`QUALITY_LIMITS` in `app/services/transcode/profile.py`): 480p/1.5 Mbps, 720p/3 Mbps, 1080p/6 Mbps, 2160p/20 Mbps. `auto` adds no artificial ceiling. The values are ceilings, not rendition targets, so a lower-resolution source still direct plays.
  - Apply the ceiling to the resolved client capabilities (`max_height`, `max_bitrate`) before the pure decision engine runs. The existing resolution-downscale and bitrate-union logic then combines it with device and per-user limits using the usual minimum, and the existing command builder applies the resulting plan. No new ffmpeg flags or decision reason are needed.
  - Switching quality is a new negotiation, not an in-player ABR level change: the client stops the current session via the existing stop beacon, re-POSTs playback-info with the new value and its current position, and resumes from a fresh transcode session. The quality choice is a player-level preference and carries over between items.
  - The old hls.js level `<select>` is removed. `HlsEngine` keeps its level-inspection API for future multi-rendition work, but the player no longer depends on it for the quality setting.
  - The chosen `quality` value is written to the structured `playback_decision` log alongside capability source and preset.
- **Alternatives Considered:**
  - True multi-rendition ABR (an ffmpeg ladder plus a multi-variant master playlist so hls.js switches seamlessly): Rejected for now. It multiplies concurrent encodes per stream and requires changes to the command builder, playlist generation, and session manager; a single-node server with a handful of streams benefits more from one encode per viewer. Can be revisited without changing the client contract, since the `quality` field would simply become the initial rendition hint.
  - Let the web client map quality to `capabilities.max_height`/`target_max_bitrate` and avoid an API change: Rejected because it mixes a user preference with device capability reporting, spreads the mapping across clients, and removes the server's single source of truth for the labels.
  - Re-resolution on the client by requesting a new session but keeping the hls.js level selector: Rejected because two quality controls with different meanings would be confusing and the level selector is inert with one rendition.

## ADR 072: Visibility of Soft-Deleted Media

- **Date:** 2026-11-21
- **Status:** Accepted
- **Context:**
  ADR 023 soft-deletes files that vanish from disk by setting `MediaFile.missing_since` and keeps the catalog rows for a grace period so a transient unmount does not destroy watch state. The catalog, home, search, and detail endpoints never consulted that flag, so users saw items whose files were gone and could open detail pages with no playable file. A separate admin surface was needed for inspecting what the scanner had set aside, and direct URL access had to stop resolving those items.

- **Decision:**
  - Add a shared `is_visible()` predicate in `app/services/media/availability.py`. It hides a `MediaItem` only when it has file rows and every one is soft-deleted; items with at least one available file, and items with no file rows at all, stay visible. Series, seasons, albums, and artists derive visibility from their episodes/tracks, including files linked through the type-specific `file_id`.
  - Apply `is_visible()` to all user-facing catalog, home shelf, search, collection, playlist, and detail queries. A fully missing item returns `404` from its detail endpoint rather than rendering an unavailable page.
  - Add `GET /api/v1/admin/missing-files` (admin only, with `limit`/`offset`) and a read-only **Missing** admin tab that lists soft-deleted files with their item, library, path, and `missing_since`. The scanner and grace period are unchanged: items return automatically when a file reappears, and are hard-deleted when expiry and a later scan agree.
  - Cache the predicate objects with `lru_cache`. Rebuilding the multi-branch `CASE`/`EXISTS` expression per query tripled catalog query latency and broke the 15-user load-test p95 target; sharing the immutable clause restores the baseline within ~10%.

- **Alternatives Considered:**
  - Immediately hard-delete files when they disappear: Rejected because it contradicts ADR 023 and loses state on transient unmounts.
  - Hide soft-deleted items in the web client only: Rejected because the API would still expose them to other clients and direct URLs would still resolve.
  - A global `with_loader_criteria` session hook: Rejected because the scanner and the new admin endpoint need to see missing rows, and an opt-out would be easy to miss.
  - Duplicate inline `missing_since` checks per endpoint: Rejected because the type-specific file linkage (episodes/tracks and containers) would diverge across modules.


## ADR 073: ReplayGain Is Opt-In to Preserve Background Playback

- **Date:** 2026-11-24
- **Status:** Accepted
- **Context:**
  ReplayGain leveling was introduced by applying the scanner's existing tags through a Web Audio `GainNode` on the single persistent `<audio>` element. `createMediaElementSource()` reroutes that element's output through an `AudioContext`. Mobile browsers suspend `AudioContext` when the page is backgrounded or the screen locks, so music went silent as soon as the user opened another app, even though the element, `player.playing`, and the Media Session state all still reported playback. Background media is a first-class expectation for a self-hosted music server; the leveling feature must not silently disable it.

- **Decision:**
  - ReplayGain is opt-in and **off by default**, persisted in local storage under `senjya.replay_gain`. The default path never creates an `AudioContext`, leaving the element on the browser's direct media output so background playback keeps working.
  - A toggle in the user settings (Profile) page flips the preference. Because a `MediaElementAudioSourceNode` can only be created once per element, the `<audio>` element is remounted when the preference changes; the existing `bind:currentTime` restores the position and `player.playing` resumes it.
  - For users who opt in, `visibilitychange` (visible only) and `pageshow` handlers resume the context and restart the element if the OS paused it. The existing `play` element event and Media Session `play` action still resume it too.
  - No API, schema, or server changes: the tags already travel on `TrackSummary`, and no transcoding is introduced.

- **Alternatives Considered:**
  - Keep Web Audio always on and add lifecycle resume handlers only: Rejected. Those handlers fire on return, not while the page is hidden, and a resume from a non-gesture event is often blocked. It fixes "sound when I come back", not "music keeps playing in another app".
  - Apply ReplayGain server-side via an ffmpeg `volume` filter on the audio transcode endpoint: Rejected for now. It would force every track to be re-encoded, dropping direct-play byte ranges, the gapless prewarm, and lossless output while adding CPU load on a single-node server and an API contract change.
  - Clamp ReplayGain to `HTMLAudioElement.volume` (0..1) with no Web Audio at all: Rejected because it removes the positive boost that was the point of leveling quiet masters.
  - Two permanently mounted audio elements (one plain, one routed) switched on toggle: Rejected as more state to keep in sync than a keyed remount with the existing position binding.

## ADR 074: Web Build Target ES2022

- **Date:** 2026-11-28
- **Status:** Accepted
- **Context:** The web client was built as `es2019` so its JavaScript parsed on 2020 Tizen TVs (Chromium M69) and 2022 TVs (M85). That forced Vite to downlevel ES2020–2022 syntax for every browser. Current smart-TV engines are much newer (2024 Tizen 8.0 uses Chromium M108; 2026 Tizen 10.0 uses M130), and the extra transpilation has a measurable cost.
- **Decision:** Raise `web/vite.config.ts` `build.target` from `es2019` to `es2022`. Measured locally, all JS/CSS output fell from 2,020,774 to 1,922,566 raw bytes (−98,208, −4.9%) and 654,379 to 628,286 gzip bytes (−26,093, −4.0%); first-load preloads fell from 193,912 to 182,634 raw and 69,085 to 65,897 gzip. The supported floor is about Chrome/Edge 94, Firefox 93, Safari 15.4, plus 2024-and-newer TVs. 2020 (M69) and 2022 (M85) TVs are no longer supported. TV mode and its D-pad navigation stay; only the engine floor changes. Update `web/README.md`, the frontend decision doc, the performance audit, `AGENTS.md`, and `CHANGELOG.md` to match.
- **Alternatives Considered:**
  - Keep `es2019`: rejected. It preserves old TV engines but downlevels syntax for all users; the measured saving is real.
  - Move to `esnext`: rejected for now. It saved only 888 raw / 86 gzip bytes beyond `es2022` and tracks unstable proposals.
  - Add browserslist-based differential serving: rejected as extra build complexity for a single-node app; revisit if old-TV support is needed again.

## ADR 075: Scrobbler Plugins Receive Durable Watch Events

- **Date:** 2026-11-28
- **Status:** Accepted
- **Context:**
  The plugin subsystem defined a `ScrobblerPlugin` capability contract, but no core code ever called it. Only ListenBrainz received watch events, through a dedicated job enqueued from the playback route and a hardcoded handler. Adding a second scrobbling service would have meant another core job type, another route-specific enqueue, and outbound HTTP on the request path.

- **Decision:**
  - Extend `ScrobblerPlugin.scrobble()` with a keyword-only `watched` flag. `watched=False` asks the service to remove a previous watch event, so one method covers both directions. `now_playing()` remains available but optional for services that support live progress.
  - Add one generic job type, `scrobble.plugin`, with payload `plugin_id`, `user_id`, `item_id`, `watched` and `watched_at`. Its handler resolves the plugin through `JobContext.plugin_manager` and calls `scrobble()`.
  - Enqueue jobs from every watch-state transition: auto-watched playback, the item watched toggle, and the season/series watched endpoints. Rows are inserted in the same transaction as the state change; the worker owns all network I/O.
  - The Simkl plugin is the first implementation. It maps Senjya items to Simkl history payloads using external IDs and parent-series metadata, and keeps its per-user OAuth credentials in the `settings` table under `simkl.token.<user_id>`, outside the `plugin.` config namespace.

- **Alternatives Considered:**
  - Broadcast watch changes on the in-memory event bus and let plugins subscribe: rejected because broadcasts are process-local. With separate API and worker processes, an API-only event would never reach a handler running in the worker, and there would be no retry on failure.
  - Let each plugin register its own job type and handler in `REGISTRY`: rejected because plugin modules load dynamically at startup while the worker imports the registry at module import time. A single core job type keeps plugin loading and job registration independent.
  - Call plugins directly from the route after commit: rejected because a slow or unavailable service would keep the request open and would lose the event on a server restart. Reuse of the durable queue gives bounded retries and worker-side isolation.

## ADR 076: Generic Plugin Tasks and Schedulers

- **Date:** 2026-11-28
- **Status:** Accepted
- **Context:**
  The Simkl plugin needs to pull watch history from Simkl into Senjya on demand and on a per-user interval. The core already owns the durable job queue and the worker process, but `REGISTRY` is imported before dynamic plugins load, so a plugin cannot register its own job type. Running network I/O in a router would put a slow provider on the request path, and a process-local timer in the API would never fire in a worker-only deployment.

- **Decision:**
  - Add `TaskPlugin` with the `task` capability and one core job type `plugin.task`. Its payload is `plugin_id`, `task`, `user_id` and `options`; the worker handler resolves the plugin and calls `run_task()`. `enqueue_plugin_task()` refuses a duplicate of an equivalent pending job.
  - Add `ScheduledPlugin` with the `scheduled` capability. The worker starts one `run()` loop per such plugin; each `tick()` runs every `poll_seconds` (300 by default). Scheduling lives only in `senjya worker`.
  - The Simkl plugin implements both. Import cursors and the last result live in the `settings` table under `simkl.import.<user_id>`, separate from tokens and plugin config. Full imports and resets read all history; incremental runs use `/sync/activities` and a `date_from` watermark from `activities.all`. Import only writes played state and never unmarks an item.
  - Per-user `auto_import` and `auto_import_hours` live beside the other mirroring settings. A manual import, reset or check enqueues the same `plugin.task` job with different options.

- **Alternatives Considered:**
  - Register a Simkl-specific job type in `REGISTRY`: rejected because the worker imports the registry before plugins are discovered, and it would couple core to one plugin.
  - Add a provider scheduler setting to `Settings` and a hardcoded scheduler in `app/cli.py`: rejected because every extra integration would need another core branch and a config setting. Plugin capabilities keep the worker generic.
  - Run the import inline from the management route and report progress in the response: rejected because a full history pull can take minutes and would be lost on a restart.

## ADR 077: Lazy, Bounded Trickplay Sprites

- **Date:** 2026-12-03
- **Status:** Accepted
- **Context:**
  Jellyfin's seekbar shows sampled frames while hovering. Senjya has one node,
  one SQLite database and a scratch transcode directory, so previews must not
  add a second service, fill the disk unnoticed, or expose files outside a
  library. Generating frames during playback would delay the player, and a
  sprite keyed only by file id could survive a changed file.

- **Decision:**
  - Trickplay is opt-in (`SENJYA_TRICKPLAY_ENABLED=false`). A `playback-info`
    cache miss enqueues one durable `trickplay.generate` job; the response
    stays null until the worker publishes the sprite. Seeking and playback are
    never blocked on generation.
  - Sprites are keyed by the file's `partial_hash` plus sampling interval and
    live under `SENJYA_TRANSCODE_DIR/trickplay/{file_id}/`. Metadata records
    grid size, frame dimensions, interval and count; publication is atomic.
  - Generation uses `asyncio.create_subprocess_exec` with an argument list and
    `asyncio.to_thread` for filesystem work. Files over `trickplay_max_frames`,
    paths outside library roots and directories over the disk budget are
    skipped rather than generated.
  - The sprite endpoint accepts a scoped media token, but still resolves the
    file from the database, checks item scope, library grants, rating and path
    containment, and derives the cache path from the database row rather than
    from request input. Metadata contains only the title, never a token-bearing
    artwork URL.
  - The VOD HLS playlist stays video-only; image streams are not added.

- **Alternatives Considered:**
  - Generate sprites synchronously in `playback-info`: rejected because ffmpeg
    work would hold the request and the SQLite session open.
  - Cache by file id alone: rejected because a replaced file at the same id
    would show stale frames.
  - Serve sprites from a public static path without a media token: rejected
    because it would expose library-derived images outside the existing
    authorization model.
  - Add image renditions to the HLS master playlist: rejected because ADR 071
    keeps one VOD rendition per stream and clients would download unused data.

## ADR 079: Configurable Album Genre Source

- **Date:** 2026-12-08
- **Status:** Accepted
- **Context:**
  Music genres were derived only from MusicBrainz during metadata matching.
  `read_audio_tags` already parsed embedded genre tags (ID3 `TCON`, Vorbis
  `genre`, MP4 `©gen`, APEv2 `Genre`) into `AudioTags.genres`, but the music
  scanner discarded them, so a library with clean tags still showed no genres
  without MusicBrainz enabled. `_apply_genres` deletes and rewrites an item's
  `item_genres` rows, so only one writer may own an item's genres or they will
  overwrite each other. Albums also leave the matcher once marked `matched`,
  so a later tag edit would never reach the catalog.

- **Decision:**
  - Add `SENJYA_MUSIC_GENRE_SOURCE` (`provider`, `file`, `prefer_file`; default
    `prefer_file`), persisted as a runtime setting and editable under
    **Admin → General & Metadata** via `GET`/`PUT /api/v1/admin/settings`.
  - `prefer_file` uses the union of an album's track genre tags, falling back to
    provider genres when no track carries one. `file` uses tags only and clears
    provider genres. `provider` preserves the previous behaviour.
  - Genre association writes live in one helper
    (`app/services/media/genres.py::replace_item_genres`) used by both the
    matcher and the scanner, keeping the single-writer rule.
  - The scanner syncs file genres for music libraries on every scan: changed and
    new track files refresh their album, and a per-library marker
    (`music.genre_source_sync.<library_id>`) records the last synced source so
    switching the setting backfills every album exactly once.
  - Artists keep provider-only genres; tag genres are not synthesised for them.

- **Alternatives Considered:**
  - Write tag genres during the scan only: rejected because the matcher's
    `_apply_genres` would delete them on the next match, and `prefer_file` needs
    the provider as a fallback.
  - Derive genres in the API layer: rejected because genres are stored relations
    with their own table and are shared across surfaces (albums, home, search).
  - Requeue albums for matching on a tag change: rejected because matching
    re-fetches providers and re-applies unrelated metadata; the tag sync is
    local and cheap.
  - Default to `provider`: rejected because the docs already state local
    metadata wins over online providers, and file tags are the authoritative
    user intent.

## ADR 078: Remove 10-Foot TV Mode

- **Date:** 2026-12-05
- **Status:** Accepted
- **Context:**
  The web client shipped a 10-foot TV mode: a `tv` rune store
  (`web/src/lib/tv.svelte.ts`) that detected smart-TV user agents or a stored
  preference, an `html.tv` root-font scale in `app.css`, an in-house arrow-key
  spatial-focus action (`web/src/lib/actions/spatial-focus.ts`), and a gamepad
  d-pad bridge (`gamepad-focus.ts` + `gamepad-buttons.ts`). ADR 063 and ADR 074
  assumed it would stay. In practice it was a self-contained presentation layer
  with no backend, API, schema, or data coupling. The product cost (a second
  focus model, a TV-only scale, gamepad polling, UA sniffing, and their tests
  and docs) outweighed the value, and removing it keeps one straightforward
  keyboard-driven interface for phone, desktop, and browser-on-TV alike.

- **Decision:**
  - Delete `tv.svelte.ts`, `spatial-focus.ts`, `gamepad-focus.ts`,
    `gamepad-buttons.ts`, and their unit test. Remove the `use:` directives, the
    `<html>` class effect, and the account-menu toggle from `+layout.svelte`.
  - Remove the `html.tv` scale/focus/scroll-margin rules and the unused
    `.dropdown-item-state` style. Keep the base `:focus-visible` ring, which is
    general accessibility, not TV-specific.
  - Drop the TV gamepad Playwright test; keep the header-overlap test.
  - Native keyboard focus and Tab order (browser default) are the only
    navigation model. No replacement spatial-navigation layer is added.
  - Retain the ES2022 build target and full keyboard/screen-reader support.

- **Alternatives Considered:**
  - Keep the feature but trim it (drop only gamepad/UA-detection, keep the
    manual toggle and spatial focus): rejected because it still maintains a
    second focus model for a small audience.
  - Keep TV mode behind a setting: rejected because dormant code paths still
    require tests, docs, and review attention (the same reasoning as ADR 068).
  - Reintroduce a dedicated spatial-navigation library: rejected because the
    browser's native focus order is sufficient for the supported input devices.

## ADR 080: Live-Read Track Lyrics (Sidecar Over Embedded)

- **Date:** 2026-12-11
- **Status:** Accepted
- **Context:**
  Tracks had no lyric support anywhere: the tag reader discarded every lyric
  frame and the player had no lyric surface. Lyrics exist in two places — a
  same-stem `.lrc` sidecar (commonly synced, user-editable) and embedded tags
  (ID3 `USLT`/`SYLT`, Vorbis/FLAC `lyrics`, MP4 `©lyr`, APE `lyrics`; often
  unsynced plain text, sometimes LRC formatted). The scanner only walks audio
  files, so caching lyrics in the database would miss sidecar-only changes
  (adding or editing a `.lrc`) until the audio file itself changed.

- **Decision:**
  - `GET /api/v1/tracks/{id}/lyrics` reads lyrics live on each request,
    mirroring sidecar subtitle discovery (ADR 034): a same-stem `.lrc`
    sidecar wins over embedded tags, because a sidecar is editable without
    retagging the audio file. No schema change and no rescan are needed for
    sidecar edits.
  - The response carries parsed lines (`time_seconds` plus text), the source
    (`sidecar`/`embedded`), and whether timestamps are present. LRC parsing
    is server-side and pure: metadata tags and enhanced word-timing tags are
    stripped, multiple timestamps per line expand, and SYLT millisecond
    entries convert to LRC lines. SYLT MPEG-frame timestamps have no reliable
    seconds conversion, so they degrade to plain lines.
  - Sidecars over 512 KiB are ignored, and the audio path is re-validated
    inside the item's library roots before any file is read, exactly like
    the subtitle routes. Missing lyrics return 404 `lyrics_not_found`;
    unknown or inaccessible tracks return 404 `track_not_found`.
  - The web player fetches lyrics once per track change; synced lines
    highlight with playback and seek on click, unsynced lyrics render as
    plain text. List endpoints carry no lyric payload or flag — list
    responses stay cheap and the player resolves lyrics lazily.

- **Alternatives Considered:**
  - Cache lyrics on the `tracks` table at scan time: rejected because a
    sidecar-only edit would stay stale until the audio file changed, and a
    coupled migration plus scanner plumbing would be needed for data that is
    cheap to re-read (one mutagen parse plus one small file) per track change.
  - Serve the raw LRC text and parse in every client: rejected because each
    client would re-implement timestamp/metadata handling, and the embedded
    sources (notably SYLT) still need server-side conversion to text.
  - Prefer embedded over sidecar: rejected because correcting lyrics then
    requires retagging the audio file; the editable sidecar is the user's
    override, matching the local-metadata-wins rule used for books and tags.

## ADR 081: Remove Per-User Item Ratings

- **Date:** 2026-12-11
- **Status:** Accepted (supersedes the rating part of ADR 032)
- **Context:**
  ADR 032 added a per-user 1–10 rating (`PUT /items/{id}/rating`, stored on
  `user_item_state.rating`, returned on every `WatchStateResponse`). No
  client surface uses it: the web UI displays only the provider score, and
  the sole caller was the developer test player. A write-only field on every
  watch-state response costs contract surface without a consumer.
- **Decision:**
  - Remove the endpoint, the `RatingRequest` model, the `rating` field on
    `WatchStateResponse`, and the `user_item_state.rating` column (migration
    `0016_drop_user_item_rating`). Watch progress, watched, favorite, and
    play counts are unchanged.
  - Provider scores (`media_items.rating`), content ratings
    (`content_rating`, per-user `max_rating`), and catalog sorting by
    provider rating are unaffected.
- **Alternatives Considered:**
  - Keep the endpoint but hide the field: rejected because a writable API
    with no client is still contract and test surface to maintain.
  - Keep stored ratings for a future UI: rejected because migration
    `0016` can restore the column, and dormant fields tend to drift from
    the contract instead (the reasoning of ADR 068).

## ADR 082: Reject Overlapping Library Roots

- **Date:** 2026-12-11
- **Status:** Accepted
- **Context:**
  `media_files.path` is globally unique, but a scan only reconciles the files
  belonging to the library being scanned. If a library root nests inside
  another library root (or is the same directory), the second scan cannot see
  the files already registered by the first and inserts them again. SQLite
  then rejects the transaction with `UNIQUE constraint failed:
  media_files.path`, and the scan job fails permanently after its retries.
  The e2e suite exposed this by creating a `Shows` library at `/media` while
  the movie and TV fixtures live under `/media/movies` and `/media/series`.
- **Decision:**
  - Library create and update return `409 library_path_overlap` when a
    requested root equals, contains, or is contained by another library's
    root. Paths are compared after resolving symlinks, so two spellings of the
    same directory conflict. Roots inside one request are checked the same way.
  - Updating a library excludes its own existing roots, so renaming a library
    or keeping its current path does not conflict with itself.
  - The e2e `Shows` library moves to its own empty `/media/shows` fixture
    directory.
- **Alternatives Considered:**
  - Reconcile media files globally and reassign ownership on every scan:
    rejected because one file would need a single owning library but the
    scanner would have to arbitrate between libraries, and a moved or
    retyped library could silently steal another library's files.
  - Catch the integrity error and skip duplicate paths: rejected because the
    skipped files would make the library silently incomplete, and the job
    would still report success.
  - Scope the unique constraint to the library: rejected because
    `media_files.path` identifies one physical file for direct streaming,
    subtitles and missing-file detection, and duplicating rows would multiply
    every path validation and cleanup pass.

## ADR 083: Bearer-Only SSE Authentication

- **Date:** 2026-12-11
- **Status:** Accepted (supersedes the query-token part of ADR 019)
- **Context:**
  `GET /api/v1/events` accepted the access token from `?token=` so a standard
  browser `EventSource` could authenticate. That directly contradicts ADR 014,
  which rejected access tokens in query strings because they leak management
  credentials into browser history, proxy logs, and referrer chains. ADR 019
  itself said clients should use a fetch-based SSE reader because
  `EventSource` cannot set the bearer header. The admin dashboard was the only
  in-repo caller still using the query form.
- **Decision:**
  - The event stream requires `Authorization: Bearer <access_token>` like every
    other JSON/management endpoint. The query token path and
    `get_events_user` are removed.
  - The web client reads the response body from `fetch`, parses SSE frames,
    refreshes once on a 401, and reconnects with a short delay. Reconnection
    stays client-side because `EventSource` cannot attach the header.
  - Media tokens remain query-string credentials only for media elements and
    still cannot authenticate the event stream.
- **Alternatives Considered:**
  - Keep the query token for `EventSource`: rejected because it reintroduces
    the credential leak ADR 014 closed, and the fetch reader already exists.
  - Mint a scoped media token for the stream: rejected because ADR 014 scopes
    media tokens to media elements and playback sessions, not management
    events, and the stream includes job and playback data for the caller.
  - Use a cookie: rejected because the API is bearer-based for native clients
    and cookies would require CSRF handling.

## ADR 084: Client Token Storage in localStorage

- **Date:** 2026-12-11
- **Status:** Accepted
- **Context:**
  The SPA needs to survive a page reload without asking for the password
  again. The API is bearer-based for native clients and media elements, so a
  cookie session would add a second authentication mechanism and CSRF
  handling. The access token is a 15-minute HS256 JWT; the refresh token is an
  opaque, rotating value whose family is revoked on reuse (ADR 012). The web
  client already persists both and hydrates them at boot.
- **Decision:**
  - Store `senjya.access` and `senjya.refresh` in `localStorage` through the
    API client (`hydrateTokens`/`applyTokenPair`/`clearTokens`), not in
    component state. Access tokens are refreshed single-flight on a 401.
  - Treat `localStorage` as an XSS-exposed store: the SPA renders no raw HTML
    (`{@html}`, `innerHTML`) and the API sends `X-Content-Type-Options` and
    frame/referrer protections. A successful XSS can still read the tokens;
    refresh rotation and family revocation bound the damage, and logout
    revokes the family.
  - Tokens are cleared on logout, on a failed refresh, and when the
    authenticated user changes. The developer test player remains the
    documented exception: it keeps its token in memory only (ADR 035).
- **Alternatives Considered:**
  - In-memory only: rejected because every reload would log the user out,
    which is hostile for a household media app.
  - HttpOnly cookie session: rejected because it duplicates the bearer
    contract native clients use, requires CSRF protection, and cannot be used
    by media elements that already rely on scoped media tokens.
  - `sessionStorage`: rejected because it drops the session when the tab is
    closed and does not survive the PWA launch path.

## ADR 085: Optional Session-Only Token Storage

- **Date:** 2026-12-12
- **Status:** Accepted
- **Context:**
  ADR 084 made every login persist tokens in `localStorage`, so any browser
  session stays signed in for the refresh-token lifetime. Shared or public
  devices need a way to sign in without leaving that persisted session behind.
  The login page now offers a "Remember me" checkbox.
- **Decision:**
  - The checkbox is checked by default and preserves the ADR 084 behaviour:
    tokens go to `localStorage`.
  - Unchecked, `setTokenPersistence(false)` makes the API client write tokens
    to `sessionStorage` instead, so closing the browser ends the session. The
    inactive store is cleared on every write so tokens never live in both.
  - `hydrateTokens` infers the mode from where the refresh token was found, so
    a rotation after reload keeps writing to the same store.
  - Storage is selected before the token pair is applied, after the login
    request succeeds, so a failed attempt cannot drop an existing session.
- **Alternatives Considered:**
  - Longer refresh-token lifetime for remembered logins: rejected because it
    needs a per-token TTL on the API and a new login field, and session-only
    storage already covers the shared-device case.
  - Remembering only the username: rejected because it leaves the full session
    persisted on a shared device, which is the problem being solved.
  - Always using `sessionStorage` unless remembered: rejected as the default
    because it would change existing behaviour for every household device.

## ADR 086: Persistent Data Volume for Regenerable Caches

- **Date:** 2026-12-23
- **Status:** Accepted (extends ADR 007 and ADR 077)
- **Context:**
  `/config` holds the SQLite database, signing secret and user plugins, and is
  the folder operators back up. Artwork caches, extracted comic pages,
  trickplay sprites and generated backup archives also lived under `/config` or
  the `/transcode` tmpfs. That bloated `/config` backups, and tmpfs wiped
  trickplay sprites on every restart so they had to be regenerated.
- **Decision:**
  - Add a persistent `/data` volume owned by UID/GID 1000. Compose mounts it as
    `senjya-data` and keeps `/transcode` as tmpfs for active transcode scratch.
  - Cache and backup paths default to `/data/trickplay`,
    `/data/cache/images`, `/data/cache/comics` and `/data/backups`, matching
    the persistent volume. `SENJYA_TRICKPLAY_DIR`, `SENJYA_IMAGE_CACHE_DIR`,
    `SENJYA_COMIC_CACHE_DIR` and `SENJYA_BACKUP_DIR` override them for custom
    layouts. The container image creates `/data` so named-volume ownership is
    writable by the app user.
  - `/config` remains the backup target for database, secret and plugins;
    `/data` is disposable and excluded from configuration backups.
  - Media stays read-only; `/data` is never used to write next to library files.
- **Alternatives Considered:**
  - Write trickplay next to media files like Jellyfin: rejected because the
    media mount is read-only and writing there breaks path containment,
    backups and network filesystems.
  - Make `/transcode` persistent: rejected because it would persist active
    transcode segments and stale session directories, not just caches.
  - Move everything under `/config` and rely on backup exclusions: rejected
    because `senjya backup` archives only the database, and folder-level
    backups still include the large caches.

## ADR 087: Adopt Dusk Brand System, Self-Hosted Outfit Font, and Light Theme

- **Date:** 2026-12-31
- **Status:** Accepted
- **Context:** The Senjya brand pack (`senjya-design`) defines a cohesive visual identity inspired by dusk (*senja*): an indigo/warm sunset palette in both dark (default) and light themes, self-hosted Outfit Latin webfonts (SIL OFL 1.1), a custom logo mark and lockups, PWA/favicon assets, and placeholder/empty-state SVGs. This superseded the earlier obsidian/ember dark-only, system-font guidelines in `DESIGN.md`.
- **Decision:**
  - Replace the web design tokens in `web/src/app.css` with the `senjya-design` dark (`:root`, `:root[data-theme='dark']`) and light (`:root[data-theme='light']`) tokens, and rename legacy token names repo-wide (`--surface-2` → `--surface-raised`, `--muted` → `--text-muted`, `--border-control` → `--border-strong`, `--accent-contrast` → `--on-accent`, `--focus-ring` → `--focus`).
  - Keep video playback dark in both themes via `[data-theme-scope='dark']` on `VideoPlayer`.
  - Store the `System / Dark / Light` preference in `localStorage` (`senjya:theme`) with a blocking inline script in `web/src/app.html` to prevent flash of wrong theme, exposed under Profile → Appearance.
  - Self-host Outfit 400/500/600 Latin `.woff2` files and their SIL OFL 1.1 `LICENSE` under `web/static/fonts/` so the app remains completely offline-capable.
  - Move icons to `web/static/` root matching the brand pack `manifest.webmanifest`, add `Logo.svelte` to the header, login, and setup screens, and wire placeholder/state SVGs into posters, book covers, empty libraries, empty search results, and error views.
- **Alternatives Considered:**
  - Keep legacy CSS token aliases: rejected to avoid carrying a second naming layer (consistent with ADR 068).
  - Persist theme preference in the database: deferred; browser-local `localStorage` requires no migration or API change and matches per-device display expectations.
  - Keep system fonts only: rejected so the wordmark and UI match the brand pack consistently across platforms.

## ADR 088: Drop Python 3.12 and Upgrade to Python 3.14

- **Date:** 2027-01-02
- **Status:** Accepted
- **Context:** Senjya previously targeted Python 3.12 (`requires-python = ">=3.12"`, `python:3.12-slim-trixie` in Docker, Python 3.12 in CI). All production dependencies already resolve cleanly under Python 3.14, and local development had already drifted onto Python 3.14.3 because there was no `.python-version` file pinning the interpreter.
- **Decision:**
  - Require Python 3.14 (`requires-python = ">=3.14"`) in `pyproject.toml`, set Ruff `target-version = "py314"` and mypy `python_version = "3.14"`, and drop Python 3.12/3.13 support.
  - Add `.python-version` set to `3.14` so local `uv` environments stay aligned with CI and Docker.
  - Switch both Docker stages in `docker/Dockerfile` to `python:3.14-slim-trixie` (preserving the Debian 13 Trixie base with FFmpeg 7.1.x and Intel non-free VA-API drivers from ADR 070).
  - Update GitHub Actions CI (`quality` and `container` jobs) to use Python 3.14.
  - Keep `app/core/ids.py`'s RFC 9562 UUIDv7 implementation unchanged in this PR; migrating to stdlib `uuid.uuid7` can be done in a focused follow-up.
- **Alternatives Considered:**
  - Support a matrix of Python 3.12–3.14: rejected to keep CI and container maintenance minimal for a single-node self-hosted server shipped primarily as a Docker image.
  - Upgrade to Python 3.13 instead: rejected because Python 3.14 is already in active use locally, keeps the same Debian Trixie container base, and unlocks PEP 649/PEP 758 syntax and stdlib `uuid.uuid7`.
