# Senjya Media Server: API Reference

This document provides a comprehensive guide to the Senjya REST API (`/api/v1`), including core conventions, authentication flows, the playback-info decision engine contract, streaming lifecycles, and event streaming.

---

## 1. General Conventions

- **Base URL**: All native API endpoints are prefixed with `/api/v1`.
- **Identifiers**: IDs are time-sortable UUIDv7 strings (36 characters), ensuring natural chronological ordering.
- **Timestamps**: All timestamps in requests and responses are ISO 8601 strings in UTC (`YYYY-MM-DDTHH:MM:SS.ffffffZ` or with `+00:00` offset).
- **Error Responses**: All HTTP errors return a standardized JSON envelope:
  ```json
  {
    "error": {
      "code": "item_not_found",
      "message": "Item not found",
      "details": {}
    }
  }
  ```
- **Correlation ID**: Every HTTP response echoes `X-Request-ID`. Clients may optionally provide an incoming `X-Request-ID` header matching `^[A-Za-z0-9._-]{1,64}$`.
- **Request Size Limit**: Request bodies are capped at 50 MiB by default. Exceeding this returns HTTP 413 (`payload_too_large`).
- **CORS**: Configurable via `SENJYA_CORS_ORIGINS`. Defaults to permissive origins for local network clients and exposes `ETag`, `Content-Length`, `Accept-Ranges`, `Content-Range`, and `X-Request-ID`.

---

## 2. Authentication and Authorization

Senjya provides two primary authentication mechanisms: **Bearer Access Tokens** for standard REST communication and **Scoped Media Tokens** for HTML5 media elements.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Web/Mobile Client
    participant Auth as Senjya /api/v1/auth
    participant API as Protected Endpoints
    participant Stream as /api/v1/stream & /hls

    Client->>Auth: POST /auth/login {username, password}
    Auth-->>Client: 200 OK {access_token, refresh_token, token_type: "bearer"}

    Note over Client,API: Standard API Calls (Authorization: Bearer <token>)
    Client->>API: GET /libraries
    API-->>Client: 200 OK [libraries]

    Note over Client,Auth: Minting Media Token for HTML5 <video> / <img>
    Client->>Auth: POST /auth/media-tokens {item_id: "..."}
    Auth-->>Client: 201 Created {token: "signed.hmac.token", expires_at: "...", expires_in: 21600, item_id: "..."}

    Client->>Stream: GET /stream/<file_id>?token=<signed.token>
    Stream-->>Client: 206 Partial Content (Video Bytes)

    Note over Client,Auth: Token Refresh (Rotating with reuse detection)
    Client->>Auth: POST /auth/refresh {refresh_token}
    Auth-->>Client: 200 OK {access_token, refresh_token}
```

### 2.1 First-Run Setup
- **Endpoint**: `POST /api/v1/auth/setup`
- **Access**: Public, but **only allowed when zero users exist** in the system.
- **Request**:
  ```json
  {
    "username": "admin",
    "password": "correct horse battery staple"
  }
  ```
- **Response**: `201 Created` returning a full token pair (`access_token`, `refresh_token`, `expires_in`, `refresh_expires_in`). Fetch the profile afterwards with `GET /api/v1/auth/me`. Once completed, subsequent calls return `409 Conflict` (`setup_complete`).
- **Status Endpoint**: `GET /api/v1/auth/setup`
- **Access**: Public
- **Response**: `200 OK` returning `{"has_admin": bool, "setup_required": bool}` indicating whether at least one administrator account exists.

### 2.2 Login
- **Endpoint**: `POST /api/v1/auth/login`
- **Request**:
  ```json
  {
    "username": "alice",
    "password": "supersecretpassword"
  }
  ```
- **Response**: `200 OK`
  ```json
  {
    "access_token": "eyJhbGciOi...",
    "refresh_token": "w8yv...",
    "token_type": "bearer",
    "expires_in": 900,
    "refresh_expires_in": 2592000
  }
  ```
- **Security Features**:
  - Passwords hashed using Argon2id with random salts.
  - Dummy Argon2 verification is executed on unknown usernames to equalize timing and defeat user enumeration.
  - Rate limiting protects against brute-force attacks per IP and username.

### 2.3 Token Refresh and Reuse Detection
- **Endpoint**: `POST /api/v1/auth/refresh`
- **Request**:
  ```json
  {
    "refresh_token": "w8yv..."
  }
  ```
- **Rotation**: Refresh tokens are strictly single-use. Every successful refresh rotates the presented token and issues a new refresh token under the same `family_id`.
- **Reuse Detection**: If an already-rotated or revoked refresh token is presented again, Senjya assumes a replay attack, immediately revokes **all** active tokens in that family, and returns `401 Unauthorized` (`refresh_token_reuse`).

### 2.4 Scoped Media Tokens
Standard HTML `<video>`, `<audio>`, and `<img>` tags cannot include custom `Authorization` HTTP headers.
- **Endpoint**: `POST /api/v1/auth/media-tokens` — returns `201 Created`.
- **Request**: only `item_id` (optional; omit to mint a user-scoped token):
  ```json
  {
    "item_id": "018d3b50-..."
  }
  ```
  Clients cannot choose the lifetime: expiry is fixed by
  `SENJYA_MEDIA_TOKEN_SECONDS` (default 21600 = 6 hours) and reported back as
  `expires_in` alongside `token`, `expires_at`, and `item_id`.
- **Usage**: Pass as a query parameter:
  - `<video src="/api/v1/stream/file-123?token=MEDIA_TOKEN">`
  - `<img src="/api/v1/images/img-456?token=MEDIA_TOKEN&width=400">`
  - `/api/v1/hls/session-789/master.m3u8?token=MEDIA_TOKEN`
- Malformed tokens, including non-ASCII signatures, return `401 Unauthorized` with error code `invalid_media_token`.

### 2.5 Immediate Revocation and Role Enforcement
- Disabling a user in admin controls (`PATCH /api/v1/users/{id}`) revokes their access tokens immediately.
- Password resets increment the user's `token_version`, instantly invalidating existing JWTs.
- Senjya enforces roles: `admin` and `user`.
- Library isolation: Users without access to a specific library receive HTTP 404 (`item_not_found` / `library_not_found`), never leaking the existence of media.

---

## 3. Playback-Info Contract & Transcoding Architecture

The playback-info endpoint (`POST /api/v1/items/{item_id}/playback-info`) is the central contract for client playback negotiation. It evaluates client device capabilities against the probed source file, user streaming limits, and server hardware (VAAPI) capabilities.

```mermaid
flowchart TD
    ClientReq[Client Capabilities Profile] --> DecisionEngine{Decision Engine}
    SourceMedia[Probed Source File Streams] --> DecisionEngine
    ServerCaps[VAAPI / CPU Capabilities] --> DecisionEngine
    UserLimits[Max Bitrate / Transcode Flag] --> DecisionEngine

    DecisionEngine -->|Codecs & Container Supported| DirectPlay[Direct Play: Original File URL]
    DecisionEngine -->|Video Compatible, Audio Incompatible| RemuxHLS[Remux HLS: Audio Transcode + Video Copy]
    DecisionEngine -->|Video Incompatible or Bitrate Cap Exceeded| TranscodeHLS[Transcode HLS: Full Decode, Scale & Encode]

    DirectPlay --> PlaybackInfoResponse[PlaybackInfoResponse]
    RemuxHLS --> PlaybackInfoResponse
    TranscodeHLS --> PlaybackInfoResponse
