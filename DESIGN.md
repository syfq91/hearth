# Senjya design system

Senjya comes from *senja*, Malay for dusk. The look is a sunset: indigo sky, a warm sun and a calm horizon. Dark is the default theme because media is mostly watched in the dark.

## Colour tokens

Components use these tokens only, never raw hex values.

| Token | Dark | Light | Use |
|---|---|---|---|
| `--bg` | `#140F2A` | `#FFF4E6` | Page background |
| `--surface` | `#1E1740` | `#FFFFFF` | Cards, sidebar, menus |
| `--surface-raised` | `#2A2155` | `#FFE8CC` | Hover, selected row |
| `--border` | `#3A2F6B` | `#E8D5BC` | Decorative dividers |
| `--border-strong` | `#756AAE` | `#93806A` | Input and control outlines |
| `--text` | `#FFF1E0` | `#2E1F66` | Main text |
| `--text-muted` | `#BDB3D9` | `#655A86` | Metadata, captions |
| `--accent` | `#FF8A65` | `#B8353F` | Primary buttons, links, progress |
| `--on-accent` | `#140F2A` | `#FFFFFF` | Text on accent |
| `--focus` | `#FFD166` | `#2E1F66` | Focus ring |
| `--success` | `#6FD6A8` | `#17694A` | Online, done |
| `--warning` | `#FFD166` | `#805300` | Transcoding, attention |
| `--danger` | `#FF7A8A` | `#A51D3A` | Errors, delete |

Brand-only colours (logo and artwork): sky `#2E1F66` to `#8A2F6B`, sun `#FFD166` to `#FF5A5F`.

Theme setting: **System / Dark / Light**, default System (stored in `localStorage` under `senjya:theme`). `data-theme` is set on `<html>` before first paint in `web/src/app.html` to avoid a flash; falls back to dark.

## Typography

- Family: `Outfit, system-ui, sans-serif`. Self-hosted Latin `.woff2` files live in `web/static/fonts/` with SIL OFL 1.1 `LICENSE`.
- Weights: 400 body, 500 labels, 600 headings and wordmark.
- Scale (rem): 0.75, 0.875, 1, 1.25, 1.5, 2. Line height 1.5 for body, 1.2 for headings.

## Spacing and shape

- Spacing: 4, 8, 12, 16, 24, 32, 48 px.
- Radius: 8 px controls (`--radius-sm`), 12 px cards (`--radius`), 20 px dialogs (`--radius-lg`), full for pills (`--radius-full`).
- Touch targets: at least 44 px on coarse pointers.

## Components

- **Primary button:** `--accent` fill, `--on-accent` text. One per view.
- **Secondary button:** transparent, `--border-strong` outline, `--text`.
- **Media card:** 2:3 poster (16:9 for episodes), title below, muted metadata, 4 px accent progress bar.
- **Navigation:** topbar on desktop, responsive compact nav on phones. Active item uses `--text` colour and weight 600 only, with no fill or underline.
- **Player:** always dark (`data-theme-scope="dark"`), in both themes. Controls sit on a dark scrim.
- **Focus:** 2 px `--focus` outline with 2 px offset. Never remove it.
- **Motion:** 150 to 200 ms ease-out; respect `prefers-reduced-motion`.

## Logo

Implemented in `web/src/lib/components/Logo.svelte` (variants: `mark`, `horizontal`, `stacked`). The mark is identical in both themes.

- **Wordmark:** lowercase `senjya`, Outfit 600, letter spacing -0.01em, colour `--text`.
- **Horizontal** (headers): mark, then wordmark. Gap 0.24 × mark height; font size 0.72 × mark height.
- **Stacked** (login, setup): mark above wordmark. Gap 0.15 × mark height; font size 0.36 × mark height.
- Keep clear space of a quarter of the mark's width. Do not recolour, stretch or add shadows.
