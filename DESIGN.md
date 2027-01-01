# Senjya design system

Senjya comes from *senja*, Malay for dusk. The look is a dusty-mauve sunset: muted plum sky, a warm peach sun and a calm horizon. Dark is the default theme because media is mostly watched in the dark.

## Colour tokens

Components use these tokens only, never raw hex values.

| Token | Dark | Light | Use |
|---|---|---|---|
| `--bg` | `#2A2430` | `#FFF8F1` | Page background |
| `--surface` | `#342D3B` | `#FFFFFF` | Cards, sidebar, menus |
| `--surface-raised` | `#403748` | `#F6EAF0` | Hover, selected row (`--surface-hover`) |
| `--border` | `#4F4559` | `#EADDE2` | Decorative dividers |
| `--border-strong` | `#95889F` | `#8F7F8E` | Input and control outlines |
| `--text` | `#FFF4EA` | `#5B4668` | Main text |
| `--text-muted` | `#CDBFD3` | `#6E5C78` | Metadata, captions |
| `--accent` | `#FFB3A7` | `#7A5E86` | Primary buttons, links, progress |
| `--on-accent` | `#2A2430` | `#FFFFFF` | Text on accent |
| `--focus` | `#FFE0A3` | `#5B4668` | Focus ring |
| `--success` | `#8FDDB8` | `#1F6E50` | Online, done |
| `--warning` | `#FFE0A3` | `#805300` | Transcoding, attention |
| `--danger` | `#FF9CAA` | `#A52A45` | Errors, delete |

Brand-only colours (logo and artwork): sky `#8E7299`, sun `#FFE0A3`, horizon `#FFB3A7`. Video player letterbox/backdrop token: `--player-bg` (`#000`).

Theme setting: **System / Dark / Light**, default System (stored in `localStorage` under `senjya:theme`). `data-theme` is set on `<html>` before first paint in `web/src/app.html` to avoid a flash; falls back to dark.

## Typography

- Family: `Outfit, system-ui, sans-serif`. Self-hosted Latin `.woff2` files live in `web/static/fonts/` with SIL OFL 1.1 `LICENSE`.
- Weights: 400 body, 500 labels, 600 headings and wordmark.
- Scale (rem): 0.75, 0.875, 1, 1.25, 1.5, 2. Line height 1.5 for body, 1.2 for headings.

## Spacing and shape

- Spacing: 4, 8, 12, 16, 24, 32, 48 px.
- Layout: max content width `1400px` centered; padding `0.75rem` on compact viewports (<720px) and `1.25rem` on desktop.
- Shelves & grids: horizontal scroll-snap shelves use `clamp(140px, 18vw, 200px)` columns with `1rem` gaps; detail views split `minmax(280px, 440px) 1fr` (items) or `minmax(180px, 260px) 1fr` (series, music, books), collapsing to one column below 720px.
- Radius: 8 px controls (`--radius-sm`), 12 px cards (`--radius`), 20 px dialogs (`--radius-lg`), full for pills (`--radius-full`).
- Touch targets: at least 44 px on coarse pointers.

## Components

- **Primary button:** `--accent` fill, `--on-accent` text. One per view.
- **Secondary button:** transparent, `--border-strong` outline, `--text`.
- **Media card:** 2:3 poster (16:9 for episodes, 1:1 for music albums), title below, muted metadata, 4 px accent progress bar.
- **Navigation:** topbar on desktop, responsive compact nav on phones. Active item uses `--text` colour and weight 600 only, with no fill or underline.
- **Player & readers:** video player stays dark (`data-theme-scope="dark"`) in both themes with controls on a dark scrim. Persistent bottom audio dock (`AudioBar`) uses tabular timestamps. EPUB/PDF/comic readers are full-bleed with minimal floating chrome.
- **Focus:** 2 px `--focus` outline with 2 px offset. Never remove it.
- **Motion:** 150 to 200 ms ease-out; respect `prefers-reduced-motion`.

## Logo

Implemented in `web/src/lib/components/Logo.svelte` (variants: `mark`, `horizontal`, `stacked`). The mark is identical in both themes.

- **Wordmark:** lowercase `senjya`, Outfit 600, letter spacing -0.01em, colour `--text`.
- **Horizontal** (headers): mark, then wordmark. Gap 0.24 × mark height; font size 0.72 × mark height.
- **Stacked** (login, setup): mark above wordmark. Gap 0.15 × mark height; font size 0.36 × mark height.
- Keep clear space of a quarter of the mark's width. Do not recolour, stretch or add shadows.
