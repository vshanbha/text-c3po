#!/usr/bin/env bash
set -euo pipefail
# scripts.setup for orca.yaml — runs inside the environment against the
# checkout (Linux counterpart of the macOS-only ./setup.sh): installs the
# Python dependencies and smoke-imports the package. Idempotent; the fast
# unit suite and the eval gate stay separate (see AGENTS.md).
cd "$(dirname "$0")/../.."
echo "env-setup: repo root $(pwd)"

command -v git >/dev/null 2>&1 || { echo "env-setup: git missing" >&2; exit 1; }
command -v uv >/dev/null 2>&1 || { echo "env-setup: uv missing" >&2; exit 1; }

# Tolerate a checkout whose ownership differs from the calling user.
if ! git rev-parse --git-dir >/dev/null 2>&1; then
    git config --global --add safe.directory "$(pwd)"
fi

echo "env-setup: uv sync --frozen"
uv sync --frozen

echo "env-setup: import smoke check"
uv run --no-sync python -c "import text_c3po; print('env-setup: text_c3po import OK')"
echo "env-setup: done"
