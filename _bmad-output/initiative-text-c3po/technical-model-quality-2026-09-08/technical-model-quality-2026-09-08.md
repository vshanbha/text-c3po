# Deep Recon — Model quality smoke (technical, E1 gate precursor)

Date: 2026-09-08 · Target: blueprint §5 E1 gate (5-lang × 5-sentence matrix, recorded in research.md)

Method: /api/chat with format:json, temp 0. Prompt: Translate to {lang}, respond JSON {"text":"...","source_lang":"en"} only. 5 EN sentences → German + French, on lfm2.5:latest and mistral:latest. 20/20 calls succeeded, 20/20 JSON-valid.

## Results

| Model | Lang | JSON-valid | Latency warm avg | Sample |
|---|---|---|---|---|
| lfm2.5:latest | German | 5/5 | ~3.5s (cold 6.8s) | Wo ist der Bahnhof? / Vielen Dank für Ihre Hilfe. |
| lfm2.5:latest | French | 5/5 | ~3.5s | Où se trouve la gare ? / Je voudrais un café, s'il vous plaît. |
| mistral:latest | German | 5/5 | ~1.4s (cold 4.8s) | Wo befindet sich der Bahnhof? / Die Sitzung beginnt um drei Uhr. |
| mistral:latest | French | 5/5 | ~1.5s | La réunion débute à trois heures. / Où se trouve la gare de trains ? |

Qualitative:
- lfm2.5 consistent formal-Sie in German; mistral mixes informal opening with formal close, drops article (Ich hätte gerne Kaffee).
- French both use polite vous-forms; mistral calque "gare de trains" vs native "la gare".
- mistral ~2.3x faster warm; both fit utterance-level latency budget when paired with ASR ~0.4s/9s audio.

## Implications for E1

- Structured JSON contract holds 100% without parse-retry loop for both models.
- Default lfm2.5 justified on register consistency; mistral is speed alternative.
- Full harness must extend to all 23 blueprint languages and record per-language scores; repeatable so new Ollama models can be tested anytime.
- Backend stays model-agnostic; languages stay aspirational per blueprint §2.1.

## Next

- E1 story: build repeatable eval harness (5 sentences × N languages × M models → research.md table).
- E4 story: full 23-language matrix + latency budget verification (<3s end-to-end per utterance).

## E1 gate — 5x5 smoke (2026-09-08)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|
| lfm2.5:latest | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 100% | PASS |

No invalid cells — every model cell JSON-valid.

## E1 gate — 5x5 smoke (2026-09-09)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|
| lfm2.5:latest | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 100% | PASS |

No invalid cells — every model cell JSON-valid.

## E1 gate — 5x5 smoke (2026-09-09)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|
| lfm2.5:latest | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 100% | PASS |

No invalid cells — every model cell JSON-valid.

## E4 gate — 23x5 full matrix (2026-09-11)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 23 languages.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm2.5:latest | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115/115 | 100% | PASS |

No invalid cells — every model cell JSON-valid.

## E4 gate — 23x5 full matrix, gemma4:e4b-mlx (2026-09-14, superseded by corrected rerun below)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 23 languages.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemma4:e4b-mlx | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115/115 | 100% | PASS |

No invalid cells — every model cell JSON-valid.

## Model capability — support matrix, gemma4:e4b-mlx (2026-09-14, superseded — identity echoes)

Supported = JSON-valid AND formal differs from the input sentence (echoes prove the model cannot render the target). Rescored from the gate run above — no extra calls.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Supported |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemma4:e4b-mlx | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 3/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 113 |

Echoes (valid JSON, unsupported target):

- ECHO gemma4:e4b-mlx | English | sentence 4
- ECHO gemma4:e4b-mlx | English | sentence 5

## E4 gate — 23x5 full matrix, gemma4:e4b-mlx (2026-09-14, authoritative)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 23 languages.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemma4:e4b-mlx | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115/115 | 100% | PASS |

No invalid cells — every model cell JSON-valid.

## Model capability — support matrix, gemma4:e4b-mlx (2026-09-14, authoritative — 115/115)

Supported = JSON-valid AND formal differs from the input sentence (echoes prove the model cannot render the target). Rescored from the gate run above — no extra calls.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Supported |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemma4:e4b-mlx | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115 |

No echoes — every valid cell rendered the target.

## E4 gate — 23x5 full matrix, lfm2.5:latest (2026-09-14)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 23 languages.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm2.5:latest | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115/115 | 100% | PASS |

No invalid cells — every model cell JSON-valid.

## Model capability — support matrix, lfm2.5:latest (2026-09-14 — 109/115)

Supported = JSON-valid AND formal differs from the input sentence (echoes prove the model cannot render the target). Rescored from the gate run above — no extra calls.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Supported |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm2.5:latest | 5/5 | 5/5 | 4/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 4/5 | 5/5 | 5/5 | 4/5 | 5/5 | 4/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 3/5 | 5/5 | 109 |

Echoes (valid JSON, unsupported target):

- ECHO lfm2.5:latest | Bangla | sentence 4
- ECHO lfm2.5:latest | Greek | sentence 4
- ECHO lfm2.5:latest | Kannada | sentence 4
- ECHO lfm2.5:latest | Persian | sentence 4
- ECHO lfm2.5:latest | Urdu | sentence 4
- ECHO lfm2.5:latest | Urdu | sentence 5

## E1 gate — 5x5 smoke 14:14 (2026-10-08)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|
| ornith-1.5:9b | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E1 gate — 5x5 smoke 11:48 (2026-11-23)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E4 gate — 23x5 full matrix 12:26 (2026-11-23)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 23 languages.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115/115 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E4 gate — 23x5 full matrix 12:26 — capability (2026-11-23)

