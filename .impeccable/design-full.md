---
name: Hearth
description: Your media, your server.
colors:
  obsidian: "#0e1116"
  charcoal: "#161b22"
  slate-highlight: "#1f2630"
  steel-border: "#2b3441"
  silver: "#e6edf3"
  slate-muted: "#9aa7b4"
  ember: "#ff8a3d"
  ember-contrast: "#1a1205"
  sky-focus: "#7cc4ff"
  amber-rating: "#eab308"
  amber-warning: "#e6a23c"
  coral-danger: "#ff6b6b"
  green-watched: "#15803d"
typography:
  display:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"
    fontSize: "1.8rem"
    fontWeight: 700
    lineHeight: 1.25
  headline:
    fontSize: "1.1rem"
    fontWeight: 600
    lineHeight: 1.25
  title:
    fontSize: "0.95rem"
    fontWeight: 600
    lineHeight: 1.3
  body:
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
  subtitle:
    fontSize: "0.85rem"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.2
  mono:
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.4
rounded:
  xs: "4px"
  sm: "6px"
  md: "10px"
  full: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "20px"
  xl: "32px"
  gap: "16px"
components:
  button-primary:
    backgroundColor: "{colors.ember}"
    textColor: "{colors.ember-contrast}"
    rounded: "{rounded.md}"
    padding: "0.6rem 1.6rem"
  button-ghost:
    backgroundColor: "{colors.slate-highlight}"
    textColor: "{colors.silver}"
    rounded: "{rounded.md}"
    padding: "0.6rem 1.1rem"
  button-ghost-icon:
    backgroundColor: "{colors.slate-highlight}"
    textColor: "{colors.silver}"
    rounded: "{rounded.md}"
    padding: "0.6rem"
    size: "2.5rem"
  chip:
    backgroundColor: "{colors.slate-highlight}"
    textColor: "{colors.silver}"
    rounded: "{rounded.full}"
    padding: "0 0.5rem"
  input:
    backgroundColor: "{colors.obsidian}"
    textColor: "{colors.silver}"
    rounded: "{rounded.md}"
    padding: "0.55rem 0.7rem"
  input-dense:
    backgroundColor: "{colors.slate-highlight}"
    textColor: "{colors.silver}"
    rounded: "{rounded.sm}"
    padding: "0.45rem 0.6rem"
  nav-link:
    textColor: "{colors.slate-muted}"
    rounded: "{rounded.md}"
    padding: "0.25rem 0.35rem"
  surface-card:
    backgroundColor: "{colors.charcoal}"
    textColor: "{colors.silver}"
    rounded: "{rounded.md}"
    padding: "1.5rem"
  media-card:
    rounded: "{rounded.md}"
---

# Design System: Hearth

Token values above are normative for agents and tooling. The long-form catalogue — component rationale, reference mockups in `docs/design/*.html`, and Stitch generation prompts — lives in [`docs/design/design-system.md`](docs/design/design-system.md). Keep that file for narrative; change tokens here.

## Overview

**Creative North Star: "The Hearth Room"**

