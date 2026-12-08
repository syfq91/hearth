# Jellyfin control bar feature parity plan

**Status:** Implemented (Phases 0–5), with two recorded non-goals below.
**Date:** 2026-11-30. **Implementation status verified:** 2026-12-08.

Implemented: seekbar key handling and keyboard focus guard (P0/P4),
chapter buttons/list/ticks with `PageUp`/`PageDown` (P1), aspect-ratio
selection (`object-fit` follows the choice), configurable skip lengths and
chrome hide delay edited on the Profile page (P2 — deviating from the planned
compact-menu placement in §3; the hide delay currently takes effect from the
next player mount), coming-up-next card (P3), stats panel (P3), Media Session
actions (P4), opt-in trickplay sprites (P5), and pointer-drag scrubbing
(planned as out of scope in §1, shipped later — see CHANGELOG). Not
implemented, deliberately: remote/gamepad routing (TV mode and its gamepad
bridge were removed, ADR 078) and chapter bubble images (the seekbar tooltip
shows only the generic time-based trickplay sprite).
**Scope:** `web/src/lib/components/VideoPlayer.svelte`, `web/src/lib/player/*`,
`web/src/lib/chrome/*`, and the few FastAPI playback routes named below.
**References:** [Jellyfin Video Player Guide](../reference/jellyfin-video-player-implementation-guide.md),
[archived player improvement plan](../archive/video-player-improvement-plan.md),
[UI bug audit](ui-bug-audit.md), [ADRs](../decisions/decisions.md).

---

## 1. Goal

Adopt the highest-value Jellyfin Web control-bar interactions without replacing
Hearth's Svelte 5 rune controller or its single-node backend. Prove each feature
against the current code before implementation. Keep Hearth's weaker parts
simple where Jellyfin's equivalent needs server surface Hearth deliberately does
not have.

**In scope:** chapter navigation, aspect ratio, configurable skip lengths,
next-episode pre-roll, keyboard/remote bindings, stats overlay, trickplay
previews (gated).

**Not in scope:** live TV, DVR, cast/remote playback, secondary subtitles,
drag scrubbing, Jellyfin `DeviceProfile` condition trees.

---

## 2. Constraints that bind the plan

| Constraint | Source |
| --- | --- |
| One node, one SQLite file, no Redis, Postgres or broker | `docs/decisions/decisions.md:147-153`, `AGENTS.md:31` |
| Durable work belongs in the `jobs` table with a registered handler | `AGENTS.md` (Jobs) |
| Media tokens are narrow and scoped; `playback-info` stays bearer-only | ADR 014, ADR 036 |
| Capabilities are per-request and snake_case-only; full Jellyfin device profiles were rejected | ADR 054, ADR 068, ADR 069 |
| One HLS rendition per stream; no ABR ladder | ADR 071 |
| Live TV/DVR and DLNA/UPnP are explicit non-goals | `docs/archive/plan.md:44` |
| Browser playback preferences use `localStorage`; ReplayGain needs no API or schema | ADR 067, ADR 073 |
| ES2022 build floor and visible keyboard focus must survive | ADR 074, `AGENTS.md` (Frontend conventions) |
| Archived plan claims aspect ratio was delivered, but current code hardcodes `object-fit: contain` | `VideoPlayer.svelte:532`; treat as an open gap |

---

## 3. Current control bar baseline

Hearth's bar is a Svelte 5 component with local `$state` and one
`PlaybackController`. Media events reach it through `DirectPlayAdapter` or
`HlsAdapter`. Chrome hides after 2.5 s and persists while paused, loading, in
error, or with a menu open.