Supported = JSON-valid with a usable formal that differs from the input sentence (echo/blank/malformed cells prove the model did not render the target). Rescored from the gate run above — no extra calls.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Supported |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115 |

No unsupported cells — every valid cell rendered the target.

## E1 gate — 5x5 smoke 14:46 (2026-11-23)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 100% | PASS |
| ornith-1.5:9b | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E4 gate — 23x5 full matrix 14:48 (2026-11-23)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 23 languages.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115/115 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E4 gate — 23x5 full matrix 14:48 — capability (2026-11-23)

Supported = JSON-valid with a usable formal that differs from the input sentence (echo/blank/malformed cells prove the model did not render the target). Rescored from the gate run above — no extra calls.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Supported |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115 |

No unsupported cells — every valid cell rendered the target.

## E1 gate — 5x5 smoke 18:02 (2026-11-23)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 100% | PASS |
| ornith-1.5:9b | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E4 gate — 23x5 full matrix 18:04 (2026-11-23)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 23 languages.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115/115 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E4 gate — 23x5 full matrix 18:04 — capability (2026-11-23)

Supported = JSON-valid with a usable formal that differs from the input sentence (echo/blank/malformed cells prove the model did not render the target). Rescored from the gate run above — no extra calls.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Supported |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115 |

No unsupported cells — every valid cell rendered the target.

## E1 gate — 5x5 smoke 09:08 (2026-11-24)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 100% | PASS |
| ornith-1.5:9b | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E4 gate — 23x5 full matrix 09:10 (2026-11-24)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 23 languages.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Valid | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115/115 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E4 gate — 23x5 full matrix 09:10 — capability (2026-11-24)

Supported = JSON-valid with a usable formal that differs from the input sentence (echo/blank/malformed cells prove the model did not render the target). Rescored from the gate run above — no extra calls.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Supported |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115 |

No unsupported cells — every valid cell rendered the target.


## Post-migration gate sections (merged from the ghost default-path file, 2026-11-25 — see _DEFAULT_RESEARCH_PATH fix)

## E1 gate — 5x5 smoke 13:14 (2026-11-25)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Lang | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 25/25 | 100% | PASS |
| ornith-1.5:9b | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 25/25 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E4 gate — 23x5 full matrix 13:16 (2026-11-25)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 23 languages.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Valid | Lang | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115/115 | 114/115 | 100% | FAIL |

No invalid cells — every cell JSON-valid.

Language mismatches (target-relative check on formal+informal):

- LANG-FAIL lfm3 | Tamil | informal | sentence 1

## E4 gate — 23x5 full matrix 13:16 — capability (2026-11-25)

Supported = JSON-valid with a usable formal that differs from the input sentence (echo/blank/malformed cells prove the model did not render the target). Rescored from the gate run above — no extra calls.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Supported |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115 |

No unsupported cells — every valid cell rendered the target.

## E1 gate — 5x5 smoke 14:56 (2026-11-25)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Lang | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 25/25 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E1 gate — 5x5 smoke 16:17 (2026-11-25)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Lang | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 25/25 | 100% | PASS |
| ornith-1.5:9b | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 25/25 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E4 gate — 23x5 full matrix 16:19 (2026-11-25)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 23 languages.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Valid | Lang | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115/115 | 114/115 | 100% | PASS (within threshold) |

No invalid cells — every cell JSON-valid.

Language mismatches (target-relative check on formal+informal — reported always; the gate fails only over the Lang threshold):

- LANG-FAIL lfm3 | Danish | formal | sentence 1

## E4 gate — 23x5 full matrix 16:19 — capability (2026-11-25)

Supported = JSON-valid with a usable formal that differs from the input sentence (echo/blank/malformed cells prove the model did not render the target). Rescored from the gate run above — no extra calls.

| Model | af | ar | bn | zh | da | nl | en | fr | de | el | gu | hi | kn | mr | fa | pt | ru | es | sv | ta | te | ur | vi | Supported |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 115 |

No unsupported cells — every valid cell rendered the target.

## E1 gate — 5x5 smoke 12:12 (2026-12-09)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Lang | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 25/25 | 100% | PASS |
| ornith-1.5:9b | 3/5 | 5/5 | 5/5 | 5/5 | 5/5 | 23/25 | 23/23 | 92% | FAIL |

Failures:

- FAIL ornith-1.5:9b | German | sentence 1
- FAIL ornith-1.5:9b | German | sentence 2

## E1 gate — 5x5 smoke 12:18 (2026-12-09)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Lang | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|
| ornith-1.5:9b | 5/5 | 5/5 | 5/5 | 5/5 | 4/5 | 24/25 | 24/24 | 96% | PASS |

Failures:

- FAIL ornith-1.5:9b | Chinese | sentence 3

## E1 gate — 5x5 smoke 15:31 (2026-12-09)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Lang | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|
| lfm3 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 25/25 | 100% | PASS |

No invalid cells — every cell JSON-valid.

## E1 gate — 5x5 smoke 15:31 (2026-12-09)

Target: http://127.0.0.1:11434 (loopback only). Matrix: 5 sentences x 5 languages.

| Model | de | fr | es | hi | zh | Valid | Lang | Score | Gate |
|---|---|---|---|---|---|---|---|---|---|
| lfm3:latest | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 25/25 | 25/25 | 100% | PASS |

No invalid cells — every cell JSON-valid.
