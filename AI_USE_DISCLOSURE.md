# AI Use Disclosure — text-c3po

AI assistants were used to plan, implement, review and document this project.
Model attribution is derived from the OpenCode session store and recorded in
`AI_SESSION_LOG.md`; it is not estimated.

## Models used

Across 32 recorded sessions (2026-09-08 → 2026-12-12), working in OpenCode:

- `muse-spark-1.3-contributor` — primary model for the initial BMAD planning and
  E1 implementation/review sessions (September 2026).
- `qwen3.8-flash` — implementation subagent (`general`) in two early story-1
  scaffold sessions.
- `mimo-v2.5:5` — single bootstrap call.
- `iceman-contributor-free` — contextual-translation session (Oct–Nov 2026).
- `mimo-v2.6-flash` — dominant model from November 2026 onward, including the
  large fixes/gate/BMAD-v7 campaign and the repo move.
- `hy4-flash` — main model for the session that authored this disclosure and
  the session log (December 2026).

## What AI did

- Authored and refined planning artifacts (PRD, UX, architecture spine, epic
  specs and stories) in the BMAD v7 ticket tree.
- Implemented the Flet desktop shell, translation core, audio capture/ASR, live
  session UI and eval harness; wrote and ran unit tests and reviews.
- Refined translation prompts and the eval/gate policy (lfm3-only gate, thinking
  only on the long-input ladder rung, informal-language coverage).
- Updated workspace skills/agent instructions and this project's documentation.

## Tools and artifacts

- Harness: OpenCode (agents: `build`, `bmad-builder`, `bmad-dev`, `general`,
  `explore`, `reviewer`).
- Local services during verification: Ollama (lfm3), whisper-server, ffmpeg,
  BrowserOS neo for Flet web-build E2E checks.
- Disclosed artifacts: `AI_SESSION_LOG.md` (full per-session attribution) and
  this file.

## Status

Attribution is store-sourced and factual; per-session commit/decision detail is
marked "not reconstructed" where session titles alone were insufficient. Human
review of this disclosure and the session log is pending.
