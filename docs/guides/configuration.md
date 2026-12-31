# Configuration Reference

Hearth is configured with environment variables. Every app setting uses the
`HEARTH_` prefix and can be supplied through your shell or a `.env` file the
process reads. Values are read once at process start, so restart after
changing them.

In the Compose deployment, the host `.env` file only feeds Compose
interpolation for the variables `docker/compose.yaml` names: `HEARTH_ENV`,
`HEARTH_LOG_LEVEL`, `HEARTH_EMBED_WORKER`, `HEARTH_METRICS_ENABLED`,
`HEARTH_TRUST_PROXY_HEADERS`, `HEARTH_MAX_REQUEST_BODY_BYTES`, the
`HEARTH_TRICKPLAY_*` tuning variables, and the Compose-only variables listed
under [Compose-only variables](#compose-only-variables) below. Any other `HEARTH_*`
variable set in that `.env` file is silently ignored by the container; pass it
with `docker run -e` or add a passthrough line to `compose.yaml` instead.

List-valued settings (for example `HEARTH_CORS_ORIGINS`) are parsed as JSON,
e.g. `HEARTH_CORS_ORIGINS='["https://media.example.com"]'`.

The complete, authoritative list lives in `app/core/config.py`; this page
documents every `HEARTH_*` setting, grouped from everyday to advanced.

## Core

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_ENV` | `development` | `development`, `production`, or `testing` (Compose defaults to `production`) |
| `HEARTH_HOST` / `HEARTH_PORT` | `0.0.0.0` / `8000` | API bind address (container port; Compose publishes it as `HEARTH_HTTP_PORT`, see below) |
| `HEARTH_LOG_LEVEL` | `INFO` | Log verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |
| `HEARTH_METRICS_ENABLED` | `false` | Serve Prometheus text at `GET /metrics` (no auth; keep it off proxied/public surfaces) |
| `HEARTH_BUILD` | unset | Optional build or pre-release identifier exposed on `/api/v1/health` and `/api/v1/version` |
| `HEARTH_COMMIT` | unset | Optional source commit SHA exposed on `/api/v1/version` |
| `HEARTH_DATA_DIR` | `/config` | Persistent application data (secret, plugins). The database follows `HEARTH_DB_PATH` instead — set both to relocate everything |
| `HEARTH_IMAGE_CACHE_DIR` | `/data/cache/images` | Cached artwork originals and variants |
| `HEARTH_COMIC_CACHE_DIR` | `/data/cache/comics` | Extracted and resized comic pages |
| `HEARTH_BACKUP_DIR` | `/data/backups` | Default directory for generated backup archives |
| `HEARTH_DB_PATH` | `/config/hearth.db` | SQLite database file (independent of `HEARTH_DATA_DIR`) |
| `HEARTH_DB_POOL_SIZE` | `5` | SQLite async connection pool size |
| `HEARTH_DB_MAX_OVERFLOW` | `10` | Maximum overflow connections above pool size |
| `HEARTH_MEDIA_DIR` | `/media` | Root that library paths are validated against |
| `HEARTH_TRANSCODE_DIR` | `/transcode` | Scratch space for transcoding sessions (tmpfs in Compose) |
| `HEARTH_TRICKPLAY_DIR` | `/data/trickplay` | Persistent sprite cache |
| `HEARTH_EMBED_WORKER` | `false` | Run the background worker inside the API process; Compose sets `true` |
| `HEARTH_CORS_ORIGINS` | `["*"]` | Allowed browser origins for the API |
| `HEARTH_TRUST_PROXY_HEADERS` | `false` | Honor `X-Forwarded-For`; enable only behind a trusted reverse proxy |
| `HEARTH_MAX_ENABLED_USERS` | `15` | Maximum number of enabled accounts |

## Security and sessions

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_SECRET_KEY` | generated in `/config` | Signing key for access and media tokens |
| `HEARTH_ACCESS_TOKEN_MINUTES` | `15` | Access-token lifetime |
| `HEARTH_REFRESH_TOKEN_DAYS` | `30` | Refresh-token lifetime |
| `HEARTH_MEDIA_TOKEN_SECONDS` | `21600` | Media URL token lifetime (6 hours) |
| `HEARTH_PASSWORD_MIN_LENGTH` | `8` | Minimum password length |
| `HEARTH_LOGIN_RATE_LIMIT_ATTEMPTS` | `5` | Failed logins allowed per window |
| `HEARTH_LOGIN_RATE_LIMIT_WINDOW_SECONDS` | `60` | Login throttling window |
| `HEARTH_MAX_REQUEST_BODY_BYTES` | `52428800` | Request body cap (50 MiB) |

If `HEARTH_SECRET_KEY` is not set, a random secret is generated once and stored
in `HEARTH_DATA_DIR/secret_key` with mode `0600`. Back it up with the database:
without it, existing sessions and media URLs become invalid after a restore.

## Library scanning

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_SCAN_INTERVAL_HOURS` | `6` | Automatic rescan interval |
| `HEARTH_SCAN_SCHEDULER_ENABLED` | `true` | Periodically queue scans for due libraries |
| `HEARTH_SCAN_WATCH_ENABLED` | `true` | Watch library roots and rescan after file changes |
| `HEARTH_SCAN_WATCH_DEBOUNCE_SECONDS` | `10` | Quiet period before a change triggers a scan |
| `HEARTH_SCAN_MISSING_GRACE_HOURS` | `24` | Grace period before a file that disappeared is removed from the catalog |
| `HEARTH_SCAN_MASS_DELETE_THRESHOLD` | `0.30` | Fraction of a library that may disappear before a scan aborts as a safeguard |
| `HEARTH_SCAN_MASS_DELETE_MIN_FILES` | `10` | Minimum file count before the mass-delete guard applies |

## Metadata

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_METADATA_MATCH_THRESHOLD` | `0.80` | Minimum confidence for an automatic match |
| `HEARTH_MUSIC_GENRE_SOURCE` | `prefer_file` | Album genres: `provider` (MusicBrainz only), `file` (embedded tags only), or `prefer_file` (tags, provider fallback) |
| `HEARTH_MUSICBRAINZ_USER_AGENT` | `HearthMediaServer/0.1.0 ( https://github.com/hearth-media/hearth )` | `User-Agent` sent to MusicBrainz; set a reachable contact address |
| `HEARTH_LISTENBRAINZ_ENABLED` | `true` | ListenBrainz scrobbling support |

Online metadata providers (TMDB, MusicBrainz, Open Library, Google Books) are
plugins. Configure their API keys and enabled state under **Admin → Plugins**;
that configuration is persisted in the database and is not read from
environment variables. (Provider base URLs, timeouts, and cache TTLs are still
`HEARTH_*` settings in `app/core/config.py`.) TMDB items stay `pending` until
its API key is set in the plugin configuration.

Local `.nfo` files, `metadata.opf` files, embedded tags, and sidecar artwork are
always preferred over online providers. For books, an OPF named after the book
file (for example `Dune.opf` alongside `Dune.epub`) is used for that specific
book, which lets multiple books share one folder; `metadata.opf` remains the
fallback for books without a matching sidecar. For comics, a ComicInfo sidecar
named after the archive (for example `Watchmen #1.xml` alongside
`Watchmen #1.cbz`) overrides embedded ComicInfo for that file and takes
precedence over OPF sidecars. ComicInfo `<Manga>` tags (`Yes` /
`YesAndRightToLeft` → `rtl`, `No` → `ltr`) set the book's reading direction and
initialize the comic reader accordingly. Hearth also reads ComicInfo v2.1
`Publisher`, `LanguageISO`, `GTIN` (as ISBN), `Year`/`Month`/`Day`, `Genre`,
`CommunityRating` (scaled `0–5` → `0–10`), `AgeRating` (mapped for parental
controls), `Volume`, `Count`, and `Pages` (`FrontCover` cover selection,
`Deleted` page filtering, `DoublePage` spread hints, and `Bookmark` jump
markers). Running **Refresh metadata** overwrites existing book and comic
fields whenever the refreshed sidecar or provider supplies a non-empty value
(matching movie and series behavior; omitted or blank fields keep their
existing values). Artwork downloads are restricted to an allowlist
(`HEARTH_IMAGE_ALLOWED_HOSTS`, default `image.tmdb.org`, `coverartarchive.org`,
`archive.org`, `covers.openlibrary.org`, `books.google.com`) and capped by
size; see `app/core/config.py` for the image and provider timeouts.

Album genres follow `HEARTH_MUSIC_GENRE_SOURCE` (also editable under
**Admin → General & Metadata**). With the default `prefer_file`, genres are the
union of the embedded genre tags across an album's tracks, falling back to the
metadata provider (MusicBrainz) when no track carries a tag. `file` uses tags
only and clears provider-sourced genres; `provider` keeps the old
MusicBrainz-only behaviour. Changing the setting backfills every album once on
the library's next scan, and later tag edits on an already-matched album are
picked up on the following scan.

The **Admin → Plugins** tab stores each provider's API key and enabled state in
the database. Both the API and the worker read plugin configuration, so changes
are picked up without a restart. MusicBrainz and Open Library do not require API
keys.

## Plugins

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_PLUGINS_DIR` | derived: `<data_dir>/plugins` (`/config/plugins` by default) | Root directory for user-installed custom plugins |
| `HEARTH_BUILTIN_PLUGINS_DIR` | derived: `/app/plugins` if present, else `./plugins` | Root directory for built-in plugins |

## Playback and transcoding

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_RENDER_DEVICE` | `/dev/dri/renderD128` | VA-API render node |
| `HEARTH_TRANSCODE_FORCE_SOFTWARE` | `false` | Ignore the GPU and always use `libx264` |
| `HEARTH_TRANSCODE_COMPLEX_SUBTITLES` | `false` | Burn in complex subtitles (`.ass`, `.ssa`, PGS, VobSub) server-side instead of sending ASS/SSA to clients |
| `HEARTH_TRANSCODE_MAX_HW_SESSIONS` | `4` | Concurrent hardware transcode sessions |
| `HEARTH_TRANSCODE_MAX_SW_SESSIONS` | `4` | Concurrent software transcode sessions |
| `HEARTH_TRANSCODE_IDLE_TIMEOUT_SECONDS` | `60` | Stop an idle transcode session after this delay |
| `HEARTH_TRANSCODE_FIRST_SEGMENT_TIMEOUT_SECONDS` | `30` | Max wait time for initial/seek segment production |
| `HEARTH_TRANSCODE_SEGMENT_WAIT_TIMEOUT_SECONDS` | `10` | Bounded wait time for individual HLS segment delivery |
| `HEARTH_TRANSCODE_SEGMENT_DURATION_SECONDS` | `4` | Target segment duration in seconds |
| `HEARTH_TRANSCODE_FIRST_SEGMENT_DURATION_SECONDS` | `2` | Shorter opening segment for video transcodes (startup latency); `0` or >= segment duration disables it |
| `HEARTH_TRANSCODE_VAINFO_TIMEOUT_SECONDS` | `15` | Deadline for `vainfo`; a timeout marks the probe inconclusive and triggers a retry |
| `HEARTH_TRANSCODE_TEST_ENCODE_TIMEOUT_SECONDS` | `15` | Deadline for each hardware encoder smoke test |
| `HEARTH_TRANSCODE_CAPABILITY_PROBE_TIMEOUT_SECONDS` | `20` | Overall budget for one probe; expiry marks it inconclusive and schedules a retry |
| `HEARTH_TRANSCODE_CAPABILITY_PROBE_RETRIES` | `3` | Background re-probes after an inconclusive hardware probe (0 disables retries) |
| `HEARTH_TRANSCODE_CAPABILITY_PROBE_RETRY_DELAY_SECONDS` | `5` | Base delay between probe retries; attempt *n* waits *n* x this value |
| `HEARTH_WATCHED_THRESHOLD` | `0.90` | Fraction of an item that counts as watched |
| `HEARTH_PLAYBACK_SESSION_GAP_SECONDS` | `300` | Gap after which playback activity counts as a new session |
| `HEARTH_STREAM_CHUNK_BYTES` | `524288` | Direct-play read size (512 KiB) |
| `HEARTH_SUBTITLE_MAX_BYTES` | `4194304` | Maximum size of a served subtitle file (4 MiB) |
| `HEARTH_TRANSCODE_AUDIO_BITRATE_KBPS` | `192` | Audio bitrate ceiling for transcoded audio (derived caps can lower it) |
| `HEARTH_TRICKPLAY_ENABLED` | `false` | Generate hover-preview sprites on demand and expose them in `playback-info` |
| `HEARTH_TRICKPLAY_INTERVAL_SECONDS` | `10` | Seconds between sprite frames (1-120) |
| `HEARTH_TRICKPLAY_MAX_FRAMES` | `100` | Maximum frames per sprite (1-1000); longer files are skipped |
| `HEARTH_TRICKPLAY_CONCURRENCY` | `1` | In-process cap on simultaneous sprite generation (1-4) |
| `HEARTH_TRICKPLAY_DISK_BUDGET_MB` | `512` | Soft cap on total bytes under `HEARTH_TRICKPLAY_DIR` before new work (16-8192) |
| `HEARTH_TRICKPLAY_FRAME_WIDTH` | `320` | Sprite frame width in pixels (64-640) |
| `HEARTH_TRICKPLAY_FRAME_HEIGHT` | `180` | Sprite frame height in pixels (64-640) |
| `HEARTH_TRICKPLAY_COLUMNS` | `10` | Sprite grid columns (1-20) |

Sprites live under `HEARTH_TRICKPLAY_DIR/{file_id}/` and are keyed by the
file's `partial_hash` plus the configured interval. They are regenerated if
either changes. The default is `/data/trickplay` on the persistent `/data`
volume, so sprites survive restarts without enlarging `/config`. Generation is
a durable `trickplay.generate` job; playback does not wait for it, and the plain
time tooltip is used until a sprite exists.

Session caps and the idle timeout can also be adjusted at runtime from
**Admin → Transcoding**. Runtime changes are not written to disk and reset when
the container restarts; set the environment variables to make them permanent.

## Advanced settings

Defaults are sane for the Compose deployment; change these only for mirrors,
proxies, air-gapped networks, or hardware tuning. (In Compose, pass them with
`docker run -e` or a passthrough line in `compose.yaml` — see the note at the
top of this page.)

**External binaries**

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_FFMPEG_BINARY` | `ffmpeg` | ffmpeg executable for transcoding |
| `HEARTH_FFPROBE_BINARY` | `ffprobe` | ffprobe executable for media probing |
| `HEARTH_FFPROBE_TIMEOUT_SECONDS` | `30` | Per-file probe deadline |
| `HEARTH_FFPROBE_CONCURRENCY` | `4` | Parallel probes during scans |
| `HEARTH_VAINFO_BINARY` | `vainfo` | VA-API probe executable |

**Token validation**

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_JWT_ISSUER` | `hearth` | Expected `iss` claim on access tokens; changing it invalidates existing tokens |
| `HEARTH_JWT_AUDIENCE` | `hearth-api` | Expected `aud` claim on access tokens; changing it invalidates existing tokens |
| `HEARTH_JWT_LEEWAY_SECONDS` | `2` | Clock-skew allowance when validating token times |

**Background jobs**

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_JOB_POLL_INTERVAL` | `1.0` | Seconds between job-table polls in the worker |
| `HEARTH_JOB_WORKER_CONCURRENCY` | `4` | Global cap on concurrently running jobs (per-type caps also apply) |
| `HEARTH_JOB_RETRY_BASE_SECONDS` | `2.0` | First retry delay; failed jobs back off exponentially from here |
| `HEARTH_JOB_RETRY_MAX_SECONDS` | `300.0` | Retry-delay ceiling |

**Scan watcher and scheduler tuning**

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_SCAN_WATCH_REFRESH_SECONDS` | `60` | How often the watcher re-reads library roots |
| `HEARTH_SCAN_SCHEDULER_WAKE_SECONDS` | `30` | Scheduler tick interval |

**Metadata matching retries**

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_METADATA_RETRY_BASE_HOURS` | `6` | First retry delay for a failed match attempt (backs off exponentially) |
| `HEARTH_METADATA_RETRY_MAX_HOURS` | `72` | Match-retry delay ceiling |
| `HEARTH_METADATA_UNMATCHED_RETRY_HOURS` | `24` | Hours before an unmatched item is retried against providers |

**Provider endpoints** (consumed by the built-in plugins; API keys and
enabled state live in plugin configuration, not here)

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_TMDB_BASE_URL` | `https://api.themoviedb.org/3` | TMDB API root |
| `HEARTH_TMDB_IMAGE_BASE_URL` | `https://image.tmdb.org/t/p` | TMDB image CDN root |
| `HEARTH_TMDB_TIMEOUT_SECONDS` | `10` | TMDB request timeout |
| `HEARTH_TMDB_CACHE_TTL_HOURS` | `168` | TMDB response cache lifetime |
| `HEARTH_TMDB_MIN_INTERVAL_SECONDS` | `0.05` | Minimum spacing between TMDB requests |
| `HEARTH_MUSICBRAINZ_BASE_URL` | `https://musicbrainz.org/ws/2` | MusicBrainz API root |
| `HEARTH_MUSICBRAINZ_TIMEOUT_SECONDS` | `10` | MusicBrainz request timeout |
| `HEARTH_MUSICBRAINZ_RATE_LIMIT_SECONDS` | `1` | Minimum spacing between MusicBrainz requests |
| `HEARTH_MUSICBRAINZ_CACHE_TTL_HOURS` | `168` | MusicBrainz response cache lifetime |
| `HEARTH_COVER_ART_ARCHIVE_BASE_URL` | `https://coverartarchive.org` | Cover Art Archive root for album artwork |
| `HEARTH_LISTENBRAINZ_BASE_URL` | `https://api.listenbrainz.org` | ListenBrainz API root |
| `HEARTH_OPENLIBRARY_BASE_URL` | `https://openlibrary.org` | Open Library API root |
| `HEARTH_OPENLIBRARY_COVERS_BASE_URL` | `https://covers.openlibrary.org` | Open Library covers CDN root |
| `HEARTH_GOOGLE_BOOKS_BASE_URL` | `https://www.googleapis.com/books/v1` | Google Books API root |

**Image pipeline**

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_IMAGE_DOWNLOAD_TIMEOUT_SECONDS` | `20` | Artwork download deadline |
| `HEARTH_IMAGE_MAX_DOWNLOAD_BYTES` | `20971520` | Maximum artwork download size (20 MiB) |
| `HEARTH_IMAGE_VARIANT_QUALITY` | `82` | JPEG/WebP quality for resized variants (1-100) |
| `HEARTH_IMAGE_BLURHASH_COMPONENTS` | `4` | BlurHash components per axis for placeholder generation |
| `HEARTH_IMAGE_PROCESS_WORKERS` | `2` | Image-processing worker processes |

## Container filesystem

The image itself runs as UID/GID 1000. The Compose deployment adds a read-only
root filesystem, all capabilities dropped, `no-new-privileges`, and the host
render GID (default `105`, set `RENDER_GID` to your host's) as a supplementary
group. Only these paths are writable:

| Path | Mount | Contents |
| --- | --- | --- |
| `/config` | named volume `hearth-config` | SQLite database, generated secret, plugins; keep in backups |
| `/data` | named volume `hearth-data` | Trickplay sprites, artwork/comic caches, backup archives; regenerable or disposable |
| `/transcode` | tmpfs, `size=4g,mode=1777` | In-progress transcode segments, extracted subtitle/font scratch (safe to lose) |
| `/tmp` | tmpfs, `size=64m` | Short-lived working files |

Media is mounted read-only. Library paths added in Hearth must resolve inside
`HEARTH_MEDIA_DIR`.

## Compose-only variables

These are not app settings; `docker/compose.yaml` interpolates them on the
host. They only take effect through Compose (or an equivalent `docker run`).

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEARTH_HTTP_PORT` | `8000` | Host port published by Compose. The container always listens on `HEARTH_PORT` (default `8000`); this variable only changes the host side |
| `MEDIA_DIR` | `/srv/media` | Host media directory mounted read-only at `/media` |
| `RENDER_DEVICE` | `/dev/dri/renderD128` | Host VA-API render node passed into the container at the same path |
| `RENDER_GID` | `105` | Host render group GID added as a supplementary group |
| `TZ` | `UTC` | Container timezone (passed to the process environment) |

## Related guides

- [Hardware Transcoding](hardware-transcoding.md) — GPU drivers, render GIDs, verification
- [Backup and Upgrade](backup-and-upgrade.md) — what `/config` holds and how to restore it
- [Reverse Proxy](reverse-proxy.md) — TLS, streaming, and SSE through Caddy, Traefik, or Nginx
- [Troubleshooting](troubleshooting.md) — permission, playback, and database-lock issues
