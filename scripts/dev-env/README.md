# text-c3po development environment (plain Docker)

A self-contained Linux environment for building and testing text-c3po —
no Orca, no cloud, just Docker. The image ships the full toolchain and the
checkout with dependencies pre-synced, so the fast unit suite runs in the
same kind of environment CI uses (`.github/workflows/tests.yml`).

## Quick start

```bash
# build the image (one-time; ~2-4 min, layer-cached afterwards)
docker build -f scripts/dev-env/Dockerfile -t text-c3po-dev scripts/dev-env

# run the fast unit suite (no network, no Ollama — by design)
docker run --rm --entrypoint bash text-c3po-dev \
  -lc 'cd /workspace/text-c3po && uv run --no-sync pytest -q'

# open an interactive workspace
docker run -it --rm --entrypoint bash text-c3po-dev \
  -lc 'cd /workspace/text-c3po && exec bash'
```

Build arguments:

| Arg | Default | Purpose |
|---|---|---|
| `REPO_URL` | `https://github.com/vshanbha/text-c3po.git` | repo baked into the image |
| `REPO_REF` | `master` | branch/tag to check out (e.g. `--build-arg REPO_REF=<your-branch>`) |
| `GH_VERSION` | `2.98.0` | gh CLI version |

## Inside the image

- Python 3.12 (Debian 12 base), `uv` — `uv sync --frozen` runs at build
- `git`, `gh`, OpenCode CLI (as user `orca`)
- checkout at `/workspace/text-c3po`, dependencies pre-installed
- `GIT_ASKPASS=/usr/local/bin/git-askpass` + `GIT_TERMINAL_PROMPT=0`:
  pass a token ephemerally with `-e GH_TOKEN=…` (never write it to a file),
  or run `gh auth login` inside the container for persistent credentials

## Re-running setup

`env-setup.sh` is idempotent — safe to re-run any time deps drift:

```bash
docker run --rm --entrypoint bash text-c3po-dev -lc \
  'cd /workspace/text-c3po && ./scripts/dev-env/env-setup.sh'
```

It installs dependencies (`uv sync --frozen`) and smoke-imports the
package. It deliberately does NOT download the whisper/Ollama models —
see caveats below. (The script exists in the baked checkout from this
branch onward; when building from another ref, pass
`--build-arg REPO_REF=<branch>` or use the devcontainer flow, which
bind-mounts your live checkout.)

## Editor-integrated (devcontainer)

`.devcontainer/devcontainer.json` builds the same image, bind-mounts your
live checkout over `/workspace/text-c3po`, fixes the container user's UID
to yours (no root-owned files on the host), keeps the venv outside the
mount (`UV_PROJECT_ENVIRONMENT=/home/orca/.venv/text-c3po`, so your host
`.venv` is never rebuilt by container runs), and re-runs `env-setup.sh`
after create. Works with VS Code / Cursor ("Reopen in Container") or the
`devcontainer` CLI:

```bash
devcontainer up --workspace-folder .
```

On attach it starts the app in Flet web mode on port 8555
(`FLET_FORCE_WEB_SERVER=true`) — open `http://localhost:8555`.

## Caveats: what runs where

| | In the container | Where it must run |
|---|---|---|
| Unit suite (`pytest`, fast, no network) | ✔ same as CI | — |
| Eval harness / Ollama probes | ✘ | needs Ollama on loopback — **manual-only**, never in CI (see AGENTS.md) |
| GUI (`python -m text_c3po.app`) | web mode only | native window → host |
| Mic / BlackHole / whisper capture | ✘ | host hardware (macOS) |

To run the container's tests against a host Ollama you would need
`--network host` plus the model pulled on the host; the supported path
for the eval gate remains the host setup in AGENTS.md.

## Files

| File | Purpose |
|---|---|
| `Dockerfile` | the image (toolchain + checkout + warm uv cache) |
| `env-setup.sh` | idempotent dependency install + import smoke check |
| `git-askpass` | env-only credential helper (contains no secret) |
