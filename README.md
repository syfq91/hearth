# Hearth

**Your media, your server.** Hearth turns the folders of movies, TV shows,
music, books, and comics on your own hardware into a fast, good-looking web app
for the whole household. Your files stay on your hardware, and there is no
subscription.

It runs as a single Docker container, works on a spare PC, NAS, or home server,
and falls back to CPU transcoding when there is no GPU.

## What you get

- **Movies and TV** — a modern player with resume, subtitle and audio-track
  selection, next-episode prompts, and high-quality SSA/ASS subtitle rendering.
- **Music** — queue playback with album artwork and optional
  [ListenBrainz](https://listenbrainz.org/) scrobbling from your profile.
- **Books and comics** — read EPUB, PDF, and CBZ/CBR in the browser. Reading
  position syncs between your devices.
- **Simkl sync** — an optional external plugin from the
  [hearth-plugins](https://github.com/syfq91/hearth-plugins) repository pushes
  watched movies and TV episodes to your Simkl account, with per-user device
  linking.
- **A living-room mode** — a 10-foot TV interface with D-pad and arrow-key
  navigation for smart TVs and media PCs.
- **A place for everyone** — separate accounts, per-user watch and reading
  progress, favorites, and per-library access.
- **Unified search** — find anything across every library at once.
- **Extensible plugin system** — decoupled online metadata providers
  (TMDB, MusicBrainz, Open Library, Google Books), external notification
  integrations, and client API adapters (including a Jellyfin compatibility
  plugin from the [hearth-plugins](https://github.com/syfq91/hearth-plugins)
  repository) managed from the web dashboard.
- **Simple administration** — add libraries, scan, configure plugins,
  fix unmatched metadata, and watch active transcodes and jobs.

The homepage keeps your unfinished media one click away with **Continue
watching** and **Continue reading** rows.

## Quick start

You need Docker with Compose v2 and a folder containing your media.

1. **Point Hearth at your media.** Copy the example environment file and set
   `MEDIA_DIR` to your library folder:

   ```bash
   cp .env.example .env
   # edit .env: MEDIA_DIR=/path/to/your/media
   ```

2. **Start it.**

   ```bash
   docker compose --env-file .env -f docker/compose.yaml up -d
   ```

3. **Open `http://localhost:8000`.** The setup wizard asks you to create the
   first administrator account. There are no default credentials.

> **No GPU?** Comment out the `devices` and `group_add` blocks in
> `docker/compose.yaml` before starting, or Docker will fail to find the render
> device. Hearth then transcodes on the CPU automatically.

> **Using a GPU?** Intel QuickSync works out of the box with the default
> compose configuration — see [Hardware Transcoding](docs/guides/hardware-transcoding.md).

## Add your library

1. Sign in and open **Admin → Libraries**.
2. Choose **Add library**, pick a type (Movies, TV shows, Music, or Books) and
   a folder inside `/media`, then save.
3. Press **Scan** and follow progress on the admin overview.

Hearth understands common file and folder naming, embedded tags, and local
`.nfo` / `metadata.opf` files (an OPF named after an individual book, such as
`Dune.opf` for `Dune.epub`, is also read) plus sidecar artwork. Comics can use a
ComicInfo sidecar named after the archive, such as `Watchmen #1.xml` for
`Watchmen #1.cbz`. Online metadata is provided by modular plugins: music comes
from MusicBrainz, books from Open Library and Google
Books, and movies and TV from TMDB. Plugins can be configured and toggled from
**Admin → Plugins**; their settings are stored in the database.
See [Plugins](docs/guides/plugins.md) and [Configuration](docs/guides/configuration.md).

## Everyday use

- The **player** remembers where you stopped on every device and offers
  alternate audio tracks and subtitles.
- **Books** reopen at your last page or comic frame, even if you switch devices.
- **TV mode** gives a remote-friendly layout; turn it on from the account menu.
- **Search** matches titles and cast names across every library at once.
- **Favorites** are per user and appear as a shelf on the home screen.

## Hardware acceleration

Hearth probes the GPU at startup and uses VA-API when available:

- **Intel** (8th Gen and newer QuickSync) works with the default Compose configuration.
- **CPU-only** or non-Intel hosts need no configuration beyond removing the device mapping;
  software `libx264` is the automatic fallback.

Drivers, permissions, render GIDs, and verification commands are covered in the
[Hardware Transcoding Guide](docs/guides/hardware-transcoding.md).

## Running it long-term

- **Update:** `docker compose -f docker/compose.yaml pull` then
  `docker compose -f docker/compose.yaml up -d`. Migrations run automatically.
- **Back up:** use the `hearth backup` command or
  `POST /api/v1/admin/backup`; see
  [Backup and Upgrade](docs/guides/backup-and-upgrade.md). Back up `/config`, which
  holds the database and signing secret.
- **Put it behind TLS:** ready-made Caddy, Traefik, and Nginx examples are in
  [Reverse Proxy](docs/guides/reverse-proxy.md).
- **Something broken?** Start with [Troubleshooting](docs/guides/troubleshooting.md).

## Documentation

The [documentation index](docs/README.md) lists every guide, design note, and
reference document in the repository.

| Guide | What it covers |
| --- | --- |
| [Configuration](docs/guides/configuration.md) | Environment variables, secrets, data locations |
| [Hardware Transcoding](docs/guides/hardware-transcoding.md) | GPU setup, VAAPI drivers, render GIDs |
| [Backup and Upgrade](docs/guides/backup-and-upgrade.md) | Backups, restores, upgrades, rollback |
| [Reverse Proxy](docs/guides/reverse-proxy.md) | TLS and streaming through Caddy, Traefik, Nginx |
| [Troubleshooting](docs/guides/troubleshooting.md) | Playback, scanning, permissions, database locks |
| [Plugins](docs/guides/plugins.md) | Plugin system overview and developer guide |
| [API Reference](docs/development/api.md) | REST API, authentication, playback contract, examples |
| [Development](docs/development/development.md) | Running from source, tests, generated artifacts |
| [Architecture](docs/development/architecture.md) | Runtime topology and module layout |
| [Decisions](docs/decisions/decisions.md) | Architecture decision records |
| [Performance Audit](docs/archive/audits/performance-audit.md) | Historical performance review, benchmarks, and resolutions |
| [Implementation Plan (archive)](docs/archive/plan.md) | Historical phased architecture and agent implementation plan |
| [Changelog](CHANGELOG.md) | Release history |
| [Attribution](docs/attribution.md) | TMDB and third-party notices |

## Development

Source setup, the test and lint commands, and how to regenerate the OpenAPI
schema are in the [Development Guide](docs/development/development.md). The short version:
`uv sync`, `uv run hearth api --reload`, and `uv run pytest`.

## License

MIT. See [LICENSE](LICENSE).