| Area | Current state | Gap versus Jellyfin |
| --- | --- | --- |
| Playback state | `playback-controller.svelte.ts:31-74` rune fields; DOM event → adapter → rune → `$derived` | None for basic playback; no remote command layer |
| Controls | Play/pause, ±10 s, volume, audio, subtitle, speed, quality, stream info, PiP, fullscreen (`VideoPlayer.svelte:786-999`) | No chapter buttons, aspect ratio, stats overlay, cast |
| Seekbar | Click-to-seek, buffered ranges, hover tooltip, chapter ticks with hover title (`:736-784`) | No drag scrub, no clickable chapter ticks, no trickplay frames |
| Chapters | Backend returns `chapters` in `playback-info` (`app/api/v1/playback.py:231-261`); ffprobe parses them (`app/services/media/probe.py:285-340`) | No chapter images; no jump UI |
| Skip lengths | Hardcoded ±10 s buttons and keys, ±5 s seekbar arrows (`:237-241`, `:299-321`, `:753-756`) | Not configurable |
| Next episode | End-only prompt from `auto_play_next` (`routes/watch/[itemId]/Detail.svelte:39-62`) | No pre-roll near the end |
| Keyboard | Window handler at `:299-359` | No 0-9 seeks, Home/End, frame step, PageUp/Down chapters |
| Auto-hide | `chrome/auto-hide.ts:2` (2500 ms), activity via `ActivityBridge.svelte:15-20` | Delay not configurable; no pointer-down/modal hold |
| Trickplay | Absent | Jellyfin trickplay bubble (`index.js:1482-1563`) |
| Cast / live TV | Absent | Jellyfin header cast button and live TV controls |

---

## 4. Jellyfin source map

Line numbers are from the reviewed jellyfin-web and hearth trees on 2026-11-30.

| Feature | Jellyfin source | Hearth gap | Phase |
| --- | --- | --- | --- |
| Previous/next chapter buttons, PageUp/PageDown | `index.html:40-58`, `index.js:1968-1976`, `:1424-1435`, `playbackmanager.js:3955-3993` | Ticks only | P1 |
| Chapter bubble images | `index.js:1580-1616`, `:1957-1963` | No images or generator | P5 |
| Trickplay bubble | `index.js:1482-1563`, `:1904-1921` | None | P5 |
| Digits 0-9 seek to 10 % steps, Home/End | `index.js:1295-1301`, `:1412-1423` | None | P4 |
| Frame step with `,`/`.`, speed with Shift+,/. | `index.js:1345-1360` | None | P4 |
| Configurable skip lengths | `userSettings.js:387-405` (30 s forward, 10 s back) | Hardcoded | P2 |
| Aspect ratio contain/cover/fill | `playersettingsmenu.js:133-154`, guide `:256-265` | Absent | P2 |
| Coming-up-next at 30/35/40 s | `index.js:686-724`, `upnextdialog.js:222-261` | End-only prompt | P3 |
| Stats overlay | `playerstats.js:486-536` | Mode badge only | P3 |
| Remote/gamepad command routing | `inputManager.js:55-249` | No abstraction | P4 |
| Cast target picker | `playerSelectionMenu.js:57-120`, `RemotePlayButton.tsx:17-109` | None | Deferred |
| Live TV record/time-of-day/channel controls | `index.js:59-86`, `:185-187`, `playbackmanager.js:3198-3206` | Explicit non-goal | Out |

---

## 5. Phases

### Phase 0 — correctness prerequisites

No new UI. These are recorded bugs that would otherwise corrupt later phases.

1. Stop the seekbar arrow key from bubbling. Current `VideoPlayer.svelte:753-756`
   calls `seekBy(±5)`; the window handler at `:312-321` then adds ±10, so
   arrow keys seek 15 s (UI-008). Add `preventDefault()` and `stopPropagation()`.
2. Guard the global keydown handler (`VideoPlayer.svelte:299-303`) against
   `button`, `a`, `[role="dialog"]` and other interactive targets. Space/Enter
   on a focused button must activate the button, not toggle playback (UI-007).
3. Guard the stale next-episode response. `Detail.svelte:39-62` assigns the
   result of `findNextEpisode` after an await; fast navigation can show the
   previous episode's prompt (UI-019). Capture the item id and discard a late
   response when `data.item.id` changed.
4. Capture the green baseline: `npm run check`, `npm run test:unit`,
   `./scripts/e2e.sh video`.

**Acceptance:** all three fixes have a regression test; existing video e2e
still passes; no API or schema change.

### Phase 1 — chapter navigation

The backend already supplies `chapters` in `playback-info`; no schema change.

1. Derive the active chapter from content time using `displayTime` and the
   existing `chapterMarkers` (`VideoPlayer.svelte:126-143`).
2. Add previous/next chapter buttons to the controls row. Hide both when
   `chapters` is empty. Give each an `aria-label`.
