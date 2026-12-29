# Chart

Stack: SvelteKit 3, Svelte 5 runes, strict TypeScript, Vite 8, vanilla CSS (static SPA served by FastAPI/SQLite)
Platforms: web (desktop, mobile, and TV browsers; installable PWA; dark-only)
Visits: on

## Top tasks
1. Resume video, book, or music playback (starts on `/`)
2. Browse libraries and start media (starts on `/library/[libraryId]`, `/music`, `/books`)

## Users and context
Household members using Hearth from desktop web browsers, mobile devices, and TV apps.

## Brand
- Color: `#ff8a3d` accent (`--accent`), `#0e1116` background (`--bg`), `#161b22` / `#1f2630` surfaces, `#7cc4ff` focus ring (`--focus-ring`) — all from `web/src/app.css`
- Type: system UI sans stack (`system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif`) and `--font-mono`
- Keep: dark-only `color-scheme: dark`, `#ff8a3d` warm amber accent, `#7cc4ff` focus ring, and system fonts (kept for now per owner, 2026-12-29)
- Style: none

## Accepted
- `hover-no-focus`: global `:focus-visible` rule in `web/src/app.css` (`outline: 3px solid var(--focus-ring); outline-offset: 2px;`) covers controls across the app (2026-12-29)
- `edge-stripe` (alerts/notices only): `border-left: 3px solid var(--danger)` on `Banner.svelte` and status/error banners is a functional alert indicator, not a decorative card stripe (2026-12-29)

## Off limits
- None
