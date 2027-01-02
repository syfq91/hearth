# Development Guide

This guide covers running Senjya from source, the test and lint commands, and
the generated artifacts that must be kept in sync. For common change recipes,
see [agent-recipes.md](agent-recipes.md); for the runtime design,
[architecture.md](architecture.md); for the HTTP contract, [api.md](api.md).

## Prerequisites

- Python 3.14 and [uv](https://docs.astral.sh/uv/) 0.10+
- Node.js 22.6+ and npm (only for the web client; unit tests use Node's
  TypeScript stripping)
- `ffmpeg` and `ffprobe` on `PATH` (the integration suite probes real media)
- Optional: a VA-API render node for hardware-transcoding tests

## Backend setup

```bash
uv sync
```

`uv sync` installs the locked environment, including the `dev` dependency
group. Run the API against local paths instead of the container defaults:

```bash
export SENJYA_DATA_DIR=./.dev-data
export SENJYA_DB_PATH=./.dev-data/senjya.db
export SENJYA_MEDIA_DIR=./media
export SENJYA_TRANSCODE_DIR=./.dev-transcode
export SENJYA_TRICKPLAY_DIR=./.dev-data/trickplay
export SENJYA_IMAGE_CACHE_DIR=./.dev-data/cache/images
export SENJYA_COMIC_CACHE_DIR=./.dev-data/cache/comics
export SENJYA_BACKUP_DIR=./.dev-data/backups
mkdir -p "$SENJYA_DATA_DIR" "$SENJYA_MEDIA_DIR" "$SENJYA_TRANSCODE_DIR" \
  "$SENJYA_TRICKPLAY_DIR" "$SENJYA_IMAGE_CACHE_DIR" "$SENJYA_COMIC_CACHE_DIR" \
  "$SENJYA_BACKUP_DIR"

uv run senjya api --reload     # http://localhost:8000, OpenAPI at /docs
```

Migrations run automatically at startup. Useful commands:

```bash
uv run senjya migrate          # apply migrations and exit
uv run senjya worker           # background jobs without the API
uv run senjya api --embed-worker   # single process, like the container
```

With `SENJYA_EMBED_WORKER=false` (the default outside Compose) the API only
enqueues work; run `senjya worker` in a second terminal if you want scans and
metadata matching to finish.

## Web client

The SPA is served by FastAPI from `web/dist`, so a local run is:

```bash
cd web
npm ci
npm run build
cd ..
uv run senjya api --reload
```

The client calls same-origin `/api/v1` by default, so there is no dev proxy to
configure. Run `npm run check` for Svelte/TypeScript diagnostics and
`npm run build` after UI changes so the API serves the new bundle.

## Tests and checks

```bash
uv run pytest                 # unit + integration + security (e2e opt-in, skipped by default)
uv run pytest tests/unit      # fast subset
uv run ruff check             # lint
uv run ruff format --check    # formatting
uv run mypy app plugins       # strict type checking
```

Tests create their own temporary databases and media fixtures, so they do not
use your configured data directory. Hardware tests are marked `vaapi` and
container-level backup tests are marked `container_e2e` (opt in with
`SENJYA_CONTAINER_E2E=1`).

### Where to add a test

| Change under test | Layer | Location |
| --- | --- | --- |
| Pure logic, contracts with stubs | Unit | `tests/unit/` |
| DB models, migrations, real ASGI routes and auth | Integration | `tests/integration/` |
| Security invariant or hardening regression | Security | `tests/security/` |
| Hardware VAAPI behavior | Integration, marked `vaapi` | `tests/integration/` |
| Container backup and restore | E2E, marked `container_e2e` | `tests/e2e/` |
| Browser-visible flow | Playwright | `web/e2e/` |

Shared fixtures in `tests/conftest.py`:

- `db_settings` — isolated `Settings` backed by `tmp_path`.
- `db_sessionmaker` — migrated async session factory.
- `db_session` — one session for direct database seeding.
- `api_client` — ASGI client with lifespan against the real app.

Use fakes from `tests/support.py` or provider-specific fakes. Tests must not
need network access or production providers. Every bug fix and new contract
needs a regression test.

Web checks:

```bash
cd web
npm run check
npm run test:unit
npm run build
cd ..
./scripts/e2e.sh              # build the image and run Playwright against it
```

`scripts/e2e.sh` starts separate API and worker containers sharing one
`/config` directory; see the script header for flags and environment variables.

## Generated artifacts

Three files are generated and diff-checked in CI. Regenerate all three
whenever a route, request model, or response model changes:

```bash
uv run python scripts/export_openapi.py          # docs/openapi.json
uv run python scripts/generate_client.py         # packages/client/src/schema.d.ts
uv run python scripts/export_endpoint_index.py   # docs/development/endpoint-index.md
```

Check them without writing:

```bash
uv run python scripts/export_openapi.py --check
uv run python scripts/generate_client.py --check
uv run python scripts/export_endpoint_index.py --check
```

The Svelte app imports the generated schema through
`web/src/lib/api/types.ts` (`@senjya/client`). Do not read `docs/openapi.json`
or `packages/client/src/schema.d.ts` whole. Use
[endpoint-index.md](endpoint-index.md) to find a route.

## Verification

Before **every commit** that touches Python code, always run:

```bash
uv run ruff format --check && uv run ruff check && uv run mypy app
```

When adding an Alembic migration, also run `uv run pytest tests/unit/test_db.py` (and update its expected head revision).

Run the full local gate with one command:

```bash
./scripts/verify.sh
SENJYA_VERIFY_SKIP_WEB=1 ./scripts/verify.sh   # backend checks only
```

It runs ruff format and lint, mypy, all three artifact checks, pytest, and the
web type check, unit tests, and static build — the same commands CI runs
locally. CI additionally builds the wheel and Docker image, runs the
container backup/restore round-trip, and runs Playwright end-to-end specs.
Individual commands above remain available for focused runs.
`.github/workflows/ci.yml` is the source of truth.

## Developer test player

`tools/testplayer/index.html` is a single-file page for exercising login,
direct streaming, seeking, subtitles, and progress reporting without the real
frontend. It is served at `http://localhost:8000/testplayer/` whenever the
`tools/testplayer` directory is present, keeps the access token in memory only,
and is not part of production workflows (ADR 035).

## Continuous integration

`.github/workflows/ci.yml` runs:

- ruff lint and format, strict mypy, the committed OpenAPI check, pytest, and
  a wheel build on Python 3.14;
- Svelte type checks, web unit tests (`npm run test:unit`), and a static SPA build;
- a Docker build with a health-contract smoke test, non-root user check, and a
  backup/restore round-trip;
- Playwright end-to-end specs against a fresh container.

CI is the source of truth for the required checks; run the same commands
locally before opening a pull request.

## Where things live

See the module layout in [architecture.md](architecture.md). The short version:

| Path | Contents |
| --- | --- |
| `app/api/v1/` | FastAPI routers |
| `app/services/` | scanning, metadata, playback, transcoding, jobs, images |
| `app/db/` | SQLAlchemy models, session setup, Alembic migrations |
| `app/core/` | settings, auth, errors, logging, security middleware |
| `web/` | SvelteKit SPA |
| `packages/client/` | generated TypeScript API types |
| `tests/` | unit, integration, security, and container end-to-end tests; fixtures |
| `docs/` | operator guides, API reference, ADRs |