3. Add `'chapter'` to the `openMenu` union (`:60`) and render a chapter list
   with click-to-seek and a current-item marker.
4. Make the seekbar chapter ticks (`:766-768`) clickable. They are display-only
   today. Keep the hover title (`:145-154`, `:772-779`).
5. Map PageUp/PageDown to previous/next chapter using the new key resolver
   from Phase 4, or a local handler until Phase 4 lands.
6. Seek through the content-time helper so direct play and HLS agree on the
   target. Do not add chapter data to the HLS playlist.

**Files:** `VideoPlayer.svelte`, `player/seekbar.ts` if a pure helper is useful,
`web/e2e/video.spec.ts`.
**Tests:** unit test for chapter boundary selection; e2e with a chaptered
fixture generated by ffmpeg `-metadata chapter`.
**Acceptance:** no chapters → buttons hidden; tick click, list click,
prev/next and PageUp/PageDown land on the correct boundary; no source reload;
progress reporting is unchanged.

### Phase 2 — aspect ratio, skip lengths, chrome hold

1. Add `aspectMode: 'contain' | 'cover' | 'fill'` as local rune state. Replace
   the hardcoded `object-fit: contain` at `VideoPlayer.svelte:532`. Add menu
   entries beside quality/speed. Call `subtitleManager.resize()` on change;
   fullscreen already does this at `:432-456`.
2. Add `web/src/lib/player/preferences.ts`: a validated `localStorage` helper
   under `hearth.player_preferences_v1` holding `skip_forward_seconds`,
   `skip_back_seconds` and `chrome_hide_ms`. Clamp to 1-120 s and
   1000-10000 ms. Ignore malformed JSON and out-of-range values.
3. Read the preferences in the skip buttons (`:803-822`), keyboard handler
   (`:312-321`) and seekbar arrows (`:753-756`). Expose them in the compact
   settings menu (`:956-970`).
4. Pass the configured delay into `createAutoHideChrome` (`chrome/auto-hide.ts:29`).
   Hold the chrome while the pointer is down or a modal is open, in addition
   to the current `persist` rule (`VideoPlayer.svelte:156-161`). Keep the
   `:hover`/`:focus-within` override in `chrome.css:52-59`.

**Files:** `VideoPlayer.svelte`, `player/preferences.ts` (new),
`chrome/auto-hide.ts`, `chrome/ActivityBridge.svelte`, new unit test,
`video.spec.ts`.
**Acceptance:** preference tests cover validation and clamping; e2e checks
`object-fit`, a changed skip length moving `currentTime` by the configured
delta, and chrome visibility while a menu is open. No API, schema, OpenAPI or
client regeneration in this phase.

### Phase 3 — next-episode pre-roll and stats overlay

1. Show a coming-up-next card about 30 s before the end when `auto_play_next`
   is not `no` (`Detail.svelte:46`) and a next episode exists. Reuse
   `findNextEpisode` (`lib/api/next-episode.ts:25-56`) and the Phase 0 stale
   guard. Buttons: Play now and Dismiss. Keep the end-of-video path as the
   fallback.
2. Add a compact stats panel toggled from the existing stream info control
   (`:943-955`). Source values from `transcodeStats` and HLS stats
   (`hls-engine.ts:222`). Do not remove the existing mode badge.

**Files:** `routes/watch/[itemId]/Detail.svelte`, `VideoPlayer.svelte`,
`web/e2e/series-episodes.spec.ts`.
**Acceptance:** e2e with a two-episode fixture proves the prompt appears at
the threshold, Dismiss sticks for that item, Play now uses
`goto('/watch/{id}', { replace: true })`, and a fast navigation cannot show the
wrong episode.

### Phase 4 — keyboard parity

1. Add `web/src/lib/player/input-bindings.ts`: a pure resolver mapping a key
   event plus focus context to an action. Move the inline decisions from
   `VideoPlayer.svelte:299-359` into it. Unit-test it, including the focus
   guard from Phase 0.
2. Add digits 0-9 → seek to each 10 % step, Home/End → start/end, PageUp/Down
   → chapters (Phase 1), `,`/`.` → frame step, Shift+,/. → playback speed.
   Frame step is approximate on HLS; disable or fall back to a short seek when
   exact frames are unavailable.
