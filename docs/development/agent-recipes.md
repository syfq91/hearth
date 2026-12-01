# Agent recipes

Common changes, reduced to exact files, symbols, and stop conditions. Read the
[development guide](development.md) for setup and commands, and `AGENTS.md` for
rules that apply to every change. Each recipe ends with a gate: do not report
the task done until the gate passes.

## 1. Add or change an API route or schema

1. Edit `app/api/v1/<module>.py`. Define request and response Pydantic models
   next to the route. Use `ConfigDict(from_attributes=True)` for ORM objects.
2. New module? Import and include its router in `app/api/v1/__init__.py`.
3. Inject dependencies from `app/core/deps.py` (`SettingsDep`, `SessionDep`,
   `RequireUser`, `RequireAdmin`, `LibraryAccessDep`, `ViewerDep`). Do not read
   global settings or build engines in the route.
4. Raise `AppError` subclasses from `app/core/errors.py`. Never return raw
   exception text. Invisible resources return 404, not 403.
5. Streaming routes validate every path against registered media files.
   Media elements use scoped media tokens through `ViewerDep`.
6. Add a test in `tests/integration/test_<area>.py`; keep pure logic in
   `tests/unit/`.
7. User-visible contract? Update [api.md](api.md) and `CHANGELOG.md`.
8. Regenerate `docs/openapi.json`, `packages/client/src/schema.d.ts`, and
   `docs/development/endpoint-index.md`. Commit all three.

**Stop condition:** `./scripts/verify.sh` passes and the endpoint index lists
the new or changed operation with the expected auth column.

## 2. Add or change a setting

1. Add a field to `Settings` in `app/core/config.py`. The `HEARTH_` prefix is
   applied automatically.
2. Document the variable in [configuration](../guides/configuration.md).
   Update `.env.example` and `docker/compose.yaml` when operators need it.
3. Pass `Settings` explicitly in tests. Do not call `get_settings()` in test
   paths that need isolation; settings are cached per process.
4. Add or update a unit test for validation defaults where relevant.

**Stop condition:** `./scripts/verify.sh` passes and the documented name,
default, and description match the field.

## 3. Add a job type

1. Define a `JobSpec` and handler in `app/services/jobs/handlers.py`; register
   it in `REGISTRY` with per-type concurrency.
2. Keep the payload JSON-serializable. Report progress and check cancellation
   through `JobContext`; raise `JobCancelled` cooperatively.
3. Enqueue only from administrative paths. The `jobs` table is the queue;
   `hearth worker` claims rows. Do not add a broker.
4. Test in `tests/integration/test_jobs.py` or with a unit test for the handler.
   Confirm cancellation and retry behavior.

**Stop condition:** the job completes in the worker, appears in SSE, and
`./scripts/verify.sh` passes.

## 4. Change the database schema

1. Edit models in `app/db/models.py` with SQLAlchemy 2 typed style
   (`Mapped[...]`, `mapped_column(...)`).
2. Use `new_id()` from `app.core.ids` for UUIDv7 IDs and `UTCDateTime` with
   `utcnow()` from `app.db.base` for timestamps. Never use naive
   `datetime.now()`.
3. Add `app/db/migrations/versions/000N_snake_description.py`. Set
   `down_revision` to the current head — the revision no other revision names
   as its `down_revision`. Use `op.batch_alter_table` for SQLite alterations.
4. Migrations run at startup and in tests. They must be safe on an existing
   database. Keep transactions short; never hold one across network or ffmpeg
   I/O.
5. Test upgrade and downgrade in `tests/integration/test_migrations.py`.

**Stop condition:** a fresh database and an existing database both migrate to
the new head, and `./scripts/verify.sh` passes.

## 5. Change the web UI

1. Routes: `web/src/routes`. Components: `web/src/lib/components`. Shared state:
   existing `.svelte.ts` modules. Use Svelte 5 runes only.
2. Call the API through `web/src/lib/api/client.ts` (`api.get/post/...`). Import
   API types type-only from `web/src/lib/api/types.ts` (`S['Name']`). Do not
   hand-roll `fetch` or parse errors differently.
3. Keep `ssr = false`, keyboard and screen-reader affordances, and TV-mode
   D-pad navigation with visible focus (`web/src/lib/tv.svelte.ts`,
   `web/src/lib/actions/spatial-focus.ts`).
4. Run `npm run check`, then `npm run build` — the API serves `web/dist`.
   Never edit or commit `web/dist`.
5. User-visible flow? Add or update a Playwright spec in `web/e2e/`.

**Stop condition:** `./scripts/verify.sh` passes and the rebuilt SPA shows the
change. A green type check alone is not enough.

## 6. Change playback or transcoding

1. Read [api.md](api.md) §3 and the [ADR index](../decisions/decisions.md),
   especially ADRs 055–072. These decisions are settled; do not re-litigate
   them without an explicit product decision.
2. Negotiation lives in `app/services/transcode/decision.py`. Command building
   in `app/services/transcode/builder.py`, session lifecycle in
   `app/services/transcode/session.py`. HLS routes are in `app/api/v1/hls.py`;
   direct byte-range streaming in `app/api/v1/stream.py`.
3. Use `asyncio.create_subprocess_exec` with an argument list. Never use a
   shell or string interpolation.
4. Test in `tests/integration/test_playback_info.py`, `test_hls_*.py`,
   `test_stream.py`, or `test_audio_transcode.py`. Mark hardware tests `vaapi`.
   The transcode session manager is a process singleton reset by the autouse
   fixture; do not bypass it.
5. Update the API reference when the playback contract changes.

**Stop condition:** `./scripts/verify.sh` passes and the affected playback path
(direct, HLS, audio) is covered by an integration test.

## 7. Add or change a plugin

1. Read [plugins](../guides/plugins.md) and ADRs 066, 075, and 076.
2. Capability contracts live in `app/core/plugins/`. Built-in plugins live in
   `plugins/`. Metadata providers implement
   `app/services/metadata/base.py`; shared construction goes through
   `app/services/metadata/factory.py`. Local metadata stays preferred; online
   providers are fallbacks.
3. Every process loads its own `PluginManager` at startup. The plugin must work
   in both `hearth api` and `hearth worker`.
4. Network calls belong in durable jobs, not in the request path. Test in
   `tests/integration/test_plugins_api.py` and with provider fakes from
   `tests/support.py`.

**Stop condition:** the plugin loads in both processes, its capability is
visible through the API, and `./scripts/verify.sh` passes.

## 8. Fix a bug or add a test

1. Reproduce first. Audits in [archive/audits](../archive/audits/) are leads
   only; verify each finding against current source before acting.
2. Pick the test layer with the map in [development.md](development.md):
   pure logic → `tests/unit`; DB or API → `tests/integration`; security
   invariant → `tests/security`; hardware → `vaapi`; container →
   `container_e2e`.
3. Write the regression test so it fails before the fix. Use fakes in
   `tests/support.py`; tests must not need network access or production
   providers.
4. Fix at the narrowest responsible layer. Keep surrounding behavior intact.

**Stop condition:** the regression test fails on the old code, passes on the
new code, and `./scripts/verify.sh` passes.

## Hard stops

- Do not read `docs/openapi.json` or `packages/client/src/schema.d.ts` whole.
  Use [endpoint-index.md](endpoint-index.md) and the `--check` scripts.
- Do not treat archived plans, phase history, or audits as active work.
- Do not edit `web/dist`; it is generated and gitignored.
- Do not add a separate broker, frontend server, or horizontal-scaling
  assumption.
