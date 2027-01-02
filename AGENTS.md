# AGENTS.md

Senjya is a single-node, self-hosted media server for movies, TV, music, books,
and comics. One Docker image runs a FastAPI API and a background worker against
the same SQLite database. This file is the always-loaded agent contract.
`README.md` is for end users. `docs/` holds operator guides, developer docs,
and decisions. Index: `docs/README.md`.

## Read order

Read only what applies to the task.

1. `docs/development/agent-recipes.md` — task → exact files → verify command.
2. `docs/development/architecture.md` — runtime topology, module layout, request lifecycle.
3. `docs/development/api.md` — HTTP contract; `docs/development/endpoint-index.md` — route lookup.
4. `docs/decisions/decisions.md` — ADR index at the top; check before re-litigating a choice.
5. `docs/guides/configuration.md` for settings; `docs/guides/plugins.md` for plugins.

Completed plans, phase history, and audits are frozen or historical snapshots.
They explain why code looks the way it does. They are not TODO lists. Verify
any finding against current source before acting on it.

## Design target

One node, a handful of concurrent streams, no external infrastructure services
(Redis, Postgres, message brokers). Metadata and scrobbling providers are
outbound HTTP integrations inside the app. Do not add a separate frontend
server or horizontal-scaling assumptions.

Stack: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 async, SQLite (WAL),
Alembic, Typer; ffmpeg/ffprobe, VA-API, HLS fMP4, direct byte ranges; SvelteKit 3
with Svelte 5 runes, strict TypeScript, static SPA served by FastAPI; uv, ruff,
strict mypy, pytest, Playwright.

Local setup, command list, and generated-artifact workflow:
`docs/development/development.md`. Full local gate: `./scripts/verify.sh`.

## Hard constraints

- The container runs as UID/GID 1000 with a read-only root filesystem, dropped
  capabilities, `no-new-privileges`, read-only `/media`, and writable `/config`
  and `/data` only. Do not weaken these defaults.
- Secrets never go in the repository, logs, or API responses. The app persists
  or derives keys; tests pass an explicit `secret_key`.
- Media tokens are scoped, short-lived, and accepted only as media credentials,
  never as bearer tokens for JSON/management endpoints.
- CORS comes from `SENJYA_CORS_ORIGINS` (code default `["*"]` for LAN use;
  restrict it when exposing Senjya publicly). Security headers and the
  request-body limit are global middleware.
- Health checks are read-only and must never create or migrate the database.
- Every served path must resolve to a registered media file inside a library
  root. Treat client-supplied paths as untrusted.
- No shell string interpolation: use `asyncio.create_subprocess_exec` with an
  argument list. Use `asyncio.to_thread` for blocking filesystem or CPU work.

## Backend conventions

### API modules

- Each module in `app/api/v1/` owns an `APIRouter` with a prefix and tags, then
  is imported and included in `app/api/v1/__init__.py`.
- Define request/response Pydantic models next to the routes. Use
  `ConfigDict(from_attributes=True)` when serializing ORM objects.
- Inject settings, sessions, and identity through the `Annotated` dependencies
  in `app/core/deps.py` (`SettingsDep`, `SessionDep`, `RequireUser`,
  `RequireAdmin`, `LibraryAccessDep`, `ViewerDep`, …). Do not read global
  settings or construct engines inside routes.
- Raise `AppError` subclasses (`NotFoundError`, `ValidationError`,
  `ConflictError`, `ForbiddenError`, …). Handlers serialize every error to
  `{"error": {"code", "message", "details"}}`; never return raw exception text
  or stack traces. Error codes are stable snake_case identifiers.
- For resources the caller cannot see, return **404**, not 403. Use
  `require_library_access`/`LibraryAccessDep` for library grants and
  `RequireAdmin` for management endpoints.
- Use `logger` with structured `extra={...}`. Do not `print`.
- Streaming endpoints must enforce access and validate every filesystem path
  against registered media files. Media elements authenticate with scoped
  media tokens (`ViewerDep`) because they cannot send an `Authorization` header.

### Database

