#!/usr/bin/env bash
# Run every local check that CI requires, in CI order.
#
#   ./scripts/verify.sh                       full chain
#   SENJYA_VERIFY_SKIP_WEB=1 ./scripts/verify.sh   backend checks only
#
# Run this before opening a pull request. Individual commands remain available
# in docs/development/development.md when you need a focused check.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

printf '%s\n' '[verify] ruff format'
uv run ruff format --check
printf '%s\n' '[verify] ruff check'
uv run ruff check
printf '%s\n' '[verify] mypy'
uv run mypy app plugins
printf '%s\n' '[verify] pip-audit (production dependencies)'
AUDIT_REQUIREMENTS="$(mktemp)"
trap 'rm -f "$AUDIT_REQUIREMENTS"' EXIT
uv export --frozen --no-dev --no-emit-project --format requirements-txt -o "$AUDIT_REQUIREMENTS"
# CVE-2026-137940: no fix version yet; affects PIL.ImageMath DIV_I/MOD_I only (unused here).
uv run pip-audit -r "$AUDIT_REQUIREMENTS" --ignore-vuln CVE-2026-137940
rm -f "$AUDIT_REQUIREMENTS"
trap - EXIT
printf '%s\n' '[verify] OpenAPI schema'
uv run python scripts/export_openapi.py --check
printf '%s\n' '[verify] TypeScript client'
uv run python scripts/generate_client.py --check
printf '%s\n' '[verify] endpoint index'
uv run python scripts/export_endpoint_index.py --check
printf '%s\n' '[verify] pytest'
uv run pytest -q

if [ "${SENJYA_VERIFY_SKIP_WEB:-0}" != "1" ]; then
  printf '%s\n' '[verify] web type check, unit tests and build'
  (
    cd web
    npm run check
    npm run knip
    npm run test:unit
    npm run build
  )
else
  printf '%s\n' '[verify] web checks skipped'
fi

printf '%s\n' '[verify] all checks passed'
