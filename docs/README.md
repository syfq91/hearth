# Hearth documentation

Start with the task, not the document type. An agent should read at most two
docs before editing. `AGENTS.md` at the repository root holds the always-loaded
rules and read order.

## Start here by task

| Task | Read first | Then | Verify |
| --- | --- | --- | --- |
| Add or change an API route or schema | [API reference](development/api.md), [endpoint index](development/endpoint-index.md) | [Recipe 1](development/agent-recipes.md) | `./scripts/verify.sh` |
| Add or change a setting | [Configuration](guides/configuration.md) | [Recipe 2](development/agent-recipes.md) | `./scripts/verify.sh` |
| Add a job type | [Architecture](development/architecture.md) | [Recipe 3](development/agent-recipes.md) | `./scripts/verify.sh` |
| Change the database schema | [Architecture](development/architecture.md) | [Recipe 4](development/agent-recipes.md) | `./scripts/verify.sh` |
| Change the web UI | [`DESIGN.md`](../DESIGN.md), [Design system](design/design-system.md) | [Recipe 5](development/agent-recipes.md) | `./scripts/verify.sh` |
| Change playback or transcoding | [API reference](development/api.md) §3, [ADR index](decisions/decisions.md) | [Recipe 6](development/agent-recipes.md) | `./scripts/verify.sh` |
| Add or change a plugin | [Plugins](guides/plugins.md) | [Recipe 7](development/agent-recipes.md) | `./scripts/verify.sh` |
| Fix a bug or add a test | [Development guide](development/development.md) (test map) | [Recipe 8](development/agent-recipes.md) | Focused `pytest`, then `./scripts/verify.sh` |
| Understand a past decision | [ADR index](decisions/decisions.md) | Full ADR only if the index is not enough | — |

## Canonical homes

One home per fact. Elsewhere, link instead of copying.

| Fact | Canonical file |
| --- | --- |
| Agent rules and read order | [`AGENTS.md`](../AGENTS.md) |
| Local setup, commands, test map | [Development guide](development/development.md) |
| HTTP contract and auth flows | [API reference](development/api.md) |
| Full route list | [Endpoint index](development/endpoint-index.md) (generated) |
| Runtime topology and module layout | [Architecture](development/architecture.md) |
| Settings and environment variables | [Configuration](guides/configuration.md) |
| Deployment and maintenance | [`guides/`](guides/) |
| Design decisions | [ADRs](decisions/decisions.md) |
| Product framing and users | [`PRODUCT.md`](../PRODUCT.md) |
| Visual tokens and design rules | [`DESIGN.md`](../DESIGN.md) |
| Design rationale, mockups, generation prompts | [Design system](design/design-system.md) |
| User-facing changes | [`CHANGELOG.md`](../CHANGELOG.md) |

## Operator guides

Active. Day-to-day deployment and maintenance.

| Document | Contents |
| --- | --- |
| [Configuration](guides/configuration.md) | Environment variables, secrets, data locations |
| [Hardware Transcoding](guides/hardware-transcoding.md) | GPU setup, VAAPI drivers, render GIDs |
| [Backup and Upgrade](guides/backup-and-upgrade.md) | Backups, restores, upgrades, rollback |
| [Reverse Proxy](guides/reverse-proxy.md) | TLS and streaming through Caddy, Traefik, Nginx |
| [Troubleshooting](guides/troubleshooting.md) | Playback, scanning, permissions, database locks |
| [Plugins](guides/plugins.md) | Plugin system overview and developer guide |

## Development

Active. Architecture, local workflows, and the HTTP contract.