- SQLAlchemy 2.0 typed style: `Mapped[...]`, `mapped_column(...)`.
- IDs are UUIDv7 strings from `app.core.ids.new_id` (36 chars).
- Timestamps are timezone-aware UTC, stored with the custom `UTCDateTime` type;
  use `utcnow()` from `app.db.base`. Never use naive `datetime.now()`.
- SQLite allows one writer. Keep transactions short; never hold one across
  network/ffmpeg I/O. Rely on the configured WAL/busy-timeout pragmas.
- Schema changes need an Alembic revision in `app/db/migrations/versions/`:
  follow `000N_snake_description.py`, set `down_revision` to the current head,
  and use `op.batch_alter_table` for SQLite table alterations. Migrations run
  at startup and in tests, so they must be safe on an existing database.
- Metadata providers implement the interface in
  `app/services/metadata/base.py`. Local files are preferred; online providers
  are fallbacks. Wire shared construction through
  `app/services/metadata/factory.py`.

### Jobs

- The `jobs` table is the queue; `senjya worker` claims rows. Do not add a
  separate broker.
- Register a new job type in `REGISTRY` in `app/services/jobs/handlers.py` with
  a `JobSpec` handler and per-type concurrency. Handler payloads must be
  JSON-serializable. Report progress and check cancellation through
  `JobContext`; raise `JobCancelled` cooperatively.
- Failures retry with capped exponential backoff; the worker recovers
  `running` rows after a crash.

### Configuration

- Add `SENJYA_*` settings as fields on `Settings` in `app/core/config.py`.
  The prefix is applied automatically.
- Document operator-facing variables in `docs/guides/configuration.md`, and
  keep `.env.example`/Compose examples consistent where relevant.
- Settings are cached per process. Tests pass an explicit `Settings` to
  `create_app`; do not call `get_settings()` in test paths that need isolation.

## Frontend conventions

- Svelte 5 runes only: `$state`, `$derived`, `$effect`, `$props`. Runes mode is
  forced for project files by `web/vite.config.ts`. Follow the existing
  `.svelte.ts` state modules (`auth.svelte.ts`, `player.svelte.ts`,
  `media-token.svelte.ts`, and `player/*.svelte.ts`).
- Routes live under `web/src/routes`; shared components under
  `web/src/lib/components`; shared logic under `web/src/lib`. `+layout.ts` sets
  `ssr = false`, bootstraps auth, and redirects anonymous users to `/login`.
  Use `+page.ts` load functions with generated `PageProps`/`PageLoad` types.
- Call the API through `web/src/lib/api/client.ts` (`api.get/post/...`). It
  handles same-origin `/api/v1`, bearer auth, single-flight refresh on 401, the
  unified error envelope (`ApiError`), and media tokens. Do not hand-roll
  `fetch` calls or parse errors differently.
- Import API types type-only from `web/src/lib/api/types.ts` (`S['Name']`).
  `packages/client/src/schema.d.ts` is generated; never edit or read it whole.
- The SPA is static (`adapter-static`, fallback `index.html`) and served by
  FastAPI. Avoid SSR-only APIs. Build target is ES2022.
- Keep bundle-heavy readers and subtitle engines out of the initial route
  bundle where possible.
- Preserve keyboard and screen-reader affordances when touching the player or
  shelves, including visible focus.
- TypeScript is strict; use tabs and single quotes, matching existing files.

## Testing

- `pytest` runs with `asyncio_mode = "auto"`; async test functions need no
  decorator.
- Shared fixtures in `tests/conftest.py` provide isolated `Settings`
  (`db_settings`), a migrated session factory (`db_sessionmaker`), a session
  (`db_session`), and an ASGI `api_client` with lifespan. They use `tmp_path`
  and never touch the real data directory.
- Pick the test layer with the decision tree in
  `docs/development/development.md`. Unit tests cover pure logic with stubs;
  integration tests seed a temp database and exercise the real app; tests must
  not depend on network access or production providers. Use fakes in
  `tests/support.py` or provider-specific fakes.