```

### 3.1 Request Payload: Client Capability Profile
Clients provide their codec support, display bounds, and network restrictions, or choose from built-in device presets (`chrome`, `firefox`, `safari`, `android_tv`, `unknown`). The body is optional; omitting it asks the server to use User-Agent detection and the conservative `unknown` preset.

```json
{
  "file_id": "018f0000-0000-7000-8000-000000000000",
  "capabilities": {
    "preset": "chrome",
    "containers": ["mp4", "webm"],
    "video_codecs": ["h264", "vp9", "av1"],
    "video_profiles": ["baseline", "main", "high"],
    "audio_codecs": ["aac", "opus", "mp3"],
    "max_width": 1920,
    "max_height": 1080,
    "max_bitrate": 8000000,
    "max_video_level": 40,
    "max_audio_channels": 6,
    "hdr": false,
    "subtitle_formats": ["vtt"],
    "subtitle_profiles": [{"format": "vtt", "method": "external"}]
  },
  "audio_track_index": 1,
  "subtitle_track_index": 0,
  "start_time_offset_seconds": 0.0,
  "target_max_bitrate": 8000000,
  "force_burn_in_subtitles": false,
  "quality": "auto"
}
```

All fields are optional. Keys are snake_case only; unknown keys are ignored (ADR 068). Explicit codec/container lists replace the preset's lists, so clients that send overrides should send every limit they intend to enforce.

`quality` is a user-facing convenience ceiling with five stable values: `auto`, `sd`, `hd`, `fhd`, and `4k` (default `auto`). It maps to resolution and bitrate ceilings (480p/1.5 Mbps, 720p/3 Mbps, 1080p/6 Mbps, and 2160p/20 Mbps respectively); `auto` adds no ceiling. A selected level is intersected with the client's own `max_height`/`max_bitrate` and the user's `max_bitrate`, so device and account limits still win. These are ceilings, not targets: a source already at or below the selected level still direct plays. Changing quality during playback is a new negotiation — the client stops the old session and re-POSTs playback-info with the new value, which yields a fresh transcode session at the same resume position.

`video_transcode_codecs` and `audio_transcode_codecs` are ordered encoder preferences, separate from the pass-through `video_codecs`/`audio_codecs` lists. A client that can decode both H.264 and HEVC can, for example, put `hevc` first with `h264` as fallback. The server filters this list through its own encoder capability and an HLS codec allow-list, then prefers a target matching the source codec so quality and channel layout are preserved. Defaults are `["h264"]` and `["aac"]`, so clients that omit these fields keep Senjya's existing output.

For conditional preferences, `transcode_targets` is an ordered list of objects such as:

```json
{
  "transcode_targets": [
    {"container": "mp4", "video_codecs": ["h264"], "audio_codecs": ["aac"], "max_width": 1920, "max_height": 1080},
    {"video_codecs": ["h264"], "audio_codecs": ["aac"], "max_width": 3840, "max_height": 2160}
  ]
}
```

The web player derives both preference lists and one conditional MP4 target from its browser feature detection, so modern clients can signal a preferred encoder without a server change. A target applies only when its container is an fMP4-compatible alias and at least one of its codecs can be produced by the server. Applicable targets are ranked by source-codec match (audio match breaks ties), with list order as the final tie-breaker; the chosen target's `max_*` ceilings shape resolution, bitrate and audio channels. `max_video_level` affects ranking but does not set an encoder level flag.

### 3.2 Response Payload
The server returns the playback mode, stream URLs, stream metadata, and stable machine-readable decision reasons. The `mode` is one of `direct_play`, `remux_hls`, `transcode_hls`; `url` is set for direct play, and `hls_url`/`session_id` are set for the two HLS modes.

```json
{
  "mode": "transcode_hls",
  "url": null,
  "hls_url": "/api/v1/hls/9f2c.../master.m3u8?token=...",
  "session_id": "9f2c...",
  "file": {
    "id": "018f0000-0000-7000-8000-000000000000",
    "container": "matroska,webm",
    "duration_seconds": 5400.0,
    "size_bytes": 123456789
  },
  "video_stream": {
    "index": 0, "codec_type": "video", "codec_name": "hevc",
    "width": 3840, "height": 2160, "is_hdr": true
  },
  "audio_streams": [
    {"index": 1, "codec_type": "audio", "codec_name": "truehd", "channels": 8, "language": "eng"},
    {"index": 2, "codec_type": "audio", "codec_name": "ac3", "channels": 6, "language": "spa"}
  ],
  "embedded_subtitles": [],
  "subtitles": [],
  "attachments": [],
  "reasons": ["VideoCodecNotSupported", "VideoResolutionNotSupported"],
  "expires_at": "2026-11-19T02:00:00Z",
  "plan": {
    "mode": "transcode_hls",
    "video_action": "transcode",
    "video_codec": "libx264",
    "audio_action": "transcode",
    "audio_codec": "aac",
    "audio_channels": 8,
    "subtitle_action": "none",
    "target_width": 1920,
    "target_height": 1080,
    "target_bitrate": 8000000,
    "hwaccel": "none",
    "tonemap_hdr": true,
    "reasons": ["VideoCodecNotSupported", "VideoResolutionNotSupported"]
  },
  "command": ["ffmpeg", "-hide_banner", "..."]
}
```

Every negotiation writes one structured `playback_decision` log line with the capability source and preset, the full reason union, chosen encoder targets and dimensions, the server hardware gate, and the resulting URL/session id. The pure decision engine itself performs no logging.

The `reasons` values are stable `TranscodeReason` identifiers, not prose. `TranscodeTargetNotSupported` is diagnostic only: it records that a requested conditional target could not be honoured and the conservative H.264/AAC fallback was used, and it never changes the chosen `mode`. `plan` is populated in every mode, including direct play. `command` — the exact ffmpeg argv, intended for diagnostics — is populated for the two HLS modes and is `null` for direct play. `plan.video_codec` and `plan.audio_codec` hold the negotiated ffmpeg encoder names (for example `libx264`/`h264_vaapi` and `aac`); they are the result of the client's ordered target preferences filtered by server capability, not fixed server constants.

### 3.3 Transcode Session Lifecycle and HLS Delivery
When `mode` is `transcode_hls` or `remux_hls`:
1. **Master Playlist**: `GET /api/v1/hls/{session_id}/master.m3u8` delays responding until ffmpeg emits the first segment, eliminating player race conditions. HEVC stream-copy (`remux_hls`) sessions pass `-tag:v hvc1` so the fMP4 `init.mp4` sample entry matches the `hvc1.*` `CODECS` attribute required by Apple HLS/MediaSource.
2. **Media Playlist**: `GET /api/v1/hls/{session_id}/media.m3u8` rewrites segment URLs to preserve media access tokens across child requests. Video transcodes open with a shorter first segment (`SENJYA_TRANSCODE_FIRST_SEGMENT_DURATION_SECONDS`, default 2s) so playback can start before a full segment is encoded; `#EXT-X-TARGETDURATION` reports the longest segment, and every later segment keeps the configured duration.
3. **Segments**: Media chunks (`seg_0.m4s`, ...) use atomic writes and are cached for one hour. `init.mp4` is rewritten in place whenever a seek restarts ffmpeg, so it is served with `Cache-Control: no-store` and its playlist URL carries a generation counter (`init.mp4?v=N&token=...`); clients must not reuse an init box across seeks.
4. **Seeking & quality changes**: Clients should call `POST /api/v1/hls/{session_id}/seek` with `{"position_seconds": N}` immediately after a seek so ffmpeg restarts at the target offset (`-ss`, keyframe aligned) before the browser requests segments that do not exist yet. Without it, a segment request can wait and then return a JSON 503, which native HLS demuxers report as `DEMUXER_ERROR_COULD_NOT_PARSE`. Positions past the item duration are clamped; seeking into an already-produced segment reuses cached files without a restart. Quality changes instead initiate a new playback-info request with a different `quality` value and a new session, preserving the current position as `start_time_offset_seconds`. Multiple renditions are not produced in one ffmpeg process (ADR 071), so each quality switch rebuffers briefly.
5. **Idle Reaper**: An active transcode process with no active transfers is automatically reaped after an idle interval — 60 seconds by default (`SENJYA_TRANSCODE_IDLE_TIMEOUT_SECONDS`, admin-adjustable).
6. **Explicit Stop & Live Stats**: Clients can explicitly release server resources with `POST /api/v1/hls/{session_id}/stop` (supports bearer auth, query string token, or body token for `sendBeacon`), and poll `GET /api/v1/hls/{session_id}/stats` for live FFmpeg `fps`, `speed`, and `is_paused` metrics.
7. **Concurrency Caps**: Exceeding server transcoding capacity yields HTTP 503 (`transcode_capacity_exceeded`) with a `Retry-After: 5` header.

