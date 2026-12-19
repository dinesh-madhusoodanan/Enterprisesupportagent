#!/usr/bin/env bash
# Run the Enterprise Support AI Agent locally (macOS / Linux / WSL), grounded in Microsoft's public
# support articles (learn.microsoft.com/troubleshoot, from MicrosoftDocs/SupportArticles-docs).
#
#   scripts/run-local.sh                 # install, seed, index docs (first run), start API + web
#   scripts/run-local.sh --reset         # reseed the database and re-index docs
#   scripts/run-local.sh --refresh-docs  # pull the latest Microsoft articles
#   scripts/run-local.sh --api-only      # start only the API
#   scripts/run-local.sh --skip-install
#
# Settings come from .env in the repo root (copy .env.example).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RESET=0; REFRESH=0; SKIP_INSTALL=0; API_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --reset) RESET=1 ;;
    --refresh-docs) REFRESH=1 ;;
    --skip-install) SKIP_INSTALL=1 ;;
    --api-only) API_ONLY=1 ;;
    *) echo "unknown option $arg"; exit 2 ;;
  esac
done

need() { command -v "$1" >/dev/null 2>&1 || { echo "Missing '$1'. $2" >&2; exit 1; }; }
need uv "Install: curl -LsSf https://astral.sh/uv/install.sh | sh"
need git "Install git from https://git-scm.com/downloads"
if [ "$API_ONLY" = 0 ]; then
  need node "Install Node.js 22+ from https://nodejs.org"
  need pnpm "Install pnpm: npm install -g pnpm@10 (or: corepack enable)"
fi

if [ -f "$ROOT/.env" ]; then
  set -a; # shellcheck disable=SC1091
  . "$ROOT/.env"; set +a
  echo "Loaded settings from .env"
else
  echo "No .env found; using defaults (offline drafter). Copy .env.example to .env to change."
fi
export LLM_PROVIDER="${LLM_PROVIDER:-offline}"
MSDOCS_PRODUCTS="${MSDOCS_PRODUCTS:-exchange,entra,intune,teams,sharepoint,m365}"
if [ "$LLM_PROVIDER" = anthropic ] && [ -z "${ANTHROPIC_API_KEY:-}" ]; then
  echo "LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is empty. Add it to .env." >&2; exit 1
fi

cd "$ROOT/backend"
[ "$SKIP_INSTALL" = 1 ] || { echo "== Installing backend dependencies"; uv sync; }
echo "== Database"
if [ "$RESET" = 1 ]; then uv run python -m app.seed --reset; else uv run python -m app.seed; fi
echo "== Microsoft support articles ($MSDOCS_PRODUCTS)"
if [ "$RESET" = 1 ] || [ "$REFRESH" = 1 ]; then
  uv run python -m app.msdocs sync --products "$MSDOCS_PRODUCTS"
else
  uv run python -m app.msdocs sync --products "$MSDOCS_PRODUCTS" --if-empty
fi
uv run python -m app.msdocs status

echo "== Starting API on http://localhost:8000 (LLM_PROVIDER=$LLM_PROVIDER)"
if [ "$API_ONLY" = 1 ]; then exec uv run uvicorn app.main:app --port 8000; fi
uv run uvicorn app.main:app --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null || true' EXIT INT TERM

cd "$ROOT"
[ "$SKIP_INSTALL" = 1 ] || { echo "== Installing frontend dependencies"; pnpm install; }
echo "== Starting web app on http://localhost:3000 (Ctrl+C stops both)"
pnpm dev