3. Add Media Session handlers for video: play, pause, seek and next track.
   Audio precedent: `AudioBar.svelte:120-153`. Keep media tokens out of globals.

**Acceptance:** unit tests for the resolver; e2e keyboard coverage for 0-9,
Home/End and PageUp/PageDown.
Do not import Jellyfin capability trees; ADR 069 rejected them.

### Phase 5 — trickplay previews (gated on approval)

This phase adds backend work and storage cost. Start only after explicit
approval.

**Backend**

1. Add a lazy `trickplay.generate` job registered in `REGISTRY` using the
   durable job conventions in `AGENTS.md`. Generate frames at a fixed interval
   into a sprite sheet under `HEARTH_TRANSCODE_DIR/trickplay/{file_id}/`. Use
   `asyncio.create_subprocess_exec` with an argument list and
   `asyncio.to_thread` for file work.
2. Key the cache by the file's `partial_hash` plus the interval. Bound
   concurrency, frame count and disk use with new `HEARTH_TRICKPLAY_*`
   settings; document them in `docs/guides/configuration.md` and keep
   `.env.example` consistent.
3. Serve the sprite through a media-token endpoint that re-checks item scope
   and path containment. Expose sprite URL, grid size, interval and frame
   dimensions in `playback-info`. If the response model changes, regenerate
   `docs/openapi.json` and `packages/client/src/schema.d.ts`.
4. Keep this independent of the HLS session. Do not add image streams to the
   VOD master playlist.

**Frontend**

1. On seekbar hover, use the sprite frame as the tooltip background position.
   Fall back to the plain time tooltip while generation is pending, and never
   block seeking on generation.
2. Keep chapter title display from Phase 1.

**Acceptance:** unit tests for sprite coordinate math; integration test for
token scope and containment; e2e proving the preview appears after generation;
a bounded-load check for job concurrency and disk use.

---

## 6. Deferred and explicitly out of scope

| Item | Reason |
| --- | --- |
| Cast / remote player target | No discovery or session-control API exists. DLNA/UPnP is a documented non-goal (`docs/archive/plan.md:44`). Chromecast/AirPlay would need a product decision and a new ADR before API work. |
| Live TV, EPG, recordings, channel controls | Explicit non-goal; library type `tv` means TV shows, not live TV (`app/db/models.py:92-100`). Hearth HLS is VOD by design. |
| Secondary subtitles | Backend has one subtitle selector (`playback.py:126-139`). Needs request/response and renderer changes for low likely demand. |
| Server-side playback preference sync | `localStorage` is the established pattern (ADR 067, ADR 073). Server sync needs a migration, API and generated artifacts. Revisit after Phase 2 proves value. |
| Drag scrubbing | Hearth uses click-to-seek for TV/D-pad reliability. Jellyfin's mouse drag is not a goal. |
| Full Jellyfin `DeviceProfile` trees | Rejected by ADR 069 in favour of typed, snake_case capability ceilings. |

---

## 7. Verification gates for implementation

Doc-only change now: no code, schema or generated artifact changed, so these
checks were not run. Each phase that changes code must end with the applicable
checks from `AGENTS.md`:

1. `uv run ruff format --check` and `uv run ruff check`
2. `uv run mypy app`
3. `uv run pytest` at minimum for affected tests; full suite before a PR
4. `cd web && npm run check` and `cd web && npm run build`
5. `./scripts/e2e.sh video` and the relevant reader/series specs
6. If a route, request model or response model changed:
   `uv run python scripts/export_openapi.py` and
   `uv run python scripts/generate_client.py`; commit both generated files
7. If a user-visible behaviour changed: update `docs/development/api.md`,
   `CHANGELOG.md`, and add an ADR for any new design decision (next ADR number
   is 077)
8. Add a regression test for every fix and every new contract

---

## 8. Open questions for review

1. Should chapters (P1) land before aspect ratio and skip lengths (P2)?
2. Keep `localStorage` preferences in P2, or go straight to
   `PATCH /api/v1/users/me/preferences` with a schema change?
3. Is trickplay (P5) worth the job, storage and endpoint cost for this user
   base? If not, keep the time-only hover tooltip permanently.
4. Should the coming-up-next threshold be fixed at 30 s or user configurable?
5. Is any form of cast/remote playback wanted at all? If yes, that needs its
   own product decision and ADR before planning begins.