### 3.4 Container Font Attachments & Subtitle Burn-In Fallback
When playing media files containing embedded fonts (typically Matroska `.mkv` files with ASS/SSA subtitles), `POST /api/v1/items/{item_id}/playback-info` populates an `attachments` list in `PlaybackInfoResponse`:
```json
{
  "attachments": [
    {
      "index": 2,
      "filename": "Arial-Bold.ttf",
      "mime_type": "font/ttf",
      "url": "/api/v1/media/018f0000-0000-7000-8000-000000000000/attachments/2?token=..."
    }
  ]
}
```
Clients rendering ASS subtitles client-side (via WebAssembly/JASSUB) supply these attachment URLs to the font loader. On the first cold-cache font request (and as a background prewarm when `POST /api/v1/items/{item_id}/playback-info` returns), the server extracts all missing font attachments for the file in a single `ffmpeg` pass guarded by a per-file lock so concurrent font requests coalesce onto one extraction. When the server burns in text subtitles instead, it extracts the same attachments into the transcode session and passes the directory to FFmpeg's `subtitles` filter as `fontsdir`, so the burn-in uses the container's fonts rather than a host font.

When an embedded subtitle is selected, `PlaybackInfoResponse` may also include `embedded_subtitle_url` and `embedded_subtitle_format` (`vtt` or `ass`). This is populated when the server is not delivering the subtitle inside an HLS manifest: direct-play `sidecar_vtt` tracks and client-rendered `external_ass` tracks. Clients load that URL directly (`text/vtt` into a native text track, `text/x-ssa` into JASSUB). For HLS `sidecar_vtt` delivery the master playlist advertises the rendition instead, and these fields are null.

`PlaybackInfoResponse.embedded_subtitle_urls` lists a client-renderable `url` and `format` (`vtt` or `ass`) for every embedded text subtitle stream, keyed by the container stream `index` that the client uses in its `emb:<index>` selector. Bitmap streams (PGS, DVD) are omitted because they can only be burned in; when `SENJYA_TRANSCODE_COMPLEX_SUBTITLES` is on, ASS/SSA tracks are likewise excluded because they are burned in server-side instead. Clients use this list to switch embedded text tracks mid-playback without renegotiating the stream; selecting a bitmap track still requires a new playback-info request.

The embedded subtitle endpoints extract text tracks on demand into a revision-keyed cache (`SENJYA_TRANSCODE_DIR/subtitles/`). All text tracks for a file are produced in a single FFmpeg demux pass and cached by stream revision, so switching tracks or replaying a title does not re-read the whole source file.

When `SENJYA_TRICKPLAY_ENABLED` is on, `PlaybackInfoResponse.trickplay` is present once a sprite sheet is ready. It carries a media-token URL, sampling interval, grid dimensions, frame size and frame count. A cache miss enqueues one durable `trickplay.generate` job for the file's `partial_hash` and interval; playback never waits for it and the field stays null until the sprite exists. Sprites live under `SENJYA_TRICKPLAY_DIR/{file_id}/` and are served by `GET /api/v1/trickplay/{file_id}/sprite.jpg?interval=N&token=...`. The endpoint accepts a scoped media token but still checks that the file belongs to the token's user, is registered inside a library root, and that the sprite path stays under the trickplay cache root.

#### Media Segments (`segments`)

`PlaybackInfoResponse.segments` returns classified time ranges (`type`, `start_seconds`, `end_seconds`, `title`) derived from embedded chapter markers (`intro`, `outro`, `recap`, `preview`, `commercial`). Phase 1 classifies chapters on the fly from `streams_json["chapters"]` titles without extra media analysis, and the web player renders a matching **Skip** button while playback is inside a segment. *Future work (Phase 2):* persist segments in a dedicated `media_segments` table and add a `SegmentPlugin` hook so external or audio-fingerprinting providers can supply segments alongside chapter-title classification.