Hearth is a dark room where the poster is the light source. The interface holds one warm ember (#ff8a3d) against an obsidian canvas (#0e1116) so that cover art, film stills, and album sleeves carry the color while the chrome around them recedes into charcoal. It is a household room, not a control room: someone flops onto the couch, opens a browser, and resumes the thing they were watching last night.

Everything is proportional. Type, spacing, card widths, and hit targets are in `rem`, so raising the root font size scales the whole room instead of breaking it. Motion is short and functional (0.15s ease, with 0.18s for auto-hiding chrome) and collapses to near-zero under `prefers-reduced-motion`.

The system is dark-only by construction (`color-scheme: dark`) and has no separate 10-foot or TV mode (ADR 078). Standard Tab order and a sky-blue focus ring serve every viewport.

**Key Characteristics:**

- Obsidian canvas, charcoal surfaces, hairline steel borders — no light panels.
- One ember accent for primary action and playback progress; everything else neutral.
- Poster-first hierarchy with fixed 2:3, 16:9, and 1:1 media ratios.
- Horizontal scroll-snap shelves for unfinished media; vertical grids for browsing.
- Sky-blue 3px focus ring on interactive elements, with ember variants inside immersive player chrome.
- Shadows are sparse and dark, used only to lift menus, modals, and player panels.

## Colors

A four-step neutral ramp carries all structure; ember is the only saturated fill.

### Primary

- **Ember** (#ff8a3d): Primary buttons (Play, Sign in, Save), playback progress fills, the brand wordmark, active nav indicators, and link hover text. Never a background wash.
- **Ember Contrast** (#1a1205): Text and icons inside a solid ember fill. Not used on surfaces.

### Secondary

- **Sky Focus** (#7cc4ff): Keyboard focus. The global `:focus-visible` draws a 3px outline at 2px offset. It is not a decorative accent and never fills a surface.

### Tertiary

- **Amber Rating** (#eab308): Star ratings and highlighted favourite states.
- **Amber Warning** (#e6a23c): Warning borders and text in admin screens (plugin and user status).

### Neutral

- **Obsidian** (#0e1116): Page canvas, `html`/`body`, full-screen player and reader backdrop, auth input fill.
- **Charcoal** (#161b22): Topbar, audio dock, modals, dropdowns, auth card, surface cards.
- **Slate Highlight** (#1f2630): Hover fills, ghost button fill, dense form inputs, admin chips, active nav state.
- **Steel Border** (#2b3441): Every 1px structural line — card perimeters, table rows, topbar edge, input borders.
- **Silver** (#e6edf3): Titles, media names, active links, primary body text.
- **Slate Muted** (#9aa7b4): Years, episode labels, artists, metadata, inactive nav, helper text.

### Functional

- **Coral Danger** (#ff6b6b): Error text and warning borders. Destructive menu items use #e57373 text with a `rgba(229, 115, 115, 0.12)` hover wash.
- **Green Watched** (#15803d): The watched checkmark badge on cards only (5.02:1 with white text).

### Named Rules

**The Poster Is the Light Rule.** Surfaces stay inside #0e1116 to #1f2630. If a new screen needs emphasis, add artwork, weight, or spacing — never a lighter panel or a saturated fill that competes with a poster.

**The One Ember Rule.** Ember marks one primary action per view, plus progress fills and the wordmark. A second ember button on the same screen means one of them is a ghost.

## Typography

**Display / Body / Label-Mono Fonts:** The system UI stack (`system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif`) for everything human-readable; `ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace` for paths, logs, API keys, and player timecode. Hearth ships no webfonts, so text renders instantly and inherits the platform's own character.

### Hierarchy

- **Display** (700, 1.8rem, 1.25 line-height): Movie and series detail titles. Top-level page headings keep the browser default 2rem; one heading per screen.
- **Headline** (600, 1.1rem, 1.25): Shelf titles (`Continue watching`, `Next up`, `Recently added`) and section headers.
- **Title** (600, 0.95rem, 1.3): Card titles, single-line with ellipsis. Never wrap a card title to two lines; the shelf rhythm depends on it.
- **Body** (400, 1rem, 1.5): Synopses and dialog copy; prose measures cap near 60ch.
- **Subtitle** (400, 0.85rem): Secondary metadata — `{year} · {type}`, `{series} · S01E02`, artist and album. Media-card subtitles step down to 0.8rem.
- **Label** (500, 0.75rem): Chips, badges, transcode tags, job statuses.
- **Mono** (400, 0.8125rem): File paths, log lines, timecode readouts. Playback clocks use `font-variant-numeric: tabular-nums` in the UI font so digits do not jitter.

## Layout

- **Canvas:** content is centered at `max-width: 1400px` with `1.25rem` padding; `0.75rem` below 720px. Full-screen player and reader routes opt out with a zero-padding, unconstrained main.
- **Breakpoints:** 720px is the primary mobile switch (padding, detail columns, player chrome, audio dock compaction). 600px tightens the topbar further and drops nav labels; a measured `.compact` fallback hides labels whenever the grouped nav would overlap the actions. 900px is used once, for the full-screen music player.
- **Shelves:** `grid-auto-flow: column; grid-auto-columns: clamp(140px, 18vw, 200px); gap: 1rem;` with `scroll-snap-type: x proximity`, a 2rem bottom margin on the shelf, and 1.85rem square scroll arrows. Arrows scroll; they never replace scrolling.
- **Entity grids:** `repeat(auto-fill, minmax(150px, 1fr))` for library items and folders, 160px for music albums, 200px for artists and genres, with 1.25rem / 1rem gaps.
- **Detail pages:** item detail uses `minmax(280px, 440px) 1fr`; series and book detail use `minmax(180px, 260px) 1fr`. Both use a `2rem` gap and collapse to one column at 720px.
- **Admin:** definition-list fact rows (`auto 1fr` with `0.35rem 1rem` gaps), dense tables, and `0.45rem 0.6rem` control padding instead of the roomier `0.6rem 1.1rem`.
- **Spacing rhythm:** 4 / 8 / 12 / 16 / 20 / 24 / 32px, with `--gap: 1rem` as the default stack spacing.

## Elevation & Depth

Hearth is tonal first, shadow second. Depth comes from the neutral ramp (canvas → surface → highlight) and 1px steel borders. Shadows appear only on floating layers and are always black at low opacity — there are no colored glows, no soft ambient halos on cards, and no shadows on inline content.

**Shadow Vocabulary**

- `0 4px 20px rgba(0, 0, 0, 0.25)` — dropdown menus, the user menu.
- `0 12px 32px rgba(0, 0, 0, 0.45)` — modals and dialogs.
- `0 8px 30px rgba(0, 0, 0, 0.5)` — error banners and panels over video.
- `0 2px 6px rgba(0, 0, 0, 0.4)` — small badges pinned to posters.
- `0 16px 40px rgba(0, 0, 0, 0.55)` — the heaviest modal (plugin configuration).

Popovers inside the player and full-screen music view reuse the same dark-scale recipe with 0 4px 16px to 0 8px 32px shadows.

**The Border-Not-Shadow Rule.** A static container gets a 1px `#2b3441` border. If it needs a shadow to read as separate, it should be a floating layer instead.

## Shapes

One radius token does most of the work: `--radius: 10px` on cards, buttons, inputs, dropdowns, posters, and modal panels. Smaller shapes use 4px (focus ring corners, tiny links), 6px (dense admin inputs, menu items, player menu entries), and 8px (`calc(var(--radius) - 2px)` for dropdown items and audio-dock art). Pills use `999px`; avatars and circular icon buttons use `50%`. Media art is always clipped by its container's 10px radius with `overflow: hidden`, never given its own radius.

Borders are hairlines: `1px solid var(--border)`. No 2px borders, no double borders, no dashed outlines outside empty states.

## Components

**Buttons** are compact and flat. Primary (`background: var(--accent)`, `color: var(--accent-contrast)`, 600 weight, `0.6rem 1.6rem`, 10px radius) is the single action a screen exists for — Play, Sign in, Save. Auth submits use `0.6rem 1rem`; the detail Play button uses `0.6rem 1.6rem`. Hover is `filter: brightness(1.05)`, not a color change. Ghost buttons sit on `--surface-2` with a steel border and `0.6rem 1.1rem` padding; hover drops them to `--surface` (darker, not lighter). Icon-only ghosts square off to `0.6rem` padding with a `2.5rem` minimum. Disabled is `opacity: 0.6` with `cursor: default` — never a new color. Destructive menu items use #e57373 text and a `rgba(229, 115, 115, 0.12)` hover wash, not a filled red button.

**Media cards** are the atom of the product. Poster link at 10px radius, `brightness(1.08)` on hover, title at 0.95rem/600, subtitle at 0.8rem muted, both single-line ellipsized. Aspect ratios are fixed by type: 2:3 for movies and books, 16:9 for episodes and next-up stills, 1:1 for albums. Unfinished media carries a 4px progress bar pinned to the poster's bottom edge — `rgba(255, 255, 255, 0.2)` track, ember fill. Badges (episode count, watched check) sit at `0.4rem` inset, pill-shaped, with a `0 2px 6px` shadow. Card title links and some immersive controls draw a 2px ember `:focus-visible` outline; everything else uses the global sky ring.

**Shelves** own their own scroll controls: 1.85rem square ghost arrow buttons that turn ember on hover and drop to `opacity: 0.3` when disabled.

**Navigation** is a 60px sticky topbar on `--surface` with a steel bottom border and a `0 4px 20px` shadow only on its dropdown. Brand wordmark is ember, 700, 1.15rem. Links are muted at 500 weight, silver with 600 weight and `aria-current="page"` when active. A skip link is first in tab order, hidden above the viewport until focused, then ember-filled at `top: 0.75rem`. Below 600px labels collapse and icons remain; the same collapse triggers earlier through the `.compact` state when the bar is tight.

**Inputs** have two honest treatments. Auth and setup screens use obsidian fill with a 10px radius (`0.55rem 0.7rem`). Admin and profile forms use `--surface-2` with a 6px radius and tighter `0.45rem 0.6rem` padding for density, while inline detail selects use the 10px radius. Both keep the steel border, silver text, and the global focus ring. Checkboxes use `accent-color: var(--accent)`.

**Chips and badges** are pill-shaped (`999px`), `--surface-2` fill, steel border, 0.72–0.75rem text, and `0 0.5rem` padding (the active-session chip is tighter at `0.05rem 0.45rem` on `--surface`). They carry status words (`direct_play`, `hw`, `queued`), never actions. Poster badges on cards are ember-filled with `0 0.35rem` padding and a `0 2px 6px` shadow; the watched checkmark badge is green.

**Player chrome** differs by surface. The video player sets its overlays to `background: none` and floats translucent pills (`rgba(15, 18, 24, 0.58)` with `backdrop-filter: blur(8px)`, 9999px radius) for the title, transport, volume, and time readout. Its seekbar track is 5px `rgba(255, 255, 255, 0.25)` with a `rgba(255, 255, 255, 0.4)` buffered bar and ember played fill; hover, focus, or scrubbing expands it to 8px and reveals the 13px white scrub thumb. Control menus use `rgba(14, 17, 22, 0.96)` with a steel border. The shared auto-hiding chrome (`0.18s` fade, hidden cursor) is used by video and readers; readers keep the shared top gradient (`rgba(0, 0, 0, 0.85)`), and `:has(:focus-visible)` forces chrome back visible so a keyboard user can never lose the bar mid-tab.

**Audio dock** is a sticky bottom bar on `--surface` with a steel top border, 3rem square art, a 0.3rem ember seek line, tabular timestamps, and transparent ghost transport buttons that tint `--surface-2` on hover. On reader pages it becomes a floating blurred overlay with the same chrome fade.

**Full-screen music** opens as a fixed overlay capped at 1600px, with a 1:1 hero cover (`clamp(180px, 22vw, 300px)`, `0 8px 28px` shadow), a `clamp(1.5rem, 2.5vw, 2.25rem)` title, ember seek/volume sliders with ember thumbs, and a scrollable queue.

**Readers** (EPUB, PDF, comic) go full-bleed with floating 2.75rem circular edge-nav buttons, reuse the player's auto-hiding chrome, and let comics render on pure `#000` with fit-width and fit-height modes.

**Empty states** are centered, muted, and quiet: `3rem 1rem` padding, one sentence, at most one ember action to fix the emptiness.

**Modals and popovers** sit on `--surface` or a translucent obsidian at 0.9–0.96 opacity, with a steel border and the shadow vocabulary above. The plugin configuration modal is the heaviest at `0 16px 40px rgba(0, 0, 0, 0.55)`.

## Do's and Don'ts

### Do:

- **Do** keep every surface within #0e1116 to #1f2630 and let artwork supply the color.
- **Do** use `var(--radius)` (10px) for cards, buttons, inputs, and posters so a token change moves the whole system.
- **Do** give interactive elements the 3px `#7cc4ff` focus ring at 2px offset by default, and keep focus visible inside auto-hiding chrome.
- **Do** size in `rem` so the layout scales with the root font size.
- **Do** keep card titles and metadata on one ellipsized line; shelf rhythm depends on uniform card heights.
- **Do** express hover as `brightness(1.05–1.08)` or a step down the neutral ramp, never as a new hue.
- **Do** respect `prefers-reduced-motion` by clamping animations to 0.01ms and limiting transitions to subtle opacity/color cues (120ms).

### Don't:

- **Don't** introduce a light theme, white panels, or `color-scheme: light`; the system is dark-only.
- **Don't** put two ember-filled buttons in one view, or use ember for body text and large fills.
- **Don't** use sky focus blue as a decorative accent, link color, or fill.
- **Don't** add shadows to inline content or cards at rest; use the steel border and tonal ramp.
- **Don't** fill a destructive action with solid red; coral text on a tinted hover is the established pattern.
- **Don't** introduce webfonts or a second display family; the system stack is the brand voice.
- **Don't** reintroduce a 10-foot/TV mode or spatial-navigation layer (ADR 078).
