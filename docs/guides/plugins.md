# Plugin System Developer Guide

Senjya features a modular, in-process plugin subsystem inspired by Jellyfin Server. The plugin system decouples external metadata providers (TMDB, MusicBrainz, Open Library, Google Books) from core server logic and allows adding custom integrations—including notification dispatchers, client API adapters, and scrobblers. Built-in examples are the TMDB, MusicBrainz, Open Library, and Google Books plugins. External plugins, including Simkl, OPDS Feed, and Jellyfin Compatibility, live in the [senjya-plugins](https://github.com/syfq91/senjya-plugins) repository and are installed into the user plugins directory.

---

## 1. Overview & Architecture

### 1.1 Design Principles

- **In-Process Shared Runtime**: Plugins execute inside Senjya's Python runtime, sharing standard asynchronous infrastructure (`httpx`, `sqlalchemy`, `pydantic`, `fastapi`, `asyncio`).
- **Fault Isolation**: If a plugin fails during initialization or runtime calls, its status becomes `failed` without crashing Senjya or interrupting other plugins or background scan jobs.
- **Contract-Driven Manifests**: Every plugin declares its identity, version compatibility, entrypoint, capabilities, and configuration options through a declarative `plugin.json` manifest.
- **Dynamic Registry**: Capabilities such as metadata matching query the server's `MetadataRegistry` dynamically by media type and library-specific priority ordering.
- **Trust Model (Admin-Trusted Code Only)**: Plugins run in-process without a sandbox and receive full access to Senjya's runtime `settings` and database `sessionmaker`. Only install custom plugins from sources you trust. Manifest `entrypoint` values must be valid dotted Python module identifiers (`module:ClassName`) and must resolve within the plugin's own directory.

### 1.2 Directory Layout

Senjya scans two distinct directories for plugins:

| Location | Default Path | Purpose |
| :--- | :--- | :--- |
| **Built-in Plugins** | `<repo>/plugins/` (or `/app/plugins` in container) | Shipped with Senjya; read-only. |
| **Custom User Plugins** | `<data_dir>/plugins/` (or `/config/plugins` in container) | User-installed custom plugins on the persistent writable volume. |

Each plugin resides in its own subdirectory containing at minimum `plugin.json` and the Python entrypoint:

```text
plugins/
  my_plugin/
    plugin.json         # Manifest and JSON Schema definition
    plugin.py           # BasePlugin implementation entrypoint
    client.py           # Optional helper logic or HTTP clients
    vendor/             # Optional bundled pure-Python wheels / packages
```

---

## 2. Manifest Specification (`plugin.json`)

Every plugin directory must contain a valid `plugin.json` file conforming to the `PluginManifest` schema.

### 2.1 Manifest Schema Example

```json
{
  "id": "org.example.plugins.custommeta",
  "name": "Custom Metadata Provider",
  "version": "1.0.0",
  "description": "Enriches movie catalog with custom community metadata.",
  "author": "Community Contributor",
  "category": "Metadata",
  "min_senjya_version": "1.0.0",
  "entrypoint": "plugin:CustomMetaPlugin",
  "capabilities": [
    "metadata.movie"
  ],
  "config_schema": {
    "title": "CustomMetaConfig",
    "type": "object",
    "properties": {
      "api_key": {
        "title": "API Key",
        "type": "string",
        "description": "Authentication token for the metadata service.",
        "secret": true
      },
      "include_extras": {
        "title": "Include Extra Content",
        "type": "boolean",
        "default": false
      },
      "rate_limit_rps": {
        "title": "Requests per Second",
        "type": "integer",
        "default": 5,
        "minimum": 1,
        "maximum": 20
      }
    },
    "required": ["api_key"]
  }
}
```

### 2.2 Manifest Fields

| Field | Type | Description |
| :--- | :--- | :--- |
| `id` | `string` | Unique reverse-DNS identifier (e.g. `org.senjya.plugins.tmdb`). Must match `^[a-zA-Z0-9_.-]{3,64}$`. |
| `name` | `string` | Human-readable plugin name displayed in the UI. |
| `version` | `string` | Semantic version string (e.g. `1.0.0`). |
| `description` | `string` | Short summary of what the plugin does. |
| `author` | `string` | Author name or organization. |
| `category` | `string` | Category grouping (e.g. `Metadata`, `Notifications`, `Adapters`, `Scrobblers`). |
| `min_senjya_version`| `string` | Minimum required Senjya version for compatibility. |
| `entrypoint` | `string` | File and class name separated by a colon (`<module>:<ClassName>`). |
| `capabilities` | `list[str]` | List of capability identifiers provided by this plugin. |
| `config_schema` | `object` | Standard JSON Schema object describing user-configurable options. |

---

## 3. Plugin Base Classes & Lifecycle

### 3.1 Plugin Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Discovered: Parsed plugin.json
    Discovered --> Incompatible: min_senjya_version > Server
    Discovered --> Loading: Compatible
    Loading --> FAILED: Import or init exception
    Loading --> CONFIG_REQUIRED: Required config missing
    Loading --> ACTIVE: Initialized successfully
    ACTIVE --> DISABLED: Disabled via API/Admin
    DISABLED --> ACTIVE: Enabled via API/Admin
    ACTIVE --> [*]: Server shutdown (dispose)
```

1. **Discovery**: On server startup (or via `POST /api/v1/plugins/reload`), Senjya scans plugin directories, parses `plugin.json`, and verifies `min_senjya_version`.
2. **Import & Instantiation**: Loads the entrypoint class and instantiates it with `PluginContext`.
3. **Configuration**: Restores saved settings from SQLite `settings` table (`plugin.<id>`). If required fields are absent, plugin enters `CONFIG_REQUIRED` status.
4. **Initialization**: If enabled, `await plugin.initialize()` is called.
5. **Registration**: Active capabilities are registered into the server (e.g. `MetadataRegistry`).
6. **Disposal**: When disabled or on server shutdown, `await plugin.dispose()` is executed to cleanly release connections and background tasks. Hot reload (`POST /api/v1/plugins/reload`) only rescans the directories and loads newly discovered plugins; it does not dispose already-loaded instances or prune plugins deleted from disk — restart the process for those.

### 3.2 Base Classes

```python
from app.core.config import Settings
from app.core.plugins.base import BasePlugin, PluginContext, PluginStatus
from app.core.plugins.manifest import PluginManifest
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


class MyConfig(BaseModel):
    api_key: str = ""
    include_extras: bool = False


class MyPlugin(BasePlugin[MyConfig]):
    def __init__(self, context: PluginContext, manifest: PluginManifest) -> None:
        super().__init__(context, manifest)
        self.config = MyConfig()

    async def initialize(self) -> None:
        """Called once when plugin is loaded and enabled."""
        self.context.logger.info("Initializing MyPlugin")

    async def dispose(self) -> None:
        """Called when plugin is unloaded or disabled."""
        self.context.logger.info("Disposing MyPlugin")

    def apply_configuration(self, config_data: dict[str, Any]) -> None:
        """Called when configuration is loaded or updated."""
        self.config = MyConfig.model_validate(config_data)
```

---

## 4. Capability Contracts

### 4.1 Metadata Providers (`metadata.*`)

Metadata plugins subclass `MetadataPlugin` and implement search and detail methods:

```python
from app.core.plugins.base import MetadataPlugin
from app.services.metadata.base import (
    MovieMetadata,
    ProviderImage,
    SearchResult,
)


class CustomMoviePlugin(MetadataPlugin[MyConfig]):
    name = "custommeta"
    supported_media_types = ("movie",)

    @property
    def enabled(self) -> bool:
        return self.status == PluginStatus.ACTIVE

    async def search(self, query: str, year: int | None = None) -> list[SearchResult]:
        # Return candidate matches
        return [SearchResult(provider=self.name, provider_id="123", title=query, year=year)]

    async def fetch_details(self, provider_id: str) -> MovieMetadata | None:
        # Return full details for matched candidate
        return MovieMetadata(
            provider=self.name,
            provider_id=provider_id,
            title="Example Title",
            year=2024,
            overview="Description of media item",
        )

    async def fetch_images(self, provider_id: str) -> list[ProviderImage]:
        return []
```

### 4.2 Notification Services (`notification`)

```python
from app.core.plugins.base import NotificationPlugin, ServerEvent


class DiscordNotifierPlugin(NotificationPlugin[DiscordConfig]):
    async def on_event(self, event: ServerEvent) -> None:
        if event.event_type == "media.added":
            # Dispatch webhook notification
            await self._send_discord_message(event.payload)
```

Core queues one durable `notify.plugin` job per active `notification` plugin for discrete server events (`media.added`, `scan.completed`, `scan.failed`, `job.failed`, `playback.active`, `playback.paused`, `playback.stopped`), while high-frequency `playback.progress` ticks remain SSE-only. Outbound network calls run in `senjya worker` with retries and backoff, never in request handlers.

### 4.3 Scrobblers (`scrobbler`)

A scrobbler plugin reports watch-state changes to an external service. It may also expose its own account-linking router by combining `ScrobblerPlugin` with `ApiAdapterPlugin`.

```python
from datetime import datetime

from app.core.plugins.base import ScrobblerPlugin


class MyScrobbler(ScrobblerPlugin[MyConfig]):
    async def now_playing(self, user_id: str, item_id: str, position_seconds: float) -> None:
        return None  # Optional live playback reporting.

    async def scrobble(
        self,
        user_id: str,
        item_id: str,
        completed_at: datetime,
        *,
        watched: bool = True,
        source: str = "manual",
    ) -> None:
        # Push (watched=True) this watch event to, or remove
        # (watched=False) it from, the external service. `source` is
        # "playback" for an auto-watch and "manual" for a user toggle.
        ...
```

Core queues one durable `scrobble.plugin` job per active scrobbler on every watched/unwatched state change, so the outbound request runs in the worker and never in a request or SQLite transaction. The payload carries `source: "playback"` for an auto-watch and `"manual"` for a toggle. Repeating the same state enqueues nothing. The handler re-reads persisted plugin configuration before each call, so admin changes made through the API reach a worker that started earlier. The job calls `scrobble()` with the media item id, the transition time and the source. A plugin maps that item to its service using `MediaItem.type`, `provider_ids`, and the parent series for seasons and episodes. `now_playing()` is an optional hook with a no-op default; core does not call it today.

The external **Simkl** plugin (`senjya-plugins/simkl`, `org.senjya.plugins.simkl`) implements this contract. It uses AUTH V2 device authorization with per-user tokens stored under `simkl.token.<user_id>` in the `settings` table (never in plugin config, so secret masking and admin endpoints do not expose them), and pushes to `/sync/history` or `/sync/history/remove`. Per-user mirroring settings live under `simkl.settings.<user_id>` and are exposed by `GET`/`PUT /api/v1/simkl/settings` and by the Sync settings form on the user's Profile page: `scrobble_movies`, `scrobble_shows`, `sync_watched_marks` and `min_length_minutes`. Manual toggles honour those settings; a season or series unmark is skipped so it cannot wipe a Simkl show history. Items with no external ID are sent with title and year for Simkl to resolve, and episodes carry their own TVDB/AniDB IDs. A token Simkl rejects is cleared, and HTTP 409 is treated as an already-recorded watch.

The plugin also imports Simkl history into Senjya. It implements both `task` and `scheduled`: `GET`/`PUT /api/v1/simkl/settings` control `auto_import` and `auto_import_hours` (also editable on the Profile page), and `POST /api/v1/simkl/import`, `/import/reset`, `/import/check` and `GET /api/v1/simkl/import/status` manage manual runs. Imports read `/sync/activities` and `/sync/all-items`, match entries by external ID or episode coordinates, and only mark items played. Per-user cursors live under `simkl.import.<user_id>` in the `settings` table.

### 4.4 Background Tasks and Schedulers (`task`, `scheduled`)

A plugin that needs durable background work can combine `TaskPlugin` with the `task` capability. Core registers one `plugin.task` job with payload `plugin_id`, `task`, `user_id` and `options`; its worker handler calls `run_task()`. `enqueue_plugin_task()` skips an identical pending job, so callers can enqueue from a request or a periodic tick without duplicates.

A plugin with periodic work adds `ScheduledPlugin` and the `scheduled` capability. The standalone `senjya worker` starts one `run()` loop per such plugin; each `tick()` runs every `poll_seconds` (300 by default) and can enqueue `plugin.task` jobs. Scheduled loops do not run in the API process — including the embedded worker (`SENJYA_EMBED_WORKER=true`, the Compose default), which starts only the job worker, scan scheduler, and watcher. Deployments relying on scheduled plugins must run a standalone `senjya worker`.

```python
class MyPlugin(ScrobblerPlugin[MyConfig], TaskPlugin[MyConfig], ScheduledPlugin[MyConfig]):
    poll_seconds = 300

    async def tick(self) -> None: ...

    async def run_task(
        self, name: str, user_id: str, options: dict[str, Any] | None = None
    ) -> None:
        if name == "import":
            ...
```

### 4.5 Client API Adapters (`api.router`)

Senjya mounts routers from active `ApiAdapterPlugin` implementations directly on the FastAPI app at process startup. Reloading plugins does not mount routers from newly discovered adapters; restart the process to pick those up. For example, the external **Jellyfin Compatibility** plugin (`senjya-plugins/jellyfin`, `org.senjya.plugins.jellyfin`) uses this contract to expose Senjya libraries, playback, artwork, and user state to Jellyfin clients.

```python
from app.core.plugins.base import ApiAdapterPlugin
from fastapi import APIRouter


class SubsonicShimPlugin(ApiAdapterPlugin[SubsonicConfig]):
    def get_router(self) -> APIRouter:
        router = APIRouter(prefix="/rest", tags=["Subsonic API"])

        @router.get("/ping.view")
        async def ping():
            return {"subsonic-response": {"status": "ok", "version": "1.16.1"}}

        return router
```

### 4.6 External URLs (`external.url`)

A plugin that contributes links for catalog items subclasses `ExternalUrlPlugin` and implements `get_external_urls(item)`, returning dicts with `name` and `url` keys. Core calls it from `GET /api/v1/items/{item_id}/external-urls` for every active plugin declaring the `external.url` capability; a plugin whose hook raises is logged and skipped. Plugins written before the base class existed may instead define `get_external_urls` duck-typed — core still calls that shape.

```python
from typing import Any

from app.core.plugins.base import ExternalUrlPlugin


class MyLinksPlugin(ExternalUrlPlugin[MyConfig]):
    def get_external_urls(self, item: Any) -> list[dict[str, str]]:
        if not item.provider_ids.get("tmdb"):
            return []
        return [
            {"name": "TMDB", "url": f"https://www.themoviedb.org/movie/{item.provider_ids['tmdb']}"}
        ]
```

---

## 5. Dependency Vendoring (Option 4A)

Senjya enforces a read-only root filesystem in container deployments for security. Therefore, plugins must **not** invoke `pip install` at runtime.

Instead, pure-Python dependencies can be vendored directly in the plugin directory under `vendor/`:

```text
plugins/
  my_plugin/
    plugin.json
    plugin.py
    vendor/
      some_library/
        __init__.py
```

When `PluginManager` discovers the plugin, `<plugin_dir>/vendor` is automatically prepended to `sys.path`.

---

## 6. Configuration & Secret Masking

### 6.1 Secret Fields
Properties in `config_schema` annotated with `"secret": true` are treated as sensitive credentials (API keys, passwords, tokens).
- When clients fetch `/api/v1/plugins/{id}/config`, secrets are masked to their last four characters (e.g. `…abcd`; values of four characters or fewer become `****`).
- When updating via `PUT /api/v1/plugins/{id}/config`, submitting the unchanged masked value preserves the existing secret. Submitting an empty string `""` clears the secret.
- Configuration and initialization failures exposed in plugin status and logs are sanitized: validation summaries omit submitted values, and secret configuration values are redacted before errors are stored or logged.

### 6.2 Per-Library Provider Priorities
Operators can customize metadata provider priority on a per-library basis. While `LocalProvider` always parses local NFO/OPF files first, the ordering of remote online plugins can be customized per library (e.g., Manga libraries prioritizing AniList over Google Books). There is no admin endpoint for this yet; the order is read from the `settings` table at key `library.<library_id>.metadata_providers` as a JSON list of provider names (e.g. `["googlebooks", "openlibrary"]`), with unlisted providers keeping registration order. Deleting the row restores the default order.

---

## 7. Administrative API & Web UI

### 7.1 REST API

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/plugins` | List all discovered plugins with runtime statuses. |
| `GET` | `/api/v1/plugins/{plugin_id}` | Retrieve detailed manifest and configuration schema. |
| `GET` | `/api/v1/plugins/{plugin_id}/config` | Retrieve current plugin configuration (secrets masked). |
| `PUT` | `/api/v1/plugins/{plugin_id}/config` | Save updated configuration; triggers runtime reconfiguration. |
| `POST`| `/api/v1/plugins/{plugin_id}/enable` | Enable plugin and register active capabilities. |
| `POST`| `/api/v1/plugins/{plugin_id}/disable` | Disable plugin and unregister capabilities. |
| `POST`| `/api/v1/plugins/reload` | Rescan plugin directories from disk, dispose removed plugins, and load newly discovered plugins (does not mount new adapter routers; restart for those). |

### 7.2 Web UI

Administrators can navigate to **Admin -> Plugins** (`/admin/plugins`) to:
- View status chips (`Active`, `Disabled`, `Config Required`, `Failed`).
- Toggle plugins on or off with a single click.
- Launch the schema-driven configuration dialog to update credentials and preferences.
- Trigger hot-reloading from disk.

---

## 8. Future Work: Media Segments (Phase 2)

Phase 1 derives typed media segments (`intro`, `outro`, `recap`, `preview`, `commercial`) directly in core from embedded `ffprobe` chapter titles (`app/services/media/segments.py`) and exposes them on `PlaybackInfoResponse.segments`.

Phase 2 would extend the plugin system to support external or analysis-based segment providers (such as crowd-sourced timestamp databases or audio fingerprinting):
- Add a `SegmentPlugin` base class in `app/core/plugins/base.py` (with capability e.g. `segments.video`) that accepts a media item/file and returns typed `[start_seconds, end_seconds]` ranges.
- Persist discovered segments in a `media_segments` table (with provider provenance) via an Alembic migration and run segment discovery in durable worker jobs rather than in the `playback-info` request path.
- Merge or prioritize plugin-supplied segments with core's chapter-title classifier when building `PlaybackInfoResponse.segments`.