Both WebVTT subtitle endpoints — `/api/v1/subtitles/{id}.vtt` and `/api/v1/media/{file_id}/subtitles/{index}.vtt` — accept `shift_ms` (default `0`, range ±60 000). It rewrites every cue boundary by that many milliseconds, positive shifting cues later and clamping at zero; header metadata and cue text are preserved. Native `<track>` elements cannot be shifted at display time, so a client applies its user subtitle calibration by re-fetching the document with `shift_ms` instead of only adjusting `JASSUB.timeOffset`.

`shift_ms` must carry the timeline difference, not just the user calibration. Sidecar cues are 0-based; embedded tracks extracted with `-copyts` carry container PTS. Direct play reports raw container PTS on the media element, while HLS builds its playlist from segment 0 and hls.js maps fragment `tfdt` onto that playlist time. The correct shift is therefore `element_timeline_offset - cue_timeline_offset + user_offset`, where the element offset is `start_time_seconds` for direct play and `0` for HLS.

If a client encounters an unrecoverable client-side subtitle crash, it can re-request playback negotiation with `force_burn_in_subtitles: true` in the `PlaybackInfoRequest` body, which bypasses external subtitle profiles and forces FFmpeg server-side subtitle burn-in.

---

## 4. Playback Progress, Watch States, and Scrobbling

- **Reporting Progress**:
  `POST /api/v1/items/{item_id}/progress`
  ```json
  {
    "position_ms": 1245000,
    "duration_ms": 7200000
  }
  ```
- **Auto-Watched Threshold**: An item is automatically marked as `watched: true` when progress reaches the watched threshold — **90%** of total duration by default (`SENJYA_WATCHED_THRESHOLD`, admin-configurable 0.5–1.0) — or when playback hits a detected credits chapter.
- **Favorites**:
  - `POST /api/v1/items/{item_id}/favorite` sets the flag from the body (`{"favorite": true}`; the body defaults to `true`)
  - `GET /api/v1/home/favorites` returns a `FavoritesShelf` (`items`, `has_more`, `next_cursor`, `total`) of the caller's favorites as catalog `ItemSummary` cards with optional `library_id`, `offset`, and `cursor` query parameters. Each card includes `library_name`; for a favorited `track`, `album_id` holds its parent album and `poster` falls back to the album's cover, so clients can show artwork and link to `/music/album/{album_id}`.
- **Audio Scrobbling**: When an audio track crosses the watched transition (threshold or credits chapter), Senjya queues a ListenBrainz scrobble — provided the global `SENJYA_LISTENBRAINZ_ENABLED` is on and the user has configured a token via `PUT /api/v1/users/me/listenbrainz`.
- **Plugin Watch Sync**: Every transition to watched or unwatched queues one durable `scrobble.plugin` job per active plugin with the `scrobbler` capability. Transitions come from auto-watched playback, `POST /api/v1/items/{item_id}/watched`, `POST /api/v1/seasons/{season_id}/watched`, and `POST /api/v1/series/{series_id}/watched`. Plugins perform outbound requests in the worker, never inside the request or SQLite transaction.

### Simkl Plugin

