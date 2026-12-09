---
title: "Drop ornith-1.5:9b from the test path; lfm3 is the gate model"
template: decision-record
version: 1.1.0
description: "Recording any decision: context, options, choice and consequences."
not_for: "Asking someone to approve the choice (`proposal`)."
paced: true
facilitation_order: [context, decision-drivers?, options-considered, decision, consequences, confirmation?, links?, status]
guidance: guidance-planning
rubric: rubric-planning
status: final
created: 2026-12-09
updated: 2026-12-09
---

# Drop ornith-1.5:9b from the test path; lfm3 is the gate model

## Status

accepted — decided by vshanbha, 2026-12-09.

## Context

The eval gate runs locally on the owner's Mac. ornith-1.5:9b is 6.6 GB and sits
fully on GPU (`ollama ps`, 2026-10-08); lfm3 is 1.7 GB. Every gate run that
includes ornith slows the machine, and the 2026-12-09 post-merge runs failed
intermittently at the transport level — two German sentences hit `ReadTimeout`
(run 1, 23/25 FAIL) and one Chinese sentence hit
`"model runner has unexpectedly stopped... resource limitations"` (run 2,
24/25 PASS) — never a JSON-contract or target-language error. Under the same
dependency bumps (flet 1.1.4, fastapi 0.165.2, langchain-ollama 1.2.0) the
unit suite (230 passed), the web smoke test, and lfm3 (25/25, twice) are all
green, so the transport failures are resource pressure, not a regression in
the merged versions.

Two facts shape the decision. The product is model-agnostic by design: the
picker lists whatever `/api/tags` returns on the user's machine (R4/FR-4), so
no user needs ornith. And the tests verify our wiring — the JSON contract,
structured output handling, language names in and out — not translation
quality, which belongs to the model and is not ours to build.

## Decision drivers

1. A local test must not degrade the machine it runs on.
2. The gate tests the contract and wiring we own; translation quality is the
   model's property, exercised through any installed model.
3. A model that is not universally installed must not be a test dependency.

## Options considered

**Keep ornith in the gate (status quo, both models).** The strongest case:
ornith won the 2026-11-23 quality judge 9–0 with 3 ties over 12 DE+ES pairs,
so it is the better translator, and a second model in the matrix would catch a
quality regression lfm3 alone cannot. Against the drivers: it stalls the
machine on every run, its failures are transport-level flakiness that erodes
trust in the gate, and it contradicts the principle that tests need no
particular model installed.

**Make ornith optional (run it only when the machine allows).** Keeps the
quality comparison available on a good day without blocking a quick gate.
Against the drivers: the gate then means different things on different runs,
"optional" failures still slow the machine whenever it is included, and the
mandated pipeline wants one repeatable command, not a discretionary one.

**Drop ornith from the test path; lfm3 is the only gate model.** Fast,
repeatable, machine-safe, and honest about what a conformance gate checks.
The cost: the live quality comparison against the stronger model disappears
from the routine gate.

## Decision

We will remove ornith-1.5:9b from the code and test path entirely — the
eval-harness gate command, test and benchmark defaults, and every doc comment
that names it as a test model — and run the gate on lfm3 alone. ornith's past
gate results and the 2026-11-23 quality comparison stay in `_bmad-output/`
unchanged as history. The product keeps its model-agnostic picker: any
installed model remains selectable at runtime; only our tests stop requiring
ornith.

It won because lfm3 is smaller (1.7 GB vs 6.6 GB GPU-resident), has passed
every recent run including both post-merge gates, and the tests are wiring
checks that any conforming model can satisfy — while a 6.6 GB test dependency
that slows the owner's machine cannot be part of a routine local gate.

## Consequences

- **Easier:** the gate runs fast and repeatable; the machine stays
  responsive; one model means one row to read; no test requires a model that
  users may not have installed.
- **Harder:** no routine signal on translation quality — a lfm3 quality
  regression on some language would not surface in conformance, which checks
  JSON validity and target language only. Quality comparisons become an
  explicit, deliberate act (a benchmark run against a chosen heavy model),
  not something the gate does implicitly.
- **Costs:** the "which model by language combos are actually good" story in
  the blueprint leans on multi-model runs; those runs now happen only on
  demand and on a machine chosen for it.
- **Follow-up work:** strip ornith from the gate command, benchmark defaults,
  unit-test fixtures and doc comments; re-run the gate to confirm green on
  lfm3 alone.

## Confirmation

Re-run `PYTHONPATH=src python -m text_c3po.services.eval_harness --models lfm3`
after the removal: 25/25 PASS with the machine responsive throughout.
Afterwards, `grep -r ornith src/ tests/ AGENTS.md TEST-PLAN.md` shows only
prohibition comments and dated evidence (the num_ctx note in
`translation.py`, TEST-PLAN rows) — no command, default, or fixture names
it as a test model.

**Verified 2026-12-09:** both checks pass — `--models lfm3` gate 25/25
Valid + 25/25 Lang (100%), and a bare run (no `--models`) gates
`lfm3:latest` only, 25/25 PASS, with the machine responsive throughout.

## Links

- Quality comparison (history): `_bmad-output/initiative-text-c3po/quality-eval-2026-11-23/judge-report.md`
- Prior gate evidence (history): `_bmad-output/initiative-text-c3po/technical-model-quality-2026-09-08/technical-model-quality-2026-09-08.md`
- Model-agnostic requirement: R4 (FR-4) in `initiative-text-c3po.md`