- Mark hardware tests `vaapi`; container E2E tests are `container_e2e` and opt
  in with `SENJYA_CONTAINER_E2E=1`. Add or update a regression test for every
  bug fix and every new contract.
- Playwright specs share one server and one database, are serialized
  (`workers: 1`), and seed through the API. Fixtures live in
  `web/e2e/fixtures/media` and are mounted at `/media`. `scripts/e2e.sh` runs
  separate API and worker containers because scans only complete in the worker.

## Docs, decisions, and changelog

- User-facing overview stays in `README.md`; developer and operator detail goes
  in `docs/`. One canonical home per fact is listed in `docs/README.md`.
- Any change to HTTP behavior updates `docs/development/api.md`; any new/changed
  setting updates `docs/guides/configuration.md`.
- Significant design or security decisions get an ADR appended to
  `docs/decisions/decisions.md` using the existing format: title, Date, Status,
  Context, Decision, Alternatives Considered, with the next sequential number.
  Add a line to the ADR index at the top of that file.
- Record notable changes in `CHANGELOG.md` (Keep a Changelog, SemVer). Keep the
  unreleased heading formatted as `## [Unreleased] - <next-version>` and update
  `<next-version>` against the last released tag based on the unreleased changes
  (patch for fixes/style, minor for new features, major for breaking changes).
- `docs/development/frontend-decision.md` records the SvelteKit choice; do not
  reopen it without an explicit product decision.

## Git and pull requests

- Use Conventional Commits: `feat(web): ...`, `fix(books): ...`, `perf(web): ...`,
  `docs: ...`, `chore(openapi): ...`, `ci: ...`, `refactor(...)`, `style: ...`.
  Scope by area.
- Keep commits focused. A route/schema change and its regenerated
  `docs/openapi.json` + `packages/client/src/schema.d.ts` belong in the same
  commit (`chore(openapi): regenerate ...` is acceptable when isolated).
- Before **every commit** (not just before a PR): run
  `uv run ruff format --check && uv run ruff check && uv run mypy app` for any
  Python change (plus `uv run pytest tests/unit/test_db.py` when adding a
  migration), or run `./scripts/verify.sh` for the full gate. Confirm generated
  artifacts are current, and describe the user-visible change plus the tests
  run. CI must be green.

## Before you finish

1. Run `./scripts/verify.sh`. For a focused run, use the commands in
   `docs/development/development.md`.
2. If any route, request model, or response model changed: regenerate
   `docs/openapi.json`, `packages/client/src/schema.d.ts`, and
   `docs/development/endpoint-index.md`, then commit all three.
3. If the web app changed: run `npm run check && npm run test:unit && npm run build` in `web/`;
   `web/dist` is gitignored and must never be edited or committed.
4. If user-visible behavior or a contract changed, update the relevant docs
   (`docs/development/api.md`, `docs/guides/configuration.md`, `CHANGELOG.md`, ADRs).

A change is not complete while a CI check it affects is red.

## Common pitfalls

- **Unformatted Python or stale migration head test:** skipping
  `uv run ruff format --check` before committing or forgetting to update
  `tests/unit/test_db.py` after adding an Alembic revision fails CI.
- **Scans never finish:** you started the API without a worker or `--embed-worker`.
- **Stale UI:** you edited Svelte sources but did not run `npm run build`; the
  API serves the old `web/dist`.
- **OpenAPI/client/endpoint-index drift:** new or changed models without
  regenerating all three artifacts fail CI.
- **Settings leakage:** `get_settings()` is cached; tests and factories should
  receive explicit `Settings`.
- **Transcode test isolation:** the session manager is a process singleton and
  is reset by the autouse fixture; do not bypass it.
- **SQLite lock errors:** long-held transactions or concurrent writes; keep
  transactions short and let WAL/busy-timeout work.
- **403 instead of 404:** leaking the existence of libraries/items the caller
  cannot access. Use 404.
- **Naive datetimes:** SQLite drops timezone info unless `UTCDateTime` is used.
- **Generated blobs:** do not read `docs/openapi.json` or
  `packages/client/src/schema.d.ts` whole. Use `docs/development/endpoint-index.md`
  and the `--check` scripts.
