# syntax=docker/dockerfile:1
# Development/test environment image for text-c3po: plain Docker, no Orca.
#
# Contains the full toolchain (Python 3.12, uv, git, gh, OpenCode) and the
# checkout with dependencies pre-synced, so the fast unit suite runs in the
# same kind of Linux environment CI uses. Build context is scripts/dev-env/
# (this file plus the git-askpass helper).
#
#   docker build -f scripts/dev-env/Dockerfile -t text-c3po-dev scripts/dev-env
#   docker run --rm --entrypoint bash text-c3po-dev \
#     -lc 'cd /workspace/text-c3po && uv run --no-sync pytest -q'
#
# See scripts/dev-env/README.md for the full workflow and .devcontainer/
# for the editor-integrated variant.
#
# bookworm (Debian 12): bullseye's security pocket started 404ing after
# its 2026-08 EOL, so the base must be a supported distro.
FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

ARG GH_VERSION=2.98.0
ARG REPO_URL=https://github.com/vshanbha/text-c3po.git
ARG REPO_REF=master

USER root

# The base image's yarn apt source ships without its keyring (NO_PUBKEY
# failure) and yarn is not needed here.
RUN rm -f /etc/apt/sources.list.d/yarn.list \
    && apt-get update && apt-get install -y --no-install-recommends \
        curl ca-certificates xz-utils tar \
    && rm -rf /var/lib/apt/lists/*

# gh — for git over HTTPS with credentials (gh auth login inside the
# container; nothing secret is baked into this image).
RUN arch="$(dpkg --print-architecture)"; \
    curl -fsSL "https://github.com/cli/cli/releases/download/v${GH_VERSION}/gh_${GH_VERSION}_linux_${arch}.tar.gz" \
        -o /tmp/gh.tar.gz \
    && tar -xzf /tmp/gh.tar.gz -C /tmp \
    && install -m 755 "/tmp/gh_${GH_VERSION}_linux_${arch}/bin/gh" /usr/local/bin/gh \
    && rm -rf /tmp/gh.tar.gz "/tmp/gh_${GH_VERSION}_linux_${arch}" \
    && gh --version

# uv (uv.lock drives dependency installation).
RUN curl -LsSf https://astral.sh/uv/install.sh \
        | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh \
    && uv --version

# The workspace user (also the devcontainer remoteUser).
RUN useradd -m -s /bin/bash orca

# OpenCode (the coding-agent CLI), installed as orca so its auth state is
# per-user inside the container.
RUN sudo -u orca -H bash -c 'curl -fsSL https://opencode.ai/v2/install | bash' \
    && ln -sf /home/orca/.opencode/bin/opencode /usr/local/bin/opencode \
    && opencode --version

# Ephemeral git credentials: GIT_ASKPASS reads GH_TOKEN from the environment
# at call time — this file never contains a secret.
COPY git-askpass /usr/local/bin/git-askpass
RUN chmod 755 /usr/local/bin/git-askpass

ENV GIT_ASKPASS=/usr/local/bin/git-askpass \
    GIT_TERMINAL_PROMPT=0

# The checkout with dependencies pre-synced, so tests start warm. The
# devcontainer variant bind-mounts the live checkout over this path and
# re-runs env-setup.sh (uv's cache makes that fast).
RUN mkdir -p /workspace && chown orca:orca /workspace
USER orca
RUN git clone --branch "${REPO_REF}" "${REPO_URL}" /workspace/text-c3po \
    && cd /workspace/text-c3po \
    && uv sync --frozen

USER root
# Idle by default; run commands with --entrypoint/-it (see README).
CMD ["sleep", "infinity"]
