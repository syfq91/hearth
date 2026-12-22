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

<!-- impeccable:design-map -->
Name: Hearth
Colors: primary: ember #ff8a3d; secondary: sky-focus #7cc4ff; tertiary: amber-rating #eab308; neutral: obsidian #0e1116; on-primary: ember-contrast #1a1205; warning: amber-warning #e6a23c (+7 more in the sidecar)
Fonts: system-ui (display); ui-monospace (mono)
Type sizes: display 1.8rem, headline 1.1rem, title 0.95rem, body 1rem, subtitle 0.85rem, label 0.75rem, mono 0.8125rem
Spacing: xs 4px, sm 8px, md 16px, lg 20px, xl 32px, gap 16px
Radius: xs 4px, sm 6px, md 10px, full 999px
North Star: "The Hearth Room"
Rules:
- The Poster Is the Light Rule. Surfaces stay inside #0e1116 to #1f2630.
- The One Ember Rule. Ember marks one primary action per view, plus progress fills and the wordmark.
- The Border-Not-Shadow Rule. A static container gets a 1px `#2b3441` border.
Don't:
- Don't introduce a light theme, white panels, or `color-scheme: light`; the system is dark-only.
- Don't put two ember-filled buttons in one view, or use ember for body text and large fills.
- Don't use sky focus blue as a decorative accent, link color, or fill.
- Don't add shadows to inline content or cards at rest; use the steel border and tonal ramp.
- Don't fill a destructive action with solid red; coral text on a tinted hover is the established pattern.
- Don't introduce webfonts or a second display family; the system stack is the brand voice.
- Don't reintroduce a 10-foot/TV mode or spatial-navigation layer (ADR 078).
Do:
- Do keep every surface within #0e1116 to #1f2630 and let artwork supply the color.
- Do use `var(--radius)` (10px) for cards, buttons, inputs, and posters so a token change moves the whole system.
- Do give interactive elements the 3px `#7cc4ff` focus ring at 2px offset by default, and keep focus visible inside auto-hiding chrome.
- Do size in `rem` so the layout scales with the root font size.
- Do keep card titles and metadata on one ellipsized line; shelf rhythm depends on uniform card heights.
- Do express hover as `brightness(1.05–1.08)` or a step down the neutral ramp, never as a new hue.
- Do respect `prefers-reduced-motion` by clamping animations to 0.01ms and limiting transitions to subtle opacity/color cues (120ms).
Components (9): Primary Button, Ghost Button, Icon Button, Media Card, Input, Dense Input, Chip, Navigation Link, Surface Card
Map: docs/design/design-system.md
Full: .impeccable/design-full.md (read a section when you need its detail)