The external **Simkl** plugin (`org.senjya.plugins.simkl`, from the [senjya-plugins](https://github.com/syfq91/senjya-plugins) repository) pushes watched movies, series, seasons and episodes to [Simkl](https://simkl.com). These routes are registered by the plugin only when it is installed and active; a stock deployment without the plugin returns `404` for every `/api/v1/simkl/*` path. An administrator sets the AUTH V2 `client_id` (and optional `client_secret` for a Server app) through the plugin configuration API. Each user links their own account with the device flow:

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/simkl/status` | Whether the current user has a linked Simkl account |
| `POST` | `/api/v1/simkl/link/start` | Start device authorization; returns `user_code` and `verification_uri` |
| `POST` | `/api/v1/simkl/link/complete` | Poll once; `linked: false, pending: true` while waiting. `interval` grows on Simkl `slow_down`. |
| `POST` | `/api/v1/simkl/link/cancel` | Discard a pending PIN without linking |
| `DELETE` | `/api/v1/simkl/link` | Unlink, revoke the token, and discard stored credentials |
| `GET` | `/api/v1/simkl/settings` | Read the current user's mirroring settings |
| `PUT` | `/api/v1/simkl/settings` | Update `scrobble_movies`, `scrobble_shows`, `sync_watched_marks`, `min_length_minutes` (0–600), `auto_import`, `auto_import_hours` (1–168) |
| `POST` | `/api/v1/simkl/import` | Queue a full history import |
| `POST` | `/api/v1/simkl/import/reset` | Queue a full import that clears cursors |
| `POST` | `/api/v1/simkl/import/check` | Queue an incremental check |
| `GET` | `/api/v1/simkl/import/status` | Read the last import result and cursors |
| `POST` | `/api/v1/simkl/sync` | Queue one watch event per already-watched movie/TV item |

The Profile page drives this flow: **Connect with PIN** shows the code and verification link, polls `/link/complete` at Simkl's `interval`, counts down the 15-minute code life, and offers Cancel. User tokens are stored in the `settings` table under `simkl.token.<user_id>`, outside the plugin config prefix, so the admin config endpoints never expose them. Per-user settings live under `simkl.settings.<user_id>`. The plugin sends `title`, `year` and every known external ID (Simkl, IMDb, TMDB, TVDB and anime IDs); when no ID is available it sends only title and year, which Simkl matches against its catalog. Episodes carry their own TVDB/AniDB IDs next to the season and episode number. It uses `POST /sync/history` for watched and `POST /sync/history/remove` for unwatched; HTTP 409 counts as already recorded, and a token Simkl rejects is deleted so `/status` reports unlinked.

Playback auto-watches set `source: "playback"` on the queued job; manual toggles use `"manual"`. Manual mirroring honours `sync_watched_marks`, and a season or series unmark is not mirrored because it would wipe the show from Simkl. Each type also honours `scrobble_movies`, `scrobble_shows` and `min_length_minutes`.

Import runs in the worker as a `plugin.task` job. The first run, a reset, or a changed Simkl account does a full read; later runs use `/sync/activities` to decide which of `tv_shows`, `anime` and `movies` changed, then call `/sync/all-items` with a `date_from` watermark from the previous run's `activities.all` (minus 60 seconds of slack). Entries are matched to library items by provider ID, then by episode TVDB ID or season/episode coordinates. Import only marks items played; it never unmarks or overwrites an existing watched date. Cursors and the last result live under `simkl.import.<user_id>` in the `settings` table. When `auto_import` is on, the plugin scheduler ticks every five minutes and queues a check at the user's `auto_import_hours` interval.

---

## 5. Real-Time Events (Server-Sent Events)

- **Endpoint**: `GET /api/v1/events`
- **Authentication**: Requires `Authorization: Bearer <token>`. Access tokens are not accepted in the query string (ADR 014). Browser clients read the stream with `fetch` because `EventSource` cannot attach the bearer header (ADR 083).
- **Event Stream Format**:
  ```text
  id: 018d3b50:progress
  event: scan.progress
  data: {"job_id":"018d...","library_id":"lib-1","progress":0.45}

  id: 018d3b50:completed
  event: scan.completed
  data: {"job_id":"018d...","library_id":"lib-1","result":{"scanned":150,"added":2}}

  event: library.updated
  data: {"library_id":"lib-1","job_id":"018d..."}

  event: playback.progress
  data: {"user_id":"usr-1","item_id":"mov-1","position_ms":30000,"duration_ms":120000}
  ```

  Other event types on the same stream: `job` (a full `JobResponse` snapshot
  for job updates), `scan.failed` (`job_id`, `library_id`, `error`, after a
  failed scan job), and the playback lifecycle events `playback.active`,
  `playback.paused`, and `playback.stopped`.

---

## 6. Item Detail, ETags, and Field Selection

- **Endpoint**: `GET /api/v1/items/{item_id}`
- **File stream metadata**: Each entry in `files` includes a `streams` array with the stored ffprobe result (video/audio/subtitle codecs, language, resolution, HDR flags, default/forced dispositions). Unprobed files return an empty list. Clients use this to render media information on detail pages without negotiating a playback session.
- **ETags & 304 Caching**: Responses include a strong `ETag` header derived from catalog metadata and the user's watch state. Sending `If-None-Match: <etag>` returns `304 Not Modified` when unchanged.
- **Missing (soft-deleted) media**: When a source file disappears from disk the scanner marks its `MediaFile` row with `missing_since` and keeps the catalog rows until the grace period expires and a later scan removes them. An item whose *every* file is missing is hidden from library listings, home shelves, search, and detail endpoints (detail returns `404 item_not_found`). Items with a mix of available and missing files stay visible and list the missing files with `missing: true`. Admins can inspect soft-deleted files via `GET /api/v1/admin/missing-files`.
- **Field Selection**:
  `GET /api/v1/items/{item_id}?fields=title,year,rating`
  Returns only the requested fields while always preserving identity fields (`id` and `type`):
  ```json
  {
    "id": "018d3b50-...",
    "type": "movie",
    "title": "Blade Runner 2049",
    "year": 2017,
    "rating": 8.0
  }
  ```

---

## 7. API Route Catalog

| Category | Endpoint | Method | Role | Description |
|---|---|---|---|---|
| **System** | `/api/v1/health` | GET | Public | Server, DB, ffmpeg, and VAAPI health |
| | `/api/v1/version` | GET | Public | Server release version |
| | `/api/v1/about` | GET | Public | Identity, legal, and TMDB attribution |
| **Auth** | `/api/v1/auth/setup` | POST | Public | First-run initial admin creation |
| | `/api/v1/auth/setup` | GET | Public | Setup status (`has_admin`, `setup_required`) |
| | `/api/v1/auth/login` | POST | Public | Password login returning JWT and refresh token |
| | `/api/v1/auth/refresh` | POST | Public | Rotating refresh token exchange |
| | `/api/v1/auth/media-tokens`| POST | User | Mint short-lived HMAC media token |
| | `/api/v1/auth/logout` | POST | User | Revoke refresh token family |
| | `/api/v1/auth/me` | GET | User | Current authenticated user profile |
| | `/api/v1/users/me/history` | GET | User | Played/watched items, newest activity first (`limit`, `offset`); returns `ItemPage` |
| **Libraries** | `/api/v1/libraries` | GET, POST | User / Admin | List libraries / Create new library |
| | `/api/v1/libraries/{id}`| GET, PATCH, DELETE | User / Admin | Manage library and roots |
| | `/api/v1/libraries/{id}/items` | GET | User | Keyset-paginated items in library |
| | `/api/v1/libraries/{id}/scan` | POST | Admin | Trigger background library scan |
| | `/api/v1/libraries/{id}/folders` | GET | User | Subfolder listing used for folder-scoped browsing |
| **Catalog** | `/api/v1/items/{id}` | GET | User | Item detail with ETag and field selection |
| | `/api/v1/items/{id}/external-urls` | GET | User | Public provider page URLs for the item's external IDs |
| | `/api/v1/items/{id}/watched` | POST | User | Set watched state explicitly (drives plugin scrobbling) |
| | `/api/v1/items/{id}/playback-info` | POST | User | Negotiate playback options and stream URLs |
| | `/api/v1/items/{id}/match` | POST | Admin | Attach a chosen provider candidate to an item (manual match) |
| | `/api/v1/items/{id}/progress` | POST | User | Update playback progress and watch state |
| | `/api/v1/items/{id}/favorite` | POST | User | Set favorite flag from body (`{"favorite": bool}`) |
| | `/api/v1/search` | GET | User | Unified FTS5 search across all media |
| **Shows** | `/api/v1/series/{id}` | GET | User | Series detail |
| | `/api/v1/series/{id}/seasons` | GET | User | Seasons of a series |
| | `/api/v1/seasons/{id}` | GET | User | Season detail |
| | `/api/v1/seasons/{id}/episodes` | GET | User | Episodes of a season |
| | `/api/v1/episodes/{id}` | GET | User | Episode detail |
| | `/api/v1/series/{id}/next-up` | GET | User | Next unwatched visible episode of a series (still anchored on missing/unavailable watched episodes) |
| | `/api/v1/shows/next-up` | GET | User | Next-up shelf across active series (still anchored on missing/unavailable watched episodes) |
| | `/api/v1/seasons/{id}/watched` | POST | User | Mark a whole season watched/unwatched |
| | `/api/v1/series/{id}/watched` | POST | User | Mark a whole series watched/unwatched |
| **Home** | `/api/v1/home` | GET | User | Composite shelves: continue watching/reading, next up, recent libraries/albums |
| | `/api/v1/home/continue-watching` | GET | User | In-progress video supports, newest activity first |
| | `/api/v1/home/continue-reading` | GET | User | In-progress books, newest activity first |
| | `/api/v1/home/recently-added` | GET | User | Recently added items |
| | `/api/v1/home/favorites` | GET | User | Caller's favorites (`FavoritesShelf`, optional `library_id`, `offset`, `cursor`) |
| **Collections** | `/api/v1/collections` | GET | User | List collections |
| | `/api/v1/collections` | POST | Admin | Create collection (manual or auto-collect by provider ID) |
| | `/api/v1/collections/{id}` | GET | User | Collection detail with items |
| | `/api/v1/collections/{id}` | PATCH | Admin | Update collection |
| | `/api/v1/collections/{id}` | DELETE | Admin | Delete collection |
| | `/api/v1/collections/{id}/items` | POST | Admin | Add items to a collection |
| | `/api/v1/collections/{id}/items/order` | PUT | Admin | Reorder collection items |
| | `/api/v1/collections/{id}/items/{item_id}` | DELETE | Admin | Remove an item from a collection |
| **Streaming** | `/api/v1/stream/{file_id}` | GET | Viewer | Direct play file stream with Range support |
| | `/api/v1/stream/audio/{track_id}` | GET | Viewer | Direct audio stream with Range support |
| | `/api/v1/stream/audio/{track_id}/transcode` | GET | Viewer | Live audio transcoding (Opus, MP3, AAC; optional `start` offset in seconds) |
| | `/api/v1/stream/{file_id}/transcode` | GET | Viewer | Live file audio transcoding (`format=opus/mp3/aac`, `bitrate` 32–320 kbps; `start` offset in seconds; defaults opus/192) |
| | `/api/v1/trickplay/{file_id}/sprite.jpg` | GET | Viewer | Cached hover-preview sprite sheet (media token accepted) |
| | `/api/v1/hls/{session_id}/master.m3u8` | GET | Viewer | HLS fMP4 master playlist |
| | `/api/v1/hls/{session_id}/media.m3u8` | GET | Viewer | HLS media playlist (token rewritten onto segment URLs) |
| | `/api/v1/hls/{session_id}/init.mp4` | GET | Viewer | HLS initialization segment |
| | `/api/v1/hls/{session_id}/{segment_file}` | GET | Viewer | HLS media segment (`seg_N.m4s`) |
| | `/api/v1/hls/{session_id}/subtitles.m3u8` | GET | Viewer | HLS subtitles playlist |
| | `/api/v1/hls/{session_id}/subtitles.vtt` | GET | Viewer | HLS WebVTT subtitle track |
| | `/api/v1/hls/{session_id}/seek` | POST | Viewer | Seek an active transcode session to a media position |
| | `/api/v1/hls/{session_id}/stats` | GET | Viewer | Live FFmpeg transcode fps, speed, and pause state |
| | `/api/v1/hls/{session_id}/stop` | POST | Viewer | Terminate active transcode session |
| | `/api/v1/subtitles/{id}.vtt` | GET | Viewer | WebVTT subtitle track |
| | `/api/v1/subtitles/{id}.ass` | GET | Viewer | Raw ASS/SSA sidecar for styled rendering (ASS/SSA sidecars only, else 404) |
| | `/api/v1/media/{file_id}/subtitles/{index}.vtt` | GET | Viewer | Embedded subtitle extracted as WebVTT |
| | `/api/v1/media/{file_id}/subtitles/{index}.ass` | GET | Viewer | Embedded subtitle extracted as ASS/SSA |
| | `/api/v1/media/{file_id}/attachments/{idx}` | GET | Viewer | Container font attachment stream |
| | `/api/v1/images/{id}` | GET | Viewer | Cached artwork variant generator |
| **Books** | `/api/v1/books` | GET | User | List books with offset pagination (`total`, `limit`, `offset`) |
| | `/api/v1/books/search` | GET | User | Search books by title/author |
| | `/api/v1/books/{id}` | GET | User | Book detail with available formats, `rating`, `content_rating`, `genres`, `volume`, `issue_count`, `double_pages`, `comic_bookmarks`, and optional `reading_direction` (`ltr`/`rtl` from ComicInfo `<Manga>`) |
| | `/api/v1/books/{id}/file/{format}` | GET | Viewer | Stream/download the full book file in a format (Range support; media token accepted) |
| | `/api/v1/books/{id}/pages/{n}` | GET | Viewer | Extract and resize 1-indexed visible comic page image (skips ComicInfo `Type="Deleted"` pages; media token accepted) |
| | `/api/v1/books/{id}/progress` | GET, PUT | User | Multi-client reading progress sync (GET returns 404 `progress_not_found` when unset) |

> **Note:** On catalog `ItemSummary` responses (used by library grids and shelves), `type == "book"` items also populate `series_id`, `series_title`, and formatted `volume` (`"Vol. N"`) when linked to a book series.
| | `/api/v1/authors` | GET | User | List book authors |
| | `/api/v1/authors/{id}` | GET | User | Author detail with their books |
| | `/api/v1/book-series` | GET | User | List book series (alias: `/api/v1/series`) |
| | `/api/v1/book-series/{id}` | GET | User | Book series detail |
| **Music** | `/api/v1/artists` | GET | User | Browse artists with track counts |
| | `/api/v1/artists/{id}` | GET | User | Artist detail with albums |
| | `/api/v1/albums` | GET | User | Browse albums |
| | `/api/v1/albums/{id}` | GET | User | Album detail with tracks |
| | `/api/v1/tracks` | GET | User | Browse individual tracks (supports `album_id`, `artist_id`, case-insensitive `genre`, and `query` filters; includes `genres` unioned from the track and its album and parent album `poster`) |
| | `/api/v1/tracks/{id}` | GET | User | Track detail (includes `genres` unioned from the track and its album and parent album `poster`) |
| | `/api/v1/tracks/{id}/lyrics` | GET | User | Parsed track lyrics (sidecar `.lrc` or embedded tags); 404 `lyrics_not_found` when neither exists |
| | `/api/v1/genres` | GET | User | Browse genres with album and track counts plus a representative album `poster` |
| | `/api/v1/music/search` | GET | User | Search artists/albums/tracks |
| | `/api/v1/music/random` | GET | User | Random albums/tracks for discovery shelves |
| | `/api/v1/music/recently-added` | GET | User | Recently added albums |
| | `/api/v1/music/most-played` | GET | User | Most played albums/tracks |
| | `/api/v1/playlists` | GET, POST | User | List/create user music/video playlists |
| | `/api/v1/playlists/{id}` | GET, PATCH, DELETE | User | Playlist detail/update/delete (owner or admin, else 404) |
| | `/api/v1/playlists/{id}/items` | POST | User | Add items to a playlist |
| | `/api/v1/playlists/{id}/items/order` | PUT | User | Reorder playlist items (alias: `/api/v1/playlists/{id}/items/reorder`) |
| | `/api/v1/playlists/{id}/items/{item_id}` | DELETE | User | Remove an item from a playlist |
| **Admin** | `/api/v1/admin/audit` | GET | Admin | View audit log |
| | `/api/v1/admin/backup` | POST | Admin | Create online SQLite backup archive |
| | `/api/v1/admin/restore` | POST | Admin | Restore database from backup archive |
| | `/api/v1/admin/unmatched` | GET | Admin | List unmatched/pending items with their source file paths |
| | `/api/v1/admin/missing-files` | GET | Admin | List soft-deleted files with item/library details, newest first (`limit`, `offset`) |
| | `/api/v1/metadata/providers` | GET | Admin | List enabled online providers for manual matching |
| | `/api/v1/metadata/search` | GET | Admin | Search provider candidates; pass `item_id` to dispatch to that item's media-type provider surface (e.g. `search_book` for books). Results include a `source_url` linking to the provider's public page when available, so the admin UI can open it to verify a candidate |
| | `/api/v1/metadata/resolve` | POST | Admin | Fetch the exact item named by a pasted public provider URL (body: `{item_id, url}`). Accepts TMDB movie/series/season/episode pages, Google Books volumes (including localized Google domains) and Open Library work/edition pages. Returns a JSON array with that one `SearchResultResponse` candidate; the URL media type must match the item type or the request is rejected with `invalid_provider_url` (422). Provider failures return 502 `metadata_provider_error`; an upstream rate limit or exhausted quota returns 502 `metadata_provider_rate_limited` with the provider's reason |
| | `/api/v1/admin/metadata/items` | GET | Admin | List catalog items for the metadata editor tree and search (`library_id`, `parent_id`, `type`, `q`, `match_state`, `limit`, `offset`) |
| | `/api/v1/admin/items/{item_id}/metadata` | GET | Admin | Read the full editable metadata snapshot (common, type-specific, genres, images, file paths) for one item |
| | `/api/v1/admin/items/{item_id}/metadata` | PATCH | Admin | Partially update editable DB-only metadata fields (recomputes `sort_title` when `title` changes unless overridden; replaces `genres`; creates/reuses book `Author` and library-scoped `BookSeries`) and write an `item.metadata.update` audit entry |
| | `/api/v1/admin/items/{item_id}/images` | POST | Admin | Upload a raw JPEG/PNG/WebP replacement primary artwork image (`?kind=poster|backdrop|still|thumbnail`, max `image_max_download_bytes`), stored as `provider="manual"` with an `item.image.upload` audit entry |
| | `/api/v1/admin/logs` | GET | Admin | Tail structured server logs with level, category, and search filters |
| | `/api/v1/admin/settings` | GET, PUT | Admin | Read or update persisted general/metadata runtime settings (`watched_threshold`, `metadata_match_threshold`, `listenbrainz_enabled`, `music_genre_source`) |
| | `/api/v1/admin/scanner/settings` | GET, PUT | Admin | Read or update persisted library scanning settings (`scan_interval_hours`, `scan_scheduler_enabled`, `scan_watch_enabled`, `scan_missing_grace_hours`, `scan_mass_delete_threshold`) |
| | `/api/v1/admin/transcoding/settings` | GET, PUT | Admin | Read or update persisted transcoding and trickplay settings |
| | `/api/v1/admin/transcoding/capabilities` | GET | Admin | Inspect hardware VAAPI capabilities |
| | `/api/v1/admin/transcoding/sessions` | GET | Admin | Inspect active transcoding sessions |
| | `/api/v1/admin/transcoding/sessions/{id}` | DELETE | Admin | Stop a transcoding session |
| | `/api/v1/admin/transcoding/sessions/{id}/stop` | POST | Admin | Stop a transcoding session (alias of DELETE) |
| | `/api/v1/admin/transcoding/sessions/{id}/logs` | GET | Admin | Tail a transcoding session's ffmpeg logs |
| | `/api/v1/admin/sessions` | GET | Admin | List active playback sessions |
| | `/api/v1/admin/system/info` | GET | Admin | Host, ffmpeg, VA-API, and database-pool diagnostics |
| | `/api/v1/admin/filesystem` | GET | Admin | Browse server filesystem for library path picking |
| | `/api/v1/admin/items/{id}/rematch` | POST | Admin | Re-run metadata matching for one item |
| | `/api/v1/admin/jobs` | GET | Admin | List jobs (admin-filtered view of `/jobs`) |
| | `/api/v1/admin/jobs/{id}/cancel` | POST | Admin | Cancel a job |
| | `/api/v1/admin/libraries/scan` | POST | Admin | Queue scans for all libraries |
| | `/api/v1/admin/libraries/{id}/scan` | POST | Admin | Queue a scan for one library (`/libraries/{id}/scan` also exists) |
| **Plugins** | `/api/v1/plugins` | GET | Admin | List discovered plugins and their status |
| | `/api/v1/plugins/{plugin_id}` | GET | Admin | Detailed manifest and masked configuration |
| | `/api/v1/plugins/{plugin_id}/config` | GET, PUT | Admin | Read or update configuration with secret masking |
| | `/api/v1/plugins/{plugin_id}/enable` | POST | Admin | Enable plugin |
| | `/api/v1/plugins/{plugin_id}/disable` | POST | Admin | Disable plugin and unload resources |
| | `/api/v1/plugins/reload` | POST | Admin | Rescan plugin directories from disk |
| **Jobs & Events** | `/api/v1/events` | GET | User | SSE stream of job, scan, and playback events (see §5; bearer header only) |
| | `/api/v1/jobs` | GET | Admin | List durable jobs |
| | `/api/v1/jobs` | POST | Admin | Enqueue a job by type/payload |
| | `/api/v1/jobs/{id}` | GET | Admin | Job detail |
| | `/api/v1/jobs/{id}/cancel` | POST | Admin | Request cooperative cancellation |
| **Users** | `/api/v1/users` | GET | Admin | List users |
| | `/api/v1/users` | POST | Admin | Create user |
| | `/api/v1/users/{id}` | GET | Admin | User detail |
| | `/api/v1/users/{id}` | PATCH | Admin | Update user (role, disabled, limits, languages); disabling revokes tokens |
| | `/api/v1/users/{id}/password` | POST | Admin | Reset a user's password |
| | `/api/v1/users/me/preferences` | GET, PATCH | User | Caller's playback preferences (languages, subtitle mode, autoplay) |
| | `/api/v1/users/me/listenbrainz` | GET, PUT, DELETE | User | Read/set/remove the caller's ListenBrainz token |
| | `/api/v1/users/me/history` | GET | User | Played/watched history, newest first (already listed under Auth above) |
| **Simkl** (external plugin) | `/api/v1/simkl/status` | GET | User | Whether the current user is linked to Simkl — plugin-provided routes below exist only when the external Simkl plugin is installed and active; a stock deployment returns 404 |
| | `/api/v1/simkl/link/start` | POST | User | Start device authorization |
| | `/api/v1/simkl/link/complete` | POST | User | Poll for approval and store the token |
| | `/api/v1/simkl/link/cancel` | POST | User | Discard a pending PIN |
| | `/api/v1/simkl/link` | DELETE | User | Unlink the current user |
| | `/api/v1/simkl/settings` | GET | User | Read per-user mirroring settings |
| | `/api/v1/simkl/settings` | PUT | User | Update per-user mirroring settings |
| | `/api/v1/simkl/import` | POST | User | Queue a full history import |
| | `/api/v1/simkl/import/reset` | POST | User | Queue a full import that clears cursors |
| | `/api/v1/simkl/import/check` | POST | User | Queue an incremental import check |
| | `/api/v1/simkl/import/status` | GET | User | Read last import result |
| | `/api/v1/simkl/sync` | POST | User | Queue a full push of watched items |

---

## 8. Quick Start Examples

The examples below target a local server at `http://localhost:8000` and use an
access token from `POST /api/v1/auth/login`.

```bash
BASE=http://localhost:8000
TOKEN="<access_token from login>"
```

### 8.1 Authenticate

```bash
curl -s -X POST "$BASE/api/v1/auth/login" \
  -H 'Content-Type: application/json' \
  -d '{"username": "admin", "password": "your-password"}'
```

The response contains `access_token` (15 minutes by default) and
`refresh_token`. Send the access token as `Authorization: Bearer $TOKEN`.

### 8.2 Create a library and scan it

Library paths must resolve inside the read-only media mount (`/media` in the
container, `SENJYA_MEDIA_DIR` locally). Roots may not equal, contain, or sit
inside another library's root; create and update return `409
library_path_overlap` because one physical file may only belong to one
library (ADR 082).

```bash
curl -X POST "$BASE/api/v1/libraries" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"name": "Movies", "type": "movie", "paths": ["/media/movies"]}'

curl -X POST "$BASE/api/v1/libraries/$LIBRARY_ID/scan" \
  -H "Authorization: Bearer $TOKEN"
```

`POST /libraries/{id}/scan` returns the already-queued job (`202`,
`created: false`) when a scan is active. Scans also run every six hours and
shortly after files change.

### 8.3 Browse and inspect items

```bash
curl "$BASE/api/v1/libraries/$LIBRARY_ID/items?sort=title&limit=20" \
  -H "Authorization: Bearer $TOKEN"

curl "$BASE/api/v1/items/$ITEM_ID" \
  -H "Authorization: Bearer $TOKEN"
```

`GET /libraries/{id}/items` supports two pagination modes. Keyset pagination
uses the opaque `next_cursor` from the previous response (`has_more` says whether
another page exists); this is what infinite-scroll clients use. For numbered
pagination, send `offset` instead of a cursor — the response includes `total`,
the number of matching items, so a client can compute page count as
`ceil(total / limit)`. `offset` is ignored when a `cursor` is supplied.

`GET /items/{id}` returns metadata, credits, versions, and artwork. Credits
(`PersonCreditResponse`, also used on `SeriesDetail.people` and mirrored on
`SearchPersonResult`) include an optional `image` (`ImageResponse | null`,
`kind: "profile"`) and person `id` when available. Artwork—including cached
person profile headshots—is served by `GET /api/v1/images/{image_id}`, which
accepts a media token in `?token=` so it can be used directly in `<img>` tags.
Profile images require access to at least one visible item linked to that
person (and match the scoped `item_id` when using an item media token),
returning `404` otherwise.

Without a TMDB API key configured under **Admin → Plugins**, movie and TV items
stay `pending` and are retried with backoff. Local `.nfo` files and sidecar
artwork are always used first.

### 8.4 Negotiate playback and report progress

```bash
curl -X POST "$BASE/api/v1/items/$ITEM_ID/playback-info" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"capabilities": {"preset": "chrome"}}'
```

The response contains `mode: "direct_play"` (or an HLS session), a stream `url`
with an item-scoped media token, tokenized sidecar subtitle URLs, and
`expires_at`. Report progress with:

```bash
curl -X POST "$BASE/api/v1/items/$ITEM_ID/progress" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"position_ms": 120000, "duration_ms": 5400000, "state": "playing"}'
```

The server auto-marks an item watched at the watched threshold (90% by
default, `SENJYA_WATCHED_THRESHOLD`) or at a credits chapter. See §4 for the
full watch-state contract.

`GET /api/v1/tracks/{id}/lyrics` returns a track's lyrics read live (ADR 080):
a same-stem `.lrc` sidecar (`<stem>.lrc`, then `<stem>.<lang>.lrc`) wins over
lyrics embedded in the audio tags (ID3 `USLT`/`SYLT`, Vorbis/FLAC `lyrics`,
MP4 `©lyr`, APE `lyrics`). The response is
`{track_id, source: "sidecar"|"embedded", synced, lines: [{time_seconds, text}]}`:
synced (LRC) lines carry a timestamp, unsynced lines carry `null`, LRC
metadata tags and enhanced word-timing tags are stripped, and a sidecar over
512 KiB is ignored. When neither source has lyrics the endpoint returns 404
`lyrics_not_found`; unknown or inaccessible tracks return 404
`track_not_found`. Adding or editing a sidecar needs no rescan.

### 8.5 Home shelves

```bash
curl "$BASE/api/v1/home?limit=20"                      -H "Authorization: Bearer $TOKEN"
curl "$BASE/api/v1/home/continue-watching?limit=20" -H "Authorization: Bearer $TOKEN"
curl "$BASE/api/v1/home/continue-reading?limit=20"  -H "Authorization: Bearer $TOKEN"
curl "$BASE/api/v1/home/recently-added?limit=20"    -H "Authorization: Bearer $TOKEN"
curl "$BASE/api/v1/home/favorites?limit=20"         -H "Authorization: Bearer $TOKEN"
```

The composite `GET /api/v1/home` returns all shelves in a single response (`continue_watching`, `continue_reading`, `next_up`, `recent_libraries`, `recent_albums`) to eliminate client request waterfalls.
Items already present in `continue_watching` are omitted from `next_up` in the composite response.
`next_up` keeps anchoring on watched episodes that have been marked missing/unavailable so the next visible episode continues to surface (hard-deleted rows are still removed with their watch state).
Individual shelves return `{"items": [...], "has_more": bool}`. `continue-watching`
and `continue-reading` are per user and ordered by most recent activity.
`recently-added` groups multiple new episodes of one series into a single series
card carrying `episode_count`; a series with exactly one new episode is returned
as that episode's card, so clients can label it with its `SxxEyy` code.