| Document | Contents |
| --- | --- |
| [Development](development/development.md) | Local setup, tests, generated artifacts, verification |
| [Agent Recipes](development/agent-recipes.md) | Common changes: files, symbols, stop conditions |
| [Architecture](development/architecture.md) | Runtime topology, module layout, request lifecycle |
| [API Reference](development/api.md) | REST API, authentication, playback contract, examples |
| [Endpoint Index](development/endpoint-index.md) | Generated route catalogue — use instead of reading the OpenAPI blob |
| [Frontend Decision](development/frontend-decision.md) | SvelteKit selection and frontend constraints |
| [Reader Integration](development/reader-integration.md) | EPUB, PDF, and comic reader contract |
| [Hardware Tests](development/hardware-tests.md) | VAAPI benchmark results |
| [Jellyfin Control Bar Parity Plan](development/jellyfin-control-bar-parity-plan.md) | Jellyfin-adapted player controls (implemented; status record) |

The four files named `*-audit.md` under `development/` are redirect stubs.
The audits themselves live in [`archive/audits/`](archive/audits/).

## Archive

Frozen. Kept for provenance, not as a TODO list. Do not update these files to
match new work.

| Document | Contents |
| --- | --- |
| [Archive Index](archive/README.md) | Index of the frozen archive documents below |
| [Implementation Plan](archive/plan.md) | Phased architecture and agent implementation plan |
| [Progress](archive/progress.md) | Phase-by-phase implementation history |
| [Plugin System Plan](archive/plan-plugin-system.md) | Plugin architecture and rollout plan |
| [Video Playback and Transcoding Plan](archive/video-playback-transcoding.md) | HLS playback/transcoding work plan |
| [Video Player Improvement Plan](archive/video-player-improvement-plan.md) | Web player and ASS subtitle improvements |
| [Release Checklist](archive/release-checklist.md) | 1.0.0 release acceptance checklist |

Historical audits are snapshots. Verify findings against current source.

| Audit | Contents |
| --- | --- |
| [Backend Bug Audit](archive/audits/backend-bug-audit.md) | Backend code and security review (2026-11-23) |
| [UI Bug Audit](archive/audits/ui-bug-audit.md) | Web client logic and UI review (2026-11-23) |
| [Performance Audit](archive/audits/performance-audit.md) | Benchmarks and optimization log (2024-11-09) |
| [Video Playback & Subtitle Audit](archive/audits/video-playback-subtitle-audit.md) | Playback latency and subtitle sync review |

## Design

Visual design system: normative tokens at the repository root, rationale and
mockups here.

| Document | Contents |
| --- | --- |
| [`DESIGN.md`](../DESIGN.md) | Normative tokens, rules, and component contracts |
| [Design System](design/design-system.md) | Colors, typography, spacing, and component tokens (long-form) |
| `design/*.html` | Reference mockups for login, setup, home, library, and admin |

## Reference

Background material used to design Hearth's playback and transcoding stack.
Read only when working in that area.

| Document | Contents |
| --- | --- |
| [Jellyfin Video Player Guide](reference/jellyfin-video-player-implementation-guide.md) | Jellyfin player architecture and subtitle handling |
| [Ferrofin Transcoding](reference/ferrofin-transcoding.md) | Transcoding design notes from Ferrofin |
| [Ferrofin Video Playback](reference/ferrofin-video-playback.md) | Client/server playback contract from Ferrofin |

## Decisions and notices

| Document | Contents |
| --- | --- |
| [Decisions](decisions/decisions.md) | ADRs, with a one-line index at the top |
| [Attribution](attribution.md) | TMDB and third-party notices |

## Generated artifacts

Never edit these by hand. Regenerate and commit all three together when a
route, request model, or response model changes.

- `docs/openapi.json` — `uv run python scripts/export_openapi.py`
- `packages/client/src/schema.d.ts` — `uv run python scripts/generate_client.py`
- `docs/development/endpoint-index.md` — `uv run python scripts/export_endpoint_index.py`

Each script supports `--check`. `./scripts/verify.sh` runs the full local gate,
including these three; CI additionally builds the wheel and Docker image and
runs the container and Playwright suites. `docs/assets/` contains images
referenced by the documentation.
