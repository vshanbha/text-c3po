"""Fast unit tests: pure logic, zero LLM calls, no Ollama daemon needed.

Covers languages.name_for_code, runtimes.ollama_client parsing/defaults,
and services.eval_harness scoring math (run_matrix runs against an injected
stub, never the network). Live-model coverage stays manual-only under
@pytest.mark.integration plus the eval-harness gate script.
"""

import threading

import pytest

from text_c3po.languages import LANGUAGES, LANGUAGE_CODES, name_for_code
from text_c3po.runtimes.ollama_client import (
    _verbatim_names,
    check_ollama,
    list_models,
    pick_default_model,
)
from text_c3po.services.eval_harness import (
    MATRIX_LANGUAGES,
    SENTENCES,
    format_table,
    is_valid,
    passes_gate,
    run_matrix,
)


def test_languages_count_and_codes():
    assert len(LANGUAGES) == 23
    assert len(LANGUAGE_CODES) == 23
    assert {e["code"] for e in LANGUAGES} == set(LANGUAGE_CODES)


def test_name_for_code_known():
    assert name_for_code("de") == "German"
    assert name_for_code("zh") == "Chinese"
    assert name_for_code("en") == "English"
    assert name_for_code("fr") == "French"
    assert name_for_code("es") == "Spanish"
    assert name_for_code("hi") == "Hindi"


def test_name_for_code_round_trips_all():
    for entry in LANGUAGES:
        assert name_for_code(entry["code"]) == entry["name"]


def test_name_for_code_unknown_is_blank():
    assert name_for_code("xx") == ""
    assert name_for_code("") == ""
    assert name_for_code(None) == ""
    assert name_for_code("  ") == ""


def test_matrix_languages_are_known_names():
    known = {e["name"] for e in LANGUAGES}
    assert len(SENTENCES) == 5
    assert len(MATRIX_LANGUAGES) == 5
    assert set(MATRIX_LANGUAGES) <= known


def test_all_languages_cover_constant_with_codes():
    from text_c3po.services.eval_harness import ALL_LANGUAGES, _code_for

    assert len(ALL_LANGUAGES) == 23
    assert set(ALL_LANGUAGES) == {e["name"] for e in LANGUAGES}
    for name in ALL_LANGUAGES:
        assert _code_for(name) != name


def test_resolve_languages_forms():
    from text_c3po.services.eval_harness import (
        ALL_LANGUAGES,
        MATRIX_LANGUAGES,
        resolve_languages,
    )

    assert resolve_languages(None) == MATRIX_LANGUAGES
    assert resolve_languages("matrix") == MATRIX_LANGUAGES
    assert resolve_languages("all") == ALL_LANGUAGES
    assert resolve_languages("German,French") == ["German", "French"]
    assert resolve_languages("German, German") == ["German"]
    assert resolve_languages("Klingon") is None
    assert resolve_languages("") == MATRIX_LANGUAGES
    assert resolve_languages(42) is None


def test_run_matrix_custom_languages_stubbed():
    from text_c3po.services.eval_harness import run_matrix

    def stub(text, target, model):
        return {"formal": text} if target == "German" else {"error": "x"}

    results = run_matrix(
        models=["m"], translate_fn=stub, languages=["German", "French"]
    )
    summary = results["m"]
    assert (summary["valid"], summary["total"]) == (5, 10)
    assert summary["per_language"] == {"German": 5, "French": 0}
    assert len(summary["failures"]) == 5


def test_format_table_custom_languages():
    from text_c3po.services.eval_harness import format_table

    table = format_table(
        {"m": {"valid": 5, "total": 10, "per_language": {"German": 5}}},
        ["German", "French"],
    )
    header, separator, row = table.splitlines()
    assert [cell.strip() for cell in header.split("|")[1:-1]] == [
        "Model",
        "de",
        "fr",
        "Valid",
        "Lang",
        "Score",
        "Gate",
    ]
    assert separator.count("---") == len(header.split("|")) - 2
    assert "5/5" in row and "FAIL" in row
    assert "| - |" in row  # summaries without the language dimension


def test_is_supported_echo_detection():
    """Capability scoring: echoes are valid JSON but unsupported targets."""
    from text_c3po.services.eval_harness import is_supported

    assert is_supported({"formal": "Guten Tag"}, "Good morning") is True
    assert is_supported({"formal": "Good morning"}, "Good morning") is False
    assert is_supported({"formal": "  good MORNING "}, "Good morning") is False
    assert is_supported({"error": "x"}, "Good morning") is False
    assert is_supported({"formal": ""}, "Good morning") is False
    assert is_supported("nope", "Good morning") is False


def test_classify_language_latin_and_scripts():
    """Function-word/script heuristic: confident languages, None when not."""
    from text_c3po.services.eval_harness import classify_language

    assert classify_language("Where is the train station?") == "English"
    assert classify_language("Wo ist der Bahnhof?") == "German"
    assert classify_language("Il est dans la maison avec ses amis.") == "French"
    assert classify_language("El tren está en la estación por la mañana.") == (
        "Spanish"
    )
    assert classify_language("नमस्ते दोस्तों, कैसे हो आप") == "Devanagari"
    assert classify_language("你好，世界") == "Han"
    # Undetermined: blank, letterless, or below the confidence threshold.
    assert classify_language("") is None
    assert classify_language(None) is None
    assert classify_language("12345 !!!") is None
    assert classify_language("OK") is None


def test_is_target_language_is_target_relative():
    """The gate's language check: mismatch only when confidently wrong."""
    from text_c3po.services.eval_harness import is_target_language

    # English render for a German target = the 2026-11-24 bug cell.
    assert is_target_language("Thank you very much for your help.", "German") is False
    assert is_target_language("Danke sehr für deine Hilfe.", "German") is True
    # Same text flips verdict with the target (relative, not hardcoded).
    assert is_target_language("Where is the train station?", "English") is True
    assert is_target_language("Wo ist der Bahnhof?", "English") is False
    # Script mismatch: Latin vs Devanagari/Han either way round.
    assert is_target_language("Hello my friend", "Hindi") is False
    assert is_target_language("नमस्ते दोस्तों", "Hindi") is True
    assert is_target_language("Hello world", "Chinese") is False
    assert is_target_language("你好，世界", "Chinese") is True
    assert is_target_language("नमस्ते दोस्तों", "German") is False
    # Cross-Latin confident mismatch (French render, German target).
    assert is_target_language("Il est dans la maison.", "German") is False
    # Conservative passes: blank, letterless, undetermined, unknown target.
    assert is_target_language("", "German") is True
    assert is_target_language("   ", "German") is True
    assert is_target_language("OK", "German") is True
    assert is_target_language("Where is it?", "Klingon") is True


def test_run_matrix_flags_wrong_language_informal():
    """Red-state cell: English informal under a German target is flagged.

    The informal field previously had zero coverage — this is the
    structural replacement for that blind spot (gate math untouched).
    """
    from text_c3po.services.eval_harness import run_matrix

    def stub(text, target, model):
        return {
            "formal": "Wo ist der Bahnhof?",
            "informal": "Where is the train station?",
            "origin_language": "English",
        }

    results = run_matrix(models=["m"], translate_fn=stub, languages=["German"])
    summary = results["m"]
    assert summary["valid"] == 5  # JSON-validity gate untouched
    assert summary["lang_total"] == 5
    assert summary["lang_ok"] == 0
    assert len(summary["lang_failures"]) == 5
    assert {lf["field"] for lf in summary["lang_failures"]} == {"informal"}
    assert {lf["language"] for lf in summary["lang_failures"]} == {"German"}
    assert passes_gate(summary["valid"], summary["total"]) is True


def test_run_matrix_language_ok_when_target_consistent():
    """Green-state: both fields in the target language pass the dimension."""
    from text_c3po.services.eval_harness import run_matrix

    def stub(text, target, model):
        return {
            "formal": "Wo ist der Bahnhof?",
            "informal": "Wo ist der Bahnhof?",
            "origin_language": "English",
        }

    results = run_matrix(models=["m"], translate_fn=stub, languages=["German"])
    summary = results["m"]
    assert summary["lang_total"] == 5
    assert summary["lang_ok"] == 5
    assert summary["lang_failures"] == []


def test_identity_english_target_language_ok():
    """English target + English output (identity) matches by the same rule."""
    from text_c3po.services.eval_harness import run_matrix

    def stub(text, target, model):
        return {"formal": text, "informal": text, "origin_language": "English"}

    results = run_matrix(
        models=["m"],
        translate_fn=stub,
        languages=["English", "Kannada"],
    )
    summary = results["m"]
    assert summary["lang_total"] == 5  # English cells only; Kannada echoes skip
    assert summary["lang_ok"] == 5
    assert summary["lang_failures"] == []
    assert {e["language"] for e in summary["echoes"]} == {"Kannada"}


def test_main_gate_fails_on_language_mismatch(monkeypatch, tmp_path):
    """Exit code flips red->green on the language dimension alone."""
    import text_c3po.services.eval_harness as harness

    monkeypatch.setattr(harness, "check_ollama", lambda: (True, ["m"]))
    monkeypatch.setattr(harness, "list_models", lambda: ["m"])

    def drift_stub(text, target, model):
        return {
            "formal": "Wo ist der Bahnhof?",
            "informal": "Where is the train station?",
            "origin_language": "English",
        }

    research = tmp_path / "red.md"
    code = harness.main(
        ["--models", "m", "--languages", "German", "--research-path", str(research)],
        translate_fn=drift_stub,
    )
    assert code == harness.EXIT_GATE_FAIL
    body = research.read_text()
    assert "LANG-FAIL" in body
    assert "| 0/5 |" in body  # Lang column shows the mismatch

    def good_stub(text, target, model):
        return {
            "formal": "Wo ist der Bahnhof?",
            "informal": "Wo ist der Bahnhof?",
            "origin_language": "English",
        }

    research2 = tmp_path / "green.md"
    code = harness.main(
        ["--models", "m", "--languages", "German", "--research-path", str(research2)],
        translate_fn=good_stub,
    )
    assert code == harness.EXIT_PASS
    assert "LANG-FAIL" not in research2.read_text()


def test_format_table_gate_fails_on_lang_mismatch():
    """A fully JSON-valid model OVER the Lang threshold renders FAIL.

    The threshold floor is 1 mismatch on a 25-cell run, so the red
    fixture needs 2 mismatches to still fail (2/25 is over
    ``max(1, 25 // 100) == 1``).
    """
    from text_c3po.services.eval_harness import format_table

    def mismatch(index):
        return {
            "model": "m",
            "language": "German",
            "sentence_index": index,
            "field": "informal",
        }

    results = {
        "m": {
            "valid": 25,
            "total": 25,
            "per_language": {lang: 5 for lang in MATRIX_LANGUAGES},
            "failures": [],
            "lang_ok": 23,
            "lang_total": 25,
            "lang_failures": [mismatch(0), mismatch(1)],
        }
    }
    table = format_table(results)
    assert "| 23/25 |" in table
    assert "FAIL" in table
    assert "within threshold" not in table
    assert "100%" in table  # score column unchanged — Lang drives the FAIL


def test_lang_threshold_allowed_formula():
    """allowed = max(1, total // 100): the owner's >=99% one-cell floor."""
    from text_c3po.services.eval_harness import allowed_lang_failures

    assert allowed_lang_failures(25) == 1  # small matrix never starves
    assert allowed_lang_failures(115) == 1  # observed 115-cell batteries
    assert allowed_lang_failures(100) == 1
    assert allowed_lang_failures(199) == 1
    assert allowed_lang_failures(200) == 2  # scales proportionally
    assert allowed_lang_failures(1000) == 10
    assert allowed_lang_failures(0) == 1  # no rendered cells -> nothing to allow


def test_lang_threshold_mismatch_boundaries():
    """Lang passes iff mismatches <= allowed: 1 passes, 2 fails, 0 total passes."""
    from text_c3po.services.eval_harness import lang_gate_ok

    assert lang_gate_ok(25, 0) is True  # green run
    assert lang_gate_ok(25, 1) is True  # 1/25 within threshold (24/25-equiv)
    assert lang_gate_ok(25, 2) is False  # 2/25 over threshold
    assert lang_gate_ok(115, 1) is True  # 114/115 = 99.1% passes
    assert lang_gate_ok(115, 2) is False  # 113/115 = 98.3% fails
    assert lang_gate_ok(0, 0) is True  # total==0 -> pass (no rendered cells)


def _lang_summary(mismatches, lang_total=25, valid=None, total=None):
    """Build a run summary with ``mismatches`` confident lang failures."""
    if valid is None:
        valid = 25 if lang_total == 25 else lang_total
    if total is None:
        total = valid
    return {
        "valid": valid,
        "total": total,
        "per_language": {lang: 5 for lang in MATRIX_LANGUAGES},
        "failures": [],
        "lang_ok": lang_total - mismatches,
        "lang_total": lang_total,
        "lang_failures": [
            {
                "model": "m",
                "language": "German",
                "sentence_index": index,
                "field": "informal",
            }
            for index in range(mismatches)
        ],
    }


def test_format_table_lang_threshold_rows():
    """1/25 and 1/115 render PASS (within threshold); 2 mismatches render FAIL."""
    from text_c3po.services.eval_harness import format_table

    one_of_25 = format_table({"m": _lang_summary(1)})
    assert "| 24/25 |" in one_of_25
    assert "PASS (within threshold)" in one_of_25
    assert "FAIL" not in one_of_25

    two_of_25 = format_table({"m": _lang_summary(2)})
    assert "| 23/25 |" in two_of_25
    assert "FAIL" in two_of_25
    assert "within threshold" not in two_of_25

    one_of_115 = format_table({"m": _lang_summary(1, lang_total=115, valid=115)})
    assert "| 114/115 |" in one_of_115
    assert "PASS (within threshold)" in one_of_115

    two_of_115 = format_table({"m": _lang_summary(2, lang_total=115, valid=115)})
    assert "| 113/115 |" in two_of_115
    assert "FAIL" in two_of_115

    # total==0: no rendered cells -> Lang passes, plain PASS (no label).
    none = format_table({"m": _lang_summary(0, lang_total=0, valid=25)})
    assert "| 0/0 |" in none
    assert "PASS" in none
    assert "within threshold" not in none


def test_main_gate_lang_threshold_exit_codes(monkeypatch, tmp_path, capsys):
    """Forced 1 mismatch on 25 cells exits 0 (printed); forced 2 exits 1."""
    import text_c3po.services.eval_harness as harness

    monkeypatch.setattr(harness, "check_ollama", lambda: (True, ["m"]))
    monkeypatch.setattr(harness, "list_models", lambda: ["m"])

    # Confident target-language renders per matrix language, so only the
    # forced informal drift creates mismatches (nothing else trips the
    # heuristic on this stub).
    good = {
        "German": ("Wo ist der Bahnhof?", "Wo ist der Bahnhof?"),
        "French": ("Où est la gare ?", "Où est la gare ?"),
        "Spanish": ("¿Dónde está la estación?", "¿Dónde está la estación?"),
        "Hindi": ("स्टेशन कहाँ है?", "स्टेशन कहाँ है?"),
        "Chinese": ("火车站在哪里？", "火车站在哪里？"),
    }

    def make_stub(drift_cells):
        state = {"left": drift_cells}

        def stub(text, target, model):
            formal, informal = good[target]
            if state["left"] > 0:
                state["left"] -= 1
                informal = "Where is the train station?"  # confident English
            return {
                "formal": formal,
                "informal": informal,
                "origin_language": "English",
            }

        return stub

    # Exactly 1 mismatch on the 25-cell run: within threshold -> PASS 0.
    research1 = tmp_path / "one.md"
    code = harness.main(
        ["--models", "m", "--research-path", str(research1)],
        translate_fn=make_stub(1),
    )
    assert code == harness.EXIT_PASS
    out1 = capsys.readouterr().out
    assert "LANG-FAIL" in out1  # the mismatch still prints
    assert "Gate PASS" in out1
    body1 = research1.read_text()
    assert "LANG-FAIL" in body1  # ...and still lands in the research block
    assert "PASS (within threshold)" in body1
    assert "| 24/25 |" in body1

    # Exactly 2 mismatches: over threshold -> FAIL, non-zero exit.
    research2 = tmp_path / "two.md"
    code = harness.main(
        ["--models", "m", "--research-path", str(research2)],
        translate_fn=make_stub(2),
    )
    assert code == harness.EXIT_GATE_FAIL
    out2 = capsys.readouterr().out
    assert "LANG-FAIL" in out2
    assert "Gate FAIL" in out2
    body2 = research2.read_text()
    assert "LANG-FAIL" in body2
    assert "| 23/25 |" in body2
    assert "FAIL" in body2


def test_build_request_keeps_system_pole_and_adds_user_language_tail():
    """Informal-language fix (2026-11-25): the versions' language is stated
    in the USER message tail; the system instruction stays byte-identical
    to the proven single-self-contained-instruction framing pole (every
    system-side wording tried failed the raw acceptance matrix)."""
    from text_c3po.services.translation import (
        _build_request,
        _compact_format_instructions,
    )

    messages = _build_request("Hello there", "German", parser=None)
    assert len(messages) == 2
    system, user = messages
    assert system.content == _compact_format_instructions("German")
    assert system.content == (
        "Translate the following English text into German. Give two "
        "versions: a formal one and an informal one. Output ONLY a JSON "
        'object with keys "formal", "informal", "origin_language".'
    )
    assert (
        user.content
        == "Hello there\n\nBoth versions must be written entirely in German."
    )


def test_run_matrix_records_echoes_without_moving_gate():
    """Echo cells stay gate-valid but are flagged for capability."""
    from text_c3po.services.eval_harness import run_matrix

    def stub(text, target, model):
        if target == "German":
            return {"formal": "echt: " + text}
        return {"formal": text}  # Kannada-style echo

    results = run_matrix(
        models=["m"], translate_fn=stub, languages=["German", "Kannada"]
    )
    summary = results["m"]
    assert (summary["valid"], summary["total"]) == (10, 10)  # gate untouched
    assert len(summary["echoes"]) == 5
    assert {e["language"] for e in summary["echoes"]} == {"Kannada"}


def test_identity_target_skips_echo_check():
    """English input into English is identity: echo is correct, not a gap."""
    from text_c3po.services.eval_harness import run_matrix

    results = run_matrix(
        models=["m"],
        translate_fn=lambda text, target, model: {"formal": text},
        languages=["English", "Kannada"],
    )
    summary = results["m"]
    assert summary["valid"] == 10  # gate untouched
    assert len(summary["echoes"]) == 5
    assert {e["language"] for e in summary["echoes"]} == {"Kannada"}
    assert all(e["kind"] == "echo" for e in summary["echoes"])


def test_blank_formal_records_blank_kind_not_echo():
    """A valid-but-blank formal is unsupported, but must not say ECHO."""
    from text_c3po.services.eval_harness import run_matrix

    results = run_matrix(
        models=["m"],
        translate_fn=lambda text, target, model: {"formal": ""},
        languages=["German"],
    )
    summary = results["m"]
    assert summary["valid"] == 5
    assert [e["kind"] for e in summary["echoes"]] == ["blank"] * 5


def test_malformed_formal_records_malformed_kind():
    """Missing/non-string formal is neither echo nor blank."""
    from text_c3po.services.eval_harness import run_matrix

    results = run_matrix(
        models=["m"],
        translate_fn=lambda text, target, model: {"formal": ["a"]},
        languages=["German"],
    )
    assert [e["kind"] for e in results["m"]["echoes"]] == ["malformed"] * 5
    results = run_matrix(
        models=["m"],
        translate_fn=lambda text, target, model: {"other": 1},
        languages=["German"],
    )
    assert [e["kind"] for e in results["m"]["echoes"]] == ["malformed"] * 5


def test_format_support_table_ranks_best_first():
    """Capability table sorts models by supported cells descending."""
    from text_c3po.services.eval_harness import format_support_table

    results = {
        "echo-model": {
            "valid": 10,
            "total": 10,
            "per_language": {"German": 5, "Kannada": 5},
            "echoes": [
                {"model": "echo-model", "language": "Kannada", "sentence_index": i}
                for i in range(5)
            ],
        },
        "full-model": {
            "valid": 10,
            "total": 10,
            "per_language": {"German": 5, "Kannada": 5},
            "echoes": [],
        },
    }
    table = format_support_table(results, ["German", "Kannada"])
    rows = table.splitlines()[2:]
    assert rows[0].startswith("| full-model |") and "| 10 |" in rows[0]
    assert rows[1].startswith("| echo-model |") and "| 5 |" in rows[1]
    assert "0/5" in rows[1]  # Kannada unsupported


def test_record_results_custom_label(tmp_path):
    from text_c3po.services.eval_harness import record_results

    target = tmp_path / "r.md"
    record_results(
        {"m": {"valid": 10, "total": 10, "per_language": {}, "failures": []}},
        str(target),
        date="2026-09-11",
        languages=["German", "French"],
        label="E4 gate — 2x5 full matrix",
    )
    body = target.read_text()
    assert "## E4 gate — 2x5 full matrix (2026-09-11)" in body
    assert "2 sentences x 2 languages" not in body
    assert "5 sentences x 2 languages" in body


def test_main_rejects_unknown_languages(monkeypatch):
    import text_c3po.services.eval_harness as harness

    monkeypatch.setattr(harness, "check_ollama", lambda: (True, ["m"]))
    assert harness.main(["--languages", "Klingon"]) == harness.EXIT_ABORT
    parsed = harness._parse_args(["--languages", "all"])
    assert parsed.languages == "all"
    assert harness._parse_args([]).languages == "matrix"


def test_pick_default_model_prefers_lfm3():
    models = ["mistral:latest", "lfm3:latest", "gemma4:e4b"]
    assert pick_default_model(models) == "lfm3:latest"


def test_pick_default_model_falls_back_to_first():
    assert pick_default_model(["mistral:latest"]) == "mistral:latest"


def test_pick_default_model_empty_or_bad():
    assert pick_default_model([]) is None
    assert pick_default_model(None) is None
    assert pick_default_model("gemma4:e4b") is None


def test_bare_gate_run_defaults_to_default_product_model(monkeypatch, tmp_path):
    """No --models: gate the default product model only, not every installed model.

    The bare default used to run ``list_models()`` wholesale, loading heavy
    models (ornith-1.5:9b, 6.6 GB GPU-resident) and slowing the machine —
    owner decision 2026-12-09: lfm3 is the gate model; further models are
    named explicitly via --models. The default comes from the single
    ``check_ollama()`` probe — no second list_models() round-trip.
    """
    import text_c3po.services.eval_harness as harness

    names = ["mistral:latest", "lfm3:latest", "gemma4:e4b"]
    monkeypatch.setattr(harness, "check_ollama", lambda: (True, names))

    def _boom(*_args, **_kwargs):
        raise AssertionError("bare run must not re-probe via list_models()")

    monkeypatch.setattr(harness, "list_models", _boom)
    called = []

    def spy(text, target, model):
        called.append(model)
        return {"formal": text, "informal": text, "origin_language": "English"}

    code = harness.main(
        ["--research-path", str(tmp_path / "bare.md")], translate_fn=spy
    )
    assert called, "gate must run at least one model"
    assert set(called) == {"lfm3:latest"}
    assert len(called) == 25  # 5 sentences x 5 languages, single model
    assert code == harness.EXIT_PASS  # echo cells: 25/25 valid, Lang 0/0


def test_bare_gate_run_aborts_without_default_model(monkeypatch, tmp_path):
    """Bare run on an lfm3-less machine aborts instead of falling back.

    The product picker's first-installed fallback would gate whatever lists
    first (possibly ornith-1.5:9b) — the gate requires the default prefix
    and names the fix; --models remains the escape hatch.
    """
    import text_c3po.services.eval_harness as harness

    monkeypatch.setattr(
        harness, "check_ollama", lambda: (True, ["mistral:latest", "gemma4:e4b"])
    )
    called = []

    def spy(text, target, model):
        called.append(model)
        return {"formal": text}

    code = harness.main(
        ["--research-path", str(tmp_path / "nofit.md")], translate_fn=spy
    )
    assert code == harness.EXIT_ABORT
    assert called == []


def _load_quality_pairs_probe():
    """Import the probe by path; restore sys.path (the probe inserts its dir)."""
    import importlib.util
    import os
    import sys

    path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "benchmark",
        "probe_quality_pairs.py",
    )
    saved = list(sys.path)
    spec = importlib.util.spec_from_file_location("probe_quality_pairs_ut", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.path[:] = saved
    return module


def test_quality_pairs_probe_requires_explicit_model_pair(capsys):
    """A bare probe run must not load any model: no default pair.

    Quality comparisons are a deliberate act (owner decision 2026-12-09):
    both model names are required, so ornith-1.5:9b — or any heavy model —
    only loads when someone names it. Usage errors exit 2.
    """
    module = _load_quality_pairs_probe()

    def _boom(*_args, **_kwargs):
        raise AssertionError("bare probe run must not call any model")

    module._run = _boom
    assert module.main([]) == 2
    assert module.main(["lfm3"]) == 2  # one model is not a comparison
    out = capsys.readouterr().out
    assert "model" in out.lower()  # usage message names what is missing


def test_quality_pairs_probe_runs_with_explicit_pair(tmp_path):
    """Two named models pass the required-args check and write both files."""
    module = _load_quality_pairs_probe()

    def stub_run(text, language, model):
        return {"formal": text, "informal": text}

    module._run = stub_run
    code = module.main(["lfm3", "gemma4:e4b", "--out-dir", str(tmp_path)])
    assert code == 0
    assert (tmp_path / "sheet.md").exists()
    assert (tmp_path / "judge-key.md").exists()


def test_verbatim_names_happy_path():
    payload = {"models": [{"name": "a"}, {"name": "b"}]}
    assert _verbatim_names(payload) == ["a", "b"]


def test_is_valid_narrow_contract():
    assert is_valid({"formal": "x"}) is True
    assert is_valid({"error": "boom", "retryable": True}) is False
    assert is_valid("nope") is False
    assert is_valid(None) is False


def test_passes_gate_boundary():
    assert passes_gate(25, 25) is True
    assert passes_gate(24, 25) is True
    assert passes_gate(23, 25) is False
    assert passes_gate(0, 0) is False
    assert passes_gate(5, 0) is False


def test_run_matrix_stub_all_valid():
    stub = lambda t, lang, m: {"formal": "f"}  # noqa: E731 - zero LLM calls
    results = run_matrix(models=["m"], translate_fn=stub)
    assert results["m"]["valid"] == 25
    assert results["m"]["total"] == 25
    assert results["m"]["failures"] == []
    assert all(v == 5 for v in results["m"]["per_language"].values())


def test_run_matrix_stub_counts_failures_per_cell():
    def stub(text, lang, model):
        if lang == "Hindi":
            return {"error": "x", "retryable": True}
        return {"formal": "f"}

    results = run_matrix(models=["m"], translate_fn=stub)
    assert results["m"]["valid"] == 20
    assert results["m"]["per_language"]["Hindi"] == 0
    assert len(results["m"]["failures"]) == 5
    assert passes_gate(results["m"]["valid"], results["m"]["total"]) is False


def test_run_matrix_stub_exception_counts_invalid():
    def stub(text, lang, model):
        raise RuntimeError("down")

    results = run_matrix(models=["m"], translate_fn=stub)
    assert results["m"]["valid"] == 0
    assert len(results["m"]["failures"]) == 25


def test_format_table_marks_pass_fail():
    results = {
        "good": {
            "valid": 25,
            "total": 25,
            "per_language": {lang: 5 for lang in MATRIX_LANGUAGES},
            "failures": [],
        },
        "bad": {
            "valid": 20,
            "total": 25,
            "per_language": {
                lang: (0 if lang == "Hindi" else 5) for lang in MATRIX_LANGUAGES
            },
            "failures": [],
        },
    }
    table = format_table(results)
    assert "| good " in table and "25/25" in table and "PASS" in table
    assert "| bad " in table and "20/25" in table and "FAIL" in table


def test_apply_mode_visibility_exactly_one():
    from text_c3po.app import apply_mode_visibility

    class Fake:
        def __init__(self):
            self.visible = False

    views = {"text": Fake(), "live": Fake(), "file": Fake()}
    assert apply_mode_visibility(views, "live") == "live"
    assert views["live"].visible is True
    assert views["text"].visible is False
    assert views["file"].visible is False
    apply_mode_visibility(views, "file")
    assert views["file"].visible is True
    assert views["live"].visible is False


def test_find_project_root_points_at_repo():
    import os

    from text_c3po.paths import ensure_src_on_path, find_project_root

    root = find_project_root()
    assert os.path.isdir(os.path.join(root, "src", "text_c3po"))
    src = ensure_src_on_path()
    assert src.endswith("src")


def test_is_current_request_generation():
    from text_c3po.app import is_current_request

    assert is_current_request(3, 3) is True
    assert is_current_request(2, 3) is False


def test_set_translating_toggles_stop_and_progress():
    from text_c3po.app import _set_translating

    class Fake:
        def __init__(self):
            self.disabled = False
            self.visible = False
            self.value = ""

    class FakePage:
        def __init__(self):
            self.updated = 0

        def update(self):
            self.updated += 1

    refs = {
        "translate_button": Fake(),
        "stop_button": Fake(),
        "progress_ring": Fake(),
        "status_text": Fake(),
    }
    page = FakePage()
    _set_translating(refs, page, True, "Translating…")
    assert refs["translate_button"].disabled is True
    assert refs["stop_button"].visible is True
    assert refs["progress_ring"].visible is True
    assert refs["status_text"].value == "Translating…"
    _set_translating(refs, page, False, "")
    assert refs["translate_button"].disabled is False
    assert refs["stop_button"].visible is False
    assert page.updated >= 2


def test_cancel_inflight_never_raises_and_closes():
    from text_c3po.services.translation import _ACTIVE_LLMS, cancel_inflight

    class FakeClient:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    class FakeLLM:
        def __init__(self):
            self._client = FakeClient()

    fake = FakeLLM()
    try:
        _ACTIVE_LLMS.add(fake)
        assert cancel_inflight() >= 1
        assert fake._client.closed is True
    finally:
        _ACTIVE_LLMS.discard(fake)
    assert cancel_inflight() == 0


def _make_fake_llm(chunks, closed_box):
    class FakeStream:
        def __init__(self):
            self._it = iter(chunks)
            self.closed = False

        def __iter__(self):
            return self

        def __next__(self):
            return next(self._it)

        def close(self):
            self.closed = True
            closed_box["closed"] = True

    class FakeClient:
        def close(self):
            pass

    class FakeLLM:
        def __init__(self, *args, **kwargs):
            self._client = FakeClient()
            closed_box["kwargs"] = kwargs

        def stream(self, messages):
            s = FakeStream()
            closed_box["stream"] = s
            return s

    return FakeLLM


def test_streaming_accumulates_split_json_single_prompt(monkeypatch):
    import threading

    import text_c3po.services.translation as tr

    closed_box = {}
    calls = {"prompts": 0}

    class Chunk:
        def __init__(self, content):
            self.content = content

    parts = [
        '{"formal": "Hal',
        'lo", "informal": "Hi", "origin_language": "English"}',
    ]
    monkeypatch.setattr(
        tr, "ChatOllama", _make_fake_llm([Chunk(p) for p in parts], closed_box)
    )
    orig_build = tr._build_request

    def counting_build(text, lang, parser):
        calls["prompts"] += 1
        return orig_build(text, lang, parser)

    monkeypatch.setattr(tr, "_build_request", counting_build)
    seen = []
    result = tr.translate_text(
        "Hello",
        "German",
        "m",
        on_token=lambda piece, total: seen.append((piece, total)),
        stop_event=threading.Event(),
    )
    assert result.get("formal") == "Hallo"
    assert result.get("origin_language") == "English"
    assert calls["prompts"] == 1  # one prompt, streamed — not multiple calls
    assert "".join(p for p, _ in seen) == "".join(parts)
    assert tr._ACTIVE_LLMS == set()
    assert tr._ACTIVE_STREAMS == set()


def test_streaming_stop_event_returns_cancelled(monkeypatch):
    import threading

    import text_c3po.services.translation as tr

    closed_box = {}

    class Chunk:
        def __init__(self, content):
            self.content = content

    monkeypatch.setattr(
        tr,
        "ChatOllama",
        _make_fake_llm([Chunk('{"formal": "x"}')], closed_box),
    )
    event = threading.Event()
    event.set()  # stopped before first token
    result = tr.translate_text("Hello", "German", "m", stop_event=event)
    assert result.get("cancelled") is True
    assert tr._ACTIVE_LLMS == set()
    assert tr._ACTIVE_STREAMS == set()


# ---------------------------------------------------------------------------
# Hybrid thinking ladder (owner-approved 2026-11-24): pure decision,
# mocked flows, reasoning routing, headless UI surfacing.
# ---------------------------------------------------------------------------

# >300 chars (ladder-eligible) yet loop-check-safe: repeated prose keeps
# _looks_looped's zlib ratio >= 0.2 while staying under the 0.9x full bar
# only for the deliberately short scripted formals below.
_LONG_INPUT = (
    "The old lighthouse stood at the edge of the cliff, its lamp long "
    "extinguished, and the keeper climbed the steps every morning to "
    "polish the great lens. "
) * 3


def _ladder_fake_llm(responses, record):
    """ChatOllama stand-in: one scripted chunk list per constructed call.

    ``record`` accumulates each instance's kwargs so tests can assert
    which rung built which llm (reasoning flag, timeout).
    """

    class FakeStream:
        def __init__(self, chunks):
            self._it = iter(chunks)

        def __iter__(self):
            return self

        def __next__(self):
            return next(self._it)

        def close(self):
            pass

    class FakeLLM:
        def __init__(self, *args, **kwargs):
            record.append(kwargs)
            self._chunks = responses[min(len(record) - 1, len(responses) - 1)]

        def stream(self, messages):
            return FakeStream(self._chunks)

    return FakeLLM


def _json_chunks(formal, reasoning=None):
    """One complete-JSON chunk (optionally carrying reasoning deltas)."""
    import json

    class Chunk:
        def __init__(self, content, extra=None):
            self.content = content
            if extra is not None:
                self.additional_kwargs = extra

    payload = json.dumps(
        {"formal": formal, "informal": "du-variant", "origin_language": "English"}
    )
    if reasoning is None:
        return [Chunk(payload)]
    return [Chunk("", {"reasoning_content": reasoning}), Chunk(payload)]


def test_ladder_next_action_boundaries():
    from text_c3po.services.translation import next_ladder_action

    # Shorts (<= 300 input chars) never ladder, whatever the result.
    assert next_ladder_action(300, 0, 1) == "done"
    assert next_ladder_action(200, 5, 1) == "done"
    assert next_ladder_action(1, 0, 1) == "done"
    # One char over the gate: an empty formal is partial.
    assert next_ladder_action(301, 0, 1) == "retry"
    # 0.9 ratio edge on the 776-char reference: partial iff < 698.4.
    assert next_ladder_action(776, 698, 1) == "retry"
    assert next_ladder_action(776, 699, 1) == "done"
    assert next_ladder_action(776, 0, 1) == "retry"
    # Rung progression 1 -> 2 -> 3; rung 3 is terminal even when partial.
    assert next_ladder_action(776, 100, 2) == "think"
    assert next_ladder_action(776, 100, 3) == "done"
    assert next_ladder_action(776, 5000, 3) == "done"
    # Junk arguments never raise.
    assert next_ladder_action(None, "x", "y") == "done"


def test_ladder_full_on_rung_one_single_call(monkeypatch):
    import text_c3po.services.translation as tr

    assert len(_LONG_INPUT) > 300
    assert len(_LONG_INPUT) * tr.LADDER_PARTIAL_RATIO < len(_LONG_INPUT)
    record = []
    statuses = []
    monkeypatch.setattr(
        tr, "ChatOllama", _ladder_fake_llm([_json_chunks(_LONG_INPUT)], record)
    )
    result = tr.translate_text(_LONG_INPUT, "German", "m", on_status=statuses.append)
    assert result.get("formal") == _LONG_INPUT
    assert len(record) == 1  # full on rung 1: no retry, no thinking build
    assert statuses == []
    assert record[0]["reasoning"] is False
    assert record[0]["sync_client_kwargs"]["timeout"] == tr.TRANSLATION_TIMEOUT_S


def test_ladder_partial_retries_identically_then_succeeds(monkeypatch):
    import text_c3po.services.translation as tr

    full = _LONG_INPUT
    record = []
    statuses = []
    monkeypatch.setattr(
        tr,
        "ChatOllama",
        _ladder_fake_llm([_json_chunks("Zu kurz."), _json_chunks(full)], record),
    )
    result = tr.translate_text(_LONG_INPUT, "German", "m", on_status=statuses.append)
    assert result.get("formal") == full
    assert len(record) == 2  # rung 1 partial -> exactly one identical retry
    assert statuses == ["Partial result — retrying (2/3)…"]
    # Rung 2 is IDENTICAL: think-off, same 60s timeout.
    assert record[0]["reasoning"] is False
    assert record[1]["reasoning"] is False
    assert record[1]["sync_client_kwargs"]["timeout"] == tr.TRANSLATION_TIMEOUT_S
    assert record[0]["model"] == record[1]["model"]


def test_ladder_still_partial_uses_thinking_rung_360s(monkeypatch):
    import text_c3po.services.translation as tr

    full = _LONG_INPUT
    record = []
    statuses = []
    monkeypatch.setattr(
        tr,
        "ChatOllama",
        _ladder_fake_llm(
            [
                _json_chunks("Zu kurz."),
                _json_chunks("Immer noch kurz."),
                _json_chunks(full),
            ],
            record,
        ),
    )
    result = tr.translate_text(_LONG_INPUT, "German", "m", on_status=statuses.append)
    assert result.get("formal") == full
    assert len(record) == 3
    assert record[0]["reasoning"] is False
    assert record[1]["reasoning"] is False
    assert record[0]["sync_client_kwargs"]["timeout"] == tr.TRANSLATION_TIMEOUT_S
    assert record[1]["sync_client_kwargs"]["timeout"] == tr.TRANSLATION_TIMEOUT_S
    # Rung 3: thinking ON and the 360s per-call timeout, separate instance.
    assert record[2]["reasoning"] is True
    assert record[2]["sync_client_kwargs"]["timeout"] == tr.THINKING_TIMEOUT_S
    assert tr.THINKING_TIMEOUT_S == 360.0
    assert statuses == ["Partial result — retrying (2/3)…", "Thinking…"]


def test_ladder_rung_three_terminal_returns_longest(monkeypatch):
    import text_c3po.services.translation as tr

    record = []
    statuses = []
    monkeypatch.setattr(
        tr,
        "ChatOllama",
        _ladder_fake_llm(
            [
                _json_chunks("A" * 10),
                _json_chunks("B" * 40),
                _json_chunks("C" * 30),
            ],
            record,
        ),
    )
    result = tr.translate_text(_LONG_INPUT, "German", "m", on_status=statuses.append)
    # Rung 3 is terminal even though 30 chars is still partial: the
    # LONGEST result obtained wins — deliberately the MIDDLE attempt
    # (40), so returning the last attempt unconditionally would fail.
    assert len(record) == 3
    assert result.get("formal") == "B" * 40
    assert statuses == ["Partial result — retrying (2/3)…", "Thinking…"]


def test_ladder_short_input_never_ladders(monkeypatch):
    import text_c3po.services.translation as tr

    record = []
    statuses = []
    monkeypatch.setattr(
        tr, "ChatOllama", _ladder_fake_llm([_json_chunks("Zu")], record)
    )
    result = tr.translate_text("Hello", "German", "m", on_status=statuses.append)
    assert result.get("formal") == "Zu"
    assert len(record) == 1  # short inputs stay on the single fast call
    assert statuses == []


def test_reasoning_chunk_routes_to_on_thinking_never_pieces(monkeypatch):
    import json

    import text_c3po.services.translation as tr

    class Chunk:
        def __init__(self, content, extra=None):
            self.content = content
            if extra is not None:
                self.additional_kwargs = extra

    parts = [
        Chunk("", {"reasoning_content": "Ich überlege die Übersetzung."}),
        Chunk('{"formal": "Hal'),
        Chunk(
            'lo", "informal": "Hi", "origin_language": "English"}',
            {"reasoning_content": " weiter denken"},
        ),
    ]
    record = []
    monkeypatch.setattr(tr, "ChatOllama", _ladder_fake_llm([parts], record))
    tokens = []
    thinking = []
    result = tr.translate_text(
        "Hello",
        "German",
        "m",
        on_token=lambda piece, total: tokens.append(piece),
        on_thinking=thinking.append,
    )
    # Reasoning reached on_thinking only…
    assert thinking == ["Ich überlege die Übersetzung.", " weiter denken"]
    # …and never the JSON pieces: the token stream is pure payload.
    joined = "".join(tokens)
    assert joined == json.dumps(
        {"formal": "Hallo", "informal": "Hi", "origin_language": "English"}
    )
    assert "Übersetzung" not in joined
    assert result.get("formal") == "Hallo"
    assert len(record) == 1  # short input: no ladder


def test_ladder_status_and_thinking_states_headless():
    from text_c3po.app import _set_translating, _ui_update
    from text_c3po.ui.text_view import build_text_view

    class FakePage:
        def __init__(self):
            self.updated = 0

        def update(self):
            self.updated += 1

    view = build_text_view()
    refs = view.data
    page = FakePage()
    # Rung 1 state.
    _set_translating(refs, page, True, "Translating…")
    assert refs["status_text"].value == "Translating…"
    # Rung 2 state: worker writes the value, update marshaled (AD-4).
    refs["status_text"].value = "Partial result — retrying (2/3)…"
    _ui_update(page)
    # Rung 3 state: thinking line built from the REAL tail helper (the
    # 500-char cap itself is pinned by test_thinking_tail_caps_real_helper;
    # the throttle + generation-guard closures inside main() remain
    # inspection-audited only — noted as a coverage limitation in review).
    from text_c3po.app import _thinking_tail

    refs["status_text"].value = "Thinking… " + _thinking_tail(
        "", "Ich denke nach. " * 100
    )
    _ui_update(page)
    assert refs["status_text"].value.startswith("Thinking… ")
    assert len(refs["status_text"].value) <= len("Thinking… ") + 500
    # Terminal state overwrites the ladder status.
    _set_translating(refs, page, False, "done")
    assert refs["status_text"].value == "done"
    assert page.updated >= 4


def test_thinking_tail_caps_real_helper():
    from text_c3po.app import THINKING_TAIL_CAP, _thinking_tail

    assert THINKING_TAIL_CAP == 500
    # Empty start grows with the stream.
    assert _thinking_tail("", "abc") == "abc"
    # Hard cap: exactly the last 500 chars of one huge delta survive.
    assert len(_thinking_tail("", "x" * 2000)) == THINKING_TAIL_CAP
    # Rolling window across successive deltas stays bounded.
    buf = ""
    for i in range(120):
        buf = _thinking_tail(buf, "%04d" % i)
    assert len(buf) <= THINKING_TAIL_CAP
    assert buf.endswith("0119")
    # Never raises on junk; always returns str.
    assert isinstance(_thinking_tail(None, 5), str)
    assert isinstance(_thinking_tail("ok", object()), str)


def test_ladder_transport_error_does_not_ladder(monkeypatch):
    import text_c3po.services.translation as tr

    record = []
    statuses = []

    class BoomLLM:
        def __init__(self, *args, **kwargs):
            record.append(kwargs)

        def stream(self, messages):
            raise ConnectionError("simulated transport failure")

    monkeypatch.setattr(tr, "ChatOllama", BoomLLM)
    result = tr.translate_text(_LONG_INPUT, "German", "m", on_status=statuses.append)
    # Existing error contract stands (retryable card is the affordance)…
    assert result.get("error")
    assert result.get("retryable") is True
    # …and the ladder never opens a second call or fires a status.
    assert len(record) == 1
    assert statuses == []


def test_ladder_stop_between_rungs_opens_no_second_call(monkeypatch):
    import threading

    import text_c3po.services.translation as tr

    stop = threading.Event()
    record = []
    statuses = []

    class ExhaustStream:
        def __init__(self, chunks):
            self._it = iter(chunks)

        def __iter__(self):
            return self

        def __next__(self):
            try:
                return next(self._it)
            except StopIteration:
                # Stop pressed the instant rung 1's stream ends: the
                # ladder must return cancelled WITHOUT opening rung 2.
                stop.set()
                raise

        def close(self):
            pass

    class FakeLLM:
        def __init__(self, *args, **kwargs):
            record.append(kwargs)

        def stream(self, messages):
            return ExhaustStream(_json_chunks("Zu kurz."))

    monkeypatch.setattr(tr, "ChatOllama", FakeLLM)
    result = tr.translate_text(
        _LONG_INPUT, "German", "m", on_status=statuses.append, stop_event=stop
    )
    assert result == {"cancelled": True}
    assert len(record) == 1  # no rung-2 call was ever opened
    assert statuses == []


def test_text_view_refs_and_char_count():
    from text_c3po.ui.text_view import build_text_view

    view = build_text_view()
    refs = view.data
    for key in (
        "input_field",
        "target_dropdown",
        "translate_button",
        "stop_button",
        "progress_ring",
        "status_text",
        "hint",
        "char_count",
        "copy_button",
        "style_toggle",
        "formal_text",
        "informal_text",
        "origin_caption",
    ):
        assert key in refs
    assert "swap_button" not in refs  # no source selection: target-only UI
    refs["input_field"].value = "hello world, this is a test"
    refs["input_field"].on_change(None)
    assert refs["char_count"].value.startswith("27 / ")


def test_render_result_detected_language_wording():
    from text_c3po.app import _render_translation_result

    class Fake:
        def __init__(self):
            self.value = ""

    class FakePage:
        def update(self):
            pass

    refs = {
        "formal_text": Fake(),
        "informal_text": Fake(),
        "origin_caption": Fake(),
    }
    _render_translation_result(
        refs,
        FakePage(),
        {"formal": "Hallo", "informal": "Hi", "origin_language": "English"},
        lambda: None,
    )
    assert refs["formal_text"].value == "Hallo"
    assert refs["informal_text"].value == "Hi"
    assert refs["origin_caption"].value == "Detected: English"


def test_style_toggle_flips_pages_without_tabs():
    from text_c3po.ui.text_view import build_text_view

    view = build_text_view()
    refs = view.data
    assert "tabs" not in refs
    toggle = refs["style_toggle"]
    assert list(toggle.selected) == ["formal"]
    assert refs["formal_text"].visible is True
    assert refs["informal_text"].visible is False
    assert refs["copy_button"].tooltip == "Copy shown translation"

    class FakeControl:
        def __init__(self, selected):
            self.selected = selected

    class FakeEvent:
        def __init__(self, selected):
            self.control = FakeControl(selected)

    toggle.on_change(FakeEvent(["informal"]))
    assert refs["formal_text"].visible is False
    assert refs["informal_text"].visible is True
    toggle.on_change(FakeEvent(["formal"]))
    assert refs["formal_text"].visible is True
    assert refs["informal_text"].visible is False


def test_appbar_hosts_model_and_status_top_right():
    # Model picker plus status dot live top-right; dot click re-probes,
    # hover carries detail plus the fix. Constructs on flet 0.86.5.
    from text_c3po.ui.top_strip import build_appbar

    tapped = []
    bar = build_appbar(
        ollama_connected=True,
        models=["m"],
        selected_model="m",
        on_model_change=lambda e: None,
        on_status_click=lambda e: tapped.append(True),
        ollama_url="http://127.0.0.1:11434",
    )
    assert set(bar.data.keys()) == {"model_dropdown", "dot", "label", "status"}
    dropdown, status = bar.data["model_dropdown"], bar.data["status"]
    assert dropdown.value == "m" and dropdown.dense is True
    assert "model" in (dropdown.tooltip or "").lower()
    assert "127.0.0.1:11434" in (status.tooltip or "")
    assert bar.data["label"].value == "Connected"
    status.on_tap(None)
    assert tapped == [True]


def test_status_dot_down_is_error_red_with_fix_in_hover():
    from text_c3po.ui.top_strip import (
        DOWN_LABEL,
        ERROR_DOT,
        SUCCESS_DOT,
        refresh_ollama_status,
        status_detail,
    )

    assert "connected" in status_detail(True, "http://x").lower()
    down = status_detail(False)
    assert "ollama serve" in down and "click" in down.lower()

    class FakeDot:
        def __init__(self):
            self.bgcolor = None

    class FakeLabel:
        def __init__(self):
            self.value = None
            self.color = "sentinel"

    class FakeStatus:
        def __init__(self):
            self.tooltip = None

    class FakeStrip:
        def __init__(self, dot, label, status):
            self.data = {"dot": dot, "label": label, "status": status}

    dot, label, status = FakeDot(), FakeLabel(), FakeStatus()
    refresh_ollama_status(FakeStrip(dot, label, status), True, None, "http://x")
    assert dot.bgcolor == SUCCESS_DOT and "connected" in status.tooltip.lower()
    assert label.value == "Connected" and label.color is None
    refresh_ollama_status(FakeStrip(dot, label, status), False)
    assert dot.bgcolor == ERROR_DOT and "ollama serve" in status.tooltip
    assert label.value == DOWN_LABEL and label.color == ERROR_DOT


def test_disconnect_snackbar_carries_fix_and_retry():
    from text_c3po.app import _show_snackbar

    seen = []

    class FakeOverlay(list):
        pass

    class FakePage:
        def __init__(self):
            self.overlay = FakeOverlay()
            self.updated = 0

        def update(self):
            self.updated += 1

    page = FakePage()
    _show_snackbar(page, "Ollama disconnected — start it.", lambda: seen.append(True))
    assert len(page.overlay) == 1
    snack = page.overlay[0]
    assert "disconnected" in snack.content.value.lower()
    assert snack.action == "Retry"
    snack.on_action(None)
    assert seen == [True]
    assert page.updated >= 1


def test_ollama_state_changed_only_on_flip():
    from text_c3po.app import ollama_state_changed

    assert ollama_state_changed((True, ["m"]), True, ["m"]) is False
    assert ollama_state_changed((True, ["m"]), False, []) is True
    assert ollama_state_changed((True, ["m"]), True, ["m", "n"]) is True


def test_toolbar_and_text_view_construct():
    # Smoke: every surface the app mounts must build headless. Catches
    # constructor API drift (e.g. padding helper renames) before launch.
    from text_c3po.ui.text_view import build_text_view
    from text_c3po.ui.top_strip import build_toolbar

    strip = build_toolbar(lambda e: None)
    assert set(strip.data.keys()) == {"toggle"}
    view = build_text_view()
    assert view.data["stop_button"].visible is False
    assert view.data["progress_ring"].visible is False
    assert "copy_float" not in view.data and "style_float" not in view.data


def test_file_view_builds_picker_refs_headless():
    from text_c3po.ui.file_view import build_file_view

    view = build_file_view()
    assert set(view.data.keys()) == {
        "source_dropdown",
        "target_dropdown",
        "pick_button",
        "status_text",
        "result_text",
    }
    assert view.data["pick_button"].content == "Pick audio file"
    assert view.data["status_text"].value == ""
    seen = []
    wired = build_file_view(lambda e: seen.append(True))
    assert wired.data["pick_button"].on_click is not None
    wired.data["pick_button"].on_click(None)
    assert seen == [True]


def test_normalize_and_as_text():
    from text_c3po.services.translation import _as_text, _normalize

    assert _as_text("x") == "x"
    assert _as_text(None) == ""
    assert _as_text(["a", "b"]) == "a, b"
    assert _as_text(3) == "3"
    out = _normalize(
        {"Formal": "Guten Tag", "INFORMAL": ["Hi"], "origin_language": "en"}
    )
    assert out == {"formal": "Guten Tag", "informal": "Hi", "origin_language": "en"}
    assert _normalize("shapeless") is None
    assert _normalize(None) is None


def test_extract_partial_formal_prefixes():
    from text_c3po.services.translation import extract_partial_formal

    assert extract_partial_formal("") == ""
    assert extract_partial_formal(None) == ""
    assert extract_partial_formal('{"other": 1}') == ""
    assert extract_partial_formal('{"formal"') == ""
    assert extract_partial_formal('{"formal": "Guten') == "Guten"
    assert extract_partial_formal('{"formal": "Hi\\nthere') == "Hi there"
    assert extract_partial_formal('{"formal": 42}') == ""


def test_chunk_text_shapes():
    from text_c3po.services.translation import _chunk_text

    class StrChunk:
        content = "hello"

    class BlockChunk:
        content = ["a", {"text": "b"}, None]

    assert _chunk_text(StrChunk()) == "hello"
    assert _chunk_text(BlockChunk()) == "ab"
    assert _chunk_text("raw") == ""
    assert _chunk_text(None) == ""


def test_close_stream_and_cancel_inflight_empty():
    from text_c3po.services.translation import _close_stream, cancel_inflight

    assert cancel_inflight() == 0
    seen = []

    class Closer:
        def close(self):
            seen.append(True)

    class Raiser:
        def close(self):
            raise OSError("stuck")

    _close_stream(Closer())
    _close_stream(Raiser())
    _close_stream(None)
    assert seen == [True]


def test_cancel_inflight_hits_registered_stream():
    from text_c3po.services import translation as tmod

    closed = []

    class Stream:
        def close(self):
            closed.append(True)

    stream = Stream()
    tmod._ACTIVE_STREAMS.add(stream)
    try:
        assert tmod.cancel_inflight() >= 1
    finally:
        # Discard only ours: clear() would mask other tests' leaks and
        # make later empty-set asserts order-dependent.
        tmod._ACTIVE_STREAMS.discard(stream)
    assert closed
    assert stream not in tmod._ACTIVE_STREAMS


def test_parse_args_defaults_and_overrides():
    from text_c3po.services.eval_harness import _parse_args

    assert _parse_args([]).models is None
    parsed = _parse_args(["--models", "a", "b", "--research-path", "/tmp/r.md"])
    assert parsed.models == ["a", "b"]
    assert parsed.research_path == "/tmp/r.md"


def test_record_results_appends_dated_section(tmp_path):
    from text_c3po.services.eval_harness import record_results

    target = tmp_path / "research.md"
    target.write_text("# prior\n")
    results = {
        "m:latest": {
            "valid": 25,
            "total": 25,
            "per_language": {},
            "failures": [],
        }
    }
    assert record_results(results, str(target), date="2026-09-11") == str(target)
    body = target.read_text()
    assert body.startswith("# prior\n")
    assert "## E1 gate" in body and "2026-09-11" in body
    assert "m:latest" in body


def test_name_for_code_never_raises():
    from text_c3po.languages import name_for_code

    assert name_for_code(123) == ""
    assert name_for_code(object()) == ""


def test_services_lazy_loader_errors():
    import text_c3po.services as services

    try:
        services.__getattr__("no_such_entry")
        raised = False
    except AttributeError:
        raised = True
    assert raised is True
    assert callable(services.translate_text)
    assert callable(services.run_matrix)
    assert callable(services.transcribe_file)
    assert callable(services.VadChunker)
    assert callable(services.SessionController)
    assert callable(services.LiveRunner)


def _session_controller():
    import datetime

    from text_c3po.services.session import SessionController

    ticks = {"n": 0}

    def clock():
        ticks["n"] += 1
        return datetime.datetime(
            2026, 9, 11, 12, 0, ticks["n"], tzinfo=datetime.timezone.utc
        )

    def translate(text, target, model):
        if text == "boom":
            raise RuntimeError("llm down")
        if text == "badshape":
            return {"error": "Couldn't parse that one. Retry.", "retryable": True}
        return {"formal": "[{}] {}".format(target, text)}

    return SessionController(
        target_language="English", model="m", translate_fn=translate, clock=clock
    )


def test_session_ordering_and_timestamps():
    ctl = _session_controller()
    assert ctl.start_session() == 1
    assert ctl.is_active() is True
    assert ctl.post_utterance("Hallo", "de") is True
    assert ctl.post_utterance("Welt", "de") is True
    assert ctl.pending() == 2
    added = ctl.drain()
    assert [c["seq"] for c in added] == [1, 2]
    assert [c["translation"] for c in added] == ["[English] Hallo", "[English] Welt"]
    assert added[0]["at"] < added[1]["at"]
    assert added[0]["source_lang"] == "de"
    assert ctl.pending() == 0


def test_session_drops_blanks_and_closed_posts():
    ctl = _session_controller()
    assert ctl.post_utterance("early") is False
    ctl.start_session()
    assert ctl.post_utterance("") is False
    assert ctl.post_utterance("   ") is False
    assert ctl.post_utterance(None) is False
    ctl.end_session()
    assert ctl.is_active() is False
    assert ctl.post_utterance("late") is False
    assert ctl.mark_gap("x") is None
    assert ctl.drain() == []
    assert ctl.captions() == []


def test_drain_after_close_drops_queued_utterances():
    # A drain that loses the race with end_session (stop-handler join
    # timeout) must drop already-queued utterances rather than translate
    # and append captions after the user stopped.
    ctl = _session_controller()
    ctl.start_session()
    assert ctl.post_utterance("Hallo") is True
    assert ctl.pending() == 1
    ctl.end_session()
    assert ctl.drain() == []
    assert ctl.captions() == []
    assert ctl.pending() == 1  # queued item untouched, simply not drained


def test_session_translate_failures_become_error_captions():
    ctl = _session_controller()
    ctl.start_session()
    ctl.post_utterance("boom")
    ctl.post_utterance("badshape")
    ctl.post_utterance("ok")
    added = ctl.drain()
    assert [c["kind"] for c in added] == ["error", "error", "caption"]
    assert [c["seq"] for c in added] == [1, 2, 3]
    assert "Retry" in added[0]["text"]


def test_session_gaps_labeled_and_sequenced():
    ctl = _session_controller()
    ctl.start_session()
    ctl.post_utterance("a")
    ctl.drain()
    gap = ctl.mark_gap("restart")
    assert gap["kind"] == "gap" and gap["seq"] == 2
    assert "restart" in gap["text"]
    assert [c["seq"] for c in ctl.captions()] == [1, 2]


def test_session_restart_clears_and_bumps_id():
    ctl = _session_controller()
    ctl.start_session()
    ctl.post_utterance("a")
    ctl.drain()
    assert ctl.start_session() == 2
    assert ctl.captions() == []
    ctl.post_utterance("b")
    assert [c["seq"] for c in ctl.drain()] == [1]


def test_session_truncated_result_marks_caption_partial():
    """Ceiling-cut live utterances carry the flag; plain rows do not."""
    import datetime

    from text_c3po.services.session import SessionController

    def translate(text, target, model):
        if text == "long":
            return {"formal": "prefix…", "truncated": True}
        return {"formal": "[{}] {}".format(target, text)}

    ctl = SessionController(
        target_language="English",
        model="m",
        translate_fn=translate,
        clock=lambda: datetime.datetime(2026, 9, 14, tzinfo=datetime.timezone.utc),
    )
    ctl.start_session()
    ctl.post_utterance("long")
    ctl.post_utterance("short")
    added = ctl.drain()
    assert added[0]["kind"] == "caption"
    assert added[0]["truncated"] is True
    assert added[1].get("truncated") is False


def test_caption_row_and_announce_mark_partial():
    """Partial rows and their VoiceOver text say so; normal rows don't."""
    from text_c3po.ui.captions import _announce, _row_for

    row = _row_for(
        {
            "kind": "caption",
            "text": "s",
            "translation": "p",
            "at": "t",
            "truncated": True,
        }
    )
    bodies = []

    def walk(control):
        try:
            if control.value is not None:
                bodies.append(control.value)
        except Exception:
            pass
        try:
            for child in control.content.controls:
                walk(child)
        except Exception:
            pass

    walk(row)
    assert any("(partial)" in body for body in bodies)
    assert "partial translation" in _announce(
        {"kind": "caption", "translation": "p", "at": "t", "truncated": True}
    )
    plain = _row_for({"kind": "caption", "text": "s", "translation": "p", "at": "t"})
    plain_bodies = []

    def walk2(control):
        try:
            if control.value is not None:
                plain_bodies.append(control.value)
        except Exception:
            pass
        try:
            for child in control.content.controls:
                walk2(child)
        except Exception:
            pass

    walk2(plain)
    assert not any("(partial)" in body for body in plain_bodies)
    assert "partial" not in _announce({"kind": "caption", "translation": "p"})


def test_session_captions_are_copies():
    ctl = _session_controller()
    ctl.start_session()
    ctl.post_utterance("a")
    ctl.drain()
    snapshot = ctl.captions()
    snapshot[0]["text"] = "MUTATED"
    snapshot.clear()
    assert ctl.captions()[0]["text"] == "a"


def test_retry_caption_flips_and_fails():
    import datetime

    from text_c3po.services.session import SessionController

    states = {"fail": True}

    def flip(text, target, model):
        if states["fail"]:
            return {"error": "down", "retryable": True}
        return {"formal": "OK:" + text}

    clock = lambda: datetime.datetime(
        2026, 9, 11, 12, 0, 0, tzinfo=datetime.timezone.utc
    )
    ctl = SessionController(
        target_language="English", model="m", translate_fn=flip, clock=clock
    )
    ctl.start_session()
    ctl.post_utterance("Hallo")
    assert ctl.drain()[0]["kind"] == "error"
    assert ctl.retry_caption(999) is None
    still = ctl.retry_caption(1)
    assert still["kind"] == "error" and still["text"] == "down"
    states["fail"] = False
    fixed = ctl.retry_caption(1)
    assert fixed["kind"] == "caption"
    assert fixed["text"] == "Hallo" and fixed["translation"] == "OK:Hallo"
    # The stale error-row flag must not survive a successful retry.
    assert "retryable" not in fixed
    assert "retryable" not in ctl.captions()[0]
    assert ctl.captions()[0]["kind"] == "caption"

    def boom(text, target, model):
        raise RuntimeError("llm exploded")

    ctl2 = SessionController(
        target_language="English", model="m", translate_fn=boom, clock=clock
    )
    ctl2.start_session()
    ctl2.post_utterance("Hallo")
    assert ctl2.drain()[0]["kind"] == "error"
    # translate_fn raising inside retry: error retained, never a crash.
    retried = ctl2.retry_caption(1)
    assert retried["kind"] == "error"
    assert "Retry" in retried["text"]

    states_cut = {"fail": True}

    def cut(text, target, model):
        if states_cut["fail"]:
            return {"error": "down", "retryable": True}
        return {"formal": "prefix…", "truncated": True}

    ctl3b = SessionController(
        target_language="English", model="m", translate_fn=cut, clock=clock
    )
    ctl3b.start_session()
    ctl3b.post_utterance("s")
    assert ctl3b.drain()[0]["kind"] == "error"
    states_cut["fail"] = False
    # A retry landing on the ceiling keeps the partial marker: the row
    # must not pass the cut-off prefix off as a complete caption.
    recut = ctl3b.retry_caption(1)
    assert recut["kind"] == "caption"
    assert recut["truncated"] is True

    def weird(text, target, model):
        return ["not", "a", "dict"]

    ctl3 = SessionController(
        target_language="English", model="m", translate_fn=weird, clock=clock
    )
    ctl3.start_session()
    ctl3.post_utterance("Hallo")
    assert ctl3.drain()[0]["kind"] == "error"

    def numformal(text, target, model):
        return {"formal": 5}

    ctl4 = SessionController(
        target_language="English", model="m", translate_fn=numformal, clock=clock
    )
    ctl4.start_session()
    ctl4.post_utterance("Hallo")
    assert ctl4.drain()[0]["translation"] == ""
    ctl.end_session()
    ctl.post_utterance("after")
    ctl.drain()
    assert ctl.retry_caption(1)["kind"] == "caption"


def test_retry_caption_passthrough_and_sourceless():
    from text_c3po.services.session import SessionController

    ctl = SessionController(
        target_language="English",
        model="m",
        translate_fn=lambda text, target, model: {"formal": text},
    )
    ctl.start_session()
    ctl.post_utterance("ok")
    ctl.drain()
    assert ctl.retry_caption(1)["kind"] == "caption"
    ctl._captions.append({"seq": 99, "kind": "error"})
    assert ctl.retry_caption(99)["kind"] == "error"
    assert ctl.retry_caption("nope") is None


def test_session_concurrent_posts_drain_complete():
    import threading

    ctl = _session_controller()
    ctl.start_session()

    def post_many(prefix):
        for i in range(25):
            assert ctl.post_utterance("{}-{}".format(prefix, i)) is True

    threads = [threading.Thread(target=post_many, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert all(not t.is_alive() for t in threads)
    assert ctl.pending() == 100
    added = ctl.drain()
    assert len(added) == 100
    assert sorted(c["seq"] for c in added) == list(range(1, 101))
    # Completeness independent of interleave order: every posted text
    # rendered exactly once (order itself is completion order by design).
    assert sorted(c["text"] for c in added) == sorted(
        "{}-{}".format(n, i) for n in range(4) for i in range(25)
    )


def test_verbatim_names_malformed():
    from text_c3po.runtimes.ollama_client import _verbatim_names

    assert _verbatim_names(None) is None
    assert _verbatim_names({}) is None
    assert _verbatim_names({"models": "nope"}) is None
    assert _verbatim_names({"models": [42]}) is None
    assert _verbatim_names({"models": [{"name": ""}]}) is None
    assert _verbatim_names({"models": [{"nope": 1}]}) is None
    assert _verbatim_names({"models": [{"name": "a"}, {"name": "b"}]}) == ["a", "b"]


def test_refresh_status_tolerates_missing_refs():
    # Never-raise contract only: state assertions live in the full
    # FakeStrip test above; this covers the partial/absent paths.
    from text_c3po.ui.top_strip import refresh_model_picker, refresh_ollama_status

    class FakeStrip:
        def __init__(self, data):
            self.data = data

    refresh_ollama_status(FakeStrip({}), True)
    refresh_ollama_status(FakeStrip(None), False)
    refresh_ollama_status(object(), True)

    class FakeDropdown:
        pass

    holder = FakeStrip({"model_dropdown": FakeDropdown()})
    refresh_model_picker(holder, [], None)
    assert holder.data["model_dropdown"].value is None
    refresh_model_picker(FakeStrip({}), ["m"], "m")


def test_audio_file_generic_run_failure(tmp_path):
    import json

    from text_c3po.runtimes.audio_file import decode_to_wav

    def boom(argv):
        raise RuntimeError("sandbox denied")

    src = tmp_path / "clip.wav"
    src.write_bytes(b"fake")
    out = decode_to_wav(str(src), run_fn=boom)
    assert out["retryable"] is True
    assert "Could not decode" in out["error"]


def test_dependency_pins_agree():
    # AGENTS.md mandates exact pins in requirements.txt while `uv sync`
    # installs from pyproject.toml — the two must never drift apart.
    import os
    import re
    import tomllib

    from text_c3po.paths import find_project_root

    root = find_project_root()
    with open(os.path.join(root, "requirements.txt"), encoding="utf-8") as handle:
        reqs = {
            line.strip()
            for line in handle
            if line.strip() and not line.strip().startswith("#")
        }
    with open(os.path.join(root, "pyproject.toml"), "rb") as handle:
        project = tomllib.load(handle)["project"]
    assert set(project["dependencies"]) == reqs
    assert all(re.fullmatch(r"[A-Za-z0-9_.-]+==[^,;\s]+", pin) for pin in reqs)


def test_hostile_names_never_raise():
    from text_c3po.runtimes.audio_devices import has_blackhole, pick_default_device

    class EvilStr(str):
        def lower(self):
            raise RuntimeError("hostile")

    assert has_blackhole([EvilStr("mic")]) is False
    assert pick_default_device([EvilStr("mic")]) is None


def test_ollama_client_transport_failure(monkeypatch):
    import urllib.request

    from text_c3po.runtimes.ollama_client import check_ollama, list_models

    def down(*args, **kwargs):
        raise ConnectionRefusedError("down")

    monkeypatch.setattr(urllib.request, "urlopen", down)
    assert check_ollama() == (False, [])
    assert list_models() == []


def test_ollama_client_malformed_body(monkeypatch):
    import io
    import urllib.request

    from text_c3po.runtimes.ollama_client import check_ollama

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"nope"))
    assert check_ollama() == (False, [])


def test_ffmpeg_absent_yields_empty():
    from text_c3po.runtimes.audio_devices import list_devices

    def missing(argv):
        raise FileNotFoundError("no ffmpeg")

    assert list_devices(run_fn=missing) == []


def test_audio_devices_rejects_non_list():
    from text_c3po.runtimes.audio_devices import list_devices

    class BadCompleted:
        stderr = 42

    assert list_devices(run_fn=lambda argv: BadCompleted()) == []


def test_audio_devices_non_utf8_stderr_yields_empty():
    from text_c3po.runtimes.audio_devices import list_devices

    class BinaryCompleted:
        stderr = b"\xff\xfe\x00not-text"
        stdout = b"\xff\xfe"

    assert list_devices(run_fn=lambda argv: BinaryCompleted()) == []


def test_paths_helpers(tmp_path, monkeypatch):
    import os
    import sys

    from text_c3po.paths import ensure_src_on_path, find_project_root

    marker = tmp_path / "src" / "text_c3po" / "services"
    marker.mkdir(parents=True)
    (marker / "eval_harness.py").write_text("# marker\n")
    # The walk starts at the start-path's parent (__file__ semantics).
    assert find_project_root(start=str(tmp_path / "sub" / "x.py")) == str(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert find_project_root(start=str(tmp_path / "nowhere")) == os.path.abspath(
        os.getcwd()
    )
    src = ensure_src_on_path()
    assert src in sys.path


def test_refresh_options_with_fakes():
    from text_c3po.ui.device_picker import refresh_device_options
    from text_c3po.ui.model_picker import refresh_model_options

    class FakeDropdown:
        pass

    for refresh in (refresh_device_options, refresh_model_options):
        fake = FakeDropdown()
        refresh(fake, ["a", "b"], "a")
        assert [o.key for o in fake.options] == ["a", "b"]
        assert fake.value == "a"


def test_top_strip_model_handler_and_detail():
    from text_c3po.ui.top_strip import build_appbar, status_detail

    seen = []
    bar = build_appbar(
        ollama_connected=True, models=["m"], on_model_change=lambda e: seen.append(True)
    )
    dropdown = bar.data["model_dropdown"]
    assert dropdown.on_select is not None
    dropdown.on_select(None)
    assert seen == [True]
    # The format-fallback branch is unreachable with the constant template
    # (extra args never raise str.format) — normal path asserted instead.
    assert status_detail(True, "http://x") == "Ollama connected at http://x."


def test_audio_file_junk_completed_and_isfile_raise(tmp_path, monkeypatch):
    import os

    from text_c3po.runtimes.audio_file import decode_to_wav

    src = tmp_path / "x.wav"
    src.write_bytes(b"fake")
    assert decode_to_wav(str(src), run_fn=lambda a: object())["retryable"] is True

    def boom(path):
        raise PermissionError("denied")

    monkeypatch.setattr(os.path, "isfile", boom)
    out = decode_to_wav("/tmp/x.wav", run_fn=lambda a: None)
    assert out["retryable"] is False


def test_audio_file_stderr_decode_failure(tmp_path):
    from text_c3po.runtimes.audio_file import decode_to_wav

    class BadErr:
        def decode(self, *a, **k):
            raise ValueError("bad")

    class Completed:
        returncode = 1
        stdout = b""
        stderr = BadErr()

    src = tmp_path / "c.mp3"
    src.write_bytes(b"fake")
    out = decode_to_wav(str(src), run_fn=lambda a: Completed())
    assert out["retryable"] is False
    assert "Could not decode" in out["error"]


def test_asr_stage_exceptions():
    from text_c3po.services.asr import _is_blank, transcribe_file

    assert _is_blank(None) is True
    assert _is_blank("   ") is True
    assert _is_blank("[blank_audio] x") is True
    assert _is_blank("Hallo") is False

    def raising_decode(path):
        raise OSError("disk gone")

    out = transcribe_file("/tmp/a.wav", "English", "m", decode_fn=raising_decode)
    assert out["retryable"] is True

    def raising_transcribe(wav):
        raise ConnectionError("gone")

    out = transcribe_file(
        "/tmp/a.wav",
        "English",
        "m",
        decode_fn=lambda p: {"wav": b"W"},
        transcribe_fn=raising_transcribe,
    )
    assert out["retryable"] is True

    def raising_translate(text, target, model):
        raise RuntimeError("llm down")

    out = transcribe_file(
        "/tmp/a.wav",
        "English",
        "m",
        decode_fn=lambda p: {"wav": b"W"},
        transcribe_fn=lambda w: {"text": "Hallo"},
        translate_fn=raising_translate,
    )
    assert out["retryable"] is True

    out = transcribe_file(
        "/tmp/a.wav",
        "English",
        "m",
        decode_fn=lambda p: {"weird": 1},
        translate_fn=lambda *a: (_ for _ in ()).throw(AssertionError("unreached")),
    )
    # Exact message pins the short-circuit branch: a translate-fallback
    # or swallowed AssertionError could never produce this string.
    assert out == {"error": "Could not decode '/tmp/a.wav'.", "retryable": True}


def test_manager_stop_poll_raising_and_enter_raising(monkeypatch):
    from text_c3po.runtimes.process_manager import ProcessManager

    class PollRaiser:
        def poll(self):
            raise OSError("gone")

    mgr = ProcessManager(model_path=__file__)
    mgr._process = PollRaiser()
    mgr.stop()
    assert mgr._process is None

    mgr2 = ProcessManager(model_path=__file__)

    def boom():
        raise RuntimeError("no spawn")

    monkeypatch.setattr(mgr2, "start", boom)
    with mgr2:
        pass
    assert mgr2._process is None


def test_install_exit_cleanup_stops_then_resignals(monkeypatch):
    import os
    import signal as sig

    from text_c3po.runtimes.process_manager import install_exit_cleanup

    stops = []

    class FakeMgr:
        def stop(self):
            stops.append(True)

    handlers = {}

    def record(num, handler):
        handlers[num] = handler

    monkeypatch.setattr(sig, "signal", record)
    killed = []
    monkeypatch.setattr(os, "kill", lambda pid, num: killed.append((pid, num)))
    registered = []
    monkeypatch.setattr("atexit.register", lambda fn: registered.append(fn) or fn)
    assert install_exit_cleanup(FakeMgr()) is True
    assert registered and stops == []
    term = handlers.get(sig.SIGTERM)
    assert callable(term)
    term(sig.SIGTERM, None)
    assert stops
    assert handlers.get(sig.SIGTERM) is sig.SIG_DFL
    assert killed and killed[0][1] == sig.SIGTERM
    intr = handlers.get(sig.SIGINT)
    assert callable(intr)
    intr(sig.SIGINT, None)
    assert len(stops) == 2
    assert killed[-1][1] == sig.SIGINT


def test_manager_build_command_isfile_raise(monkeypatch):
    import os

    from text_c3po.runtimes.process_manager import ProcessManager

    def boom(path):
        raise PermissionError("denied")

    monkeypatch.setattr(os.path, "isfile", boom)
    assert ProcessManager(model_path="/m.bin").build_command() is None


def test_whisper_object_wav():
    from text_c3po.runtimes.whisper_client import transcribe_wav

    calls = []
    out = transcribe_wav(object(), urlopen_fn=lambda req: calls.append(req))
    assert out["retryable"] is True
    # Validation must precede transport: no request may be attempted.
    assert calls == []
    out = transcribe_wav(b"", urlopen_fn=lambda req: calls.append(req))
    assert out["retryable"] is True
    assert calls == []


def test_probe_serving_bad_args():
    from text_c3po.runtimes.process_manager import probe_serving

    assert probe_serving("127.0.0.1", "notaport") is False
    assert probe_serving(None, None) is False


_FFMPEG_LISTING = """\
[AVFoundation indev @ 0x1] AVFoundation video devices:
[AVFoundation indev @ 0x1] [0] FaceTime HD Camera
[AVFoundation indev @ 0x1] AVFoundation audio devices:
[AVFoundation indev @ 0x1] [0] MacBook Air Microphone
[AVFoundation indev @ 0x1] [1] BlackHole 2ch
[AVFoundation indev @ 0x1] [2] MacBook Air Speakers
"""

_PROFILER_DOC = {
    "SPAudioDataType": [
        {
            "_name": "audio-group",
            "_items": [
                {"_name": "MacBook Air Microphone", "coreaudio_device_input": 1},
                {
                    "_name": "BlackHole 2ch",
                    "coreaudio_device_input": 2,
                    "coreaudio_device_output": 2,
                },
                {
                    "_name": "MacBook Air Speakers",
                    "coreaudio_device_output": 2,
                },
            ],
        }
    ]
}


def _stub_avfoundation(argv):
    import json

    class Completed:
        pass

    done = Completed()
    if "-list_devices" in argv:
        done.stderr = _FFMPEG_LISTING
        done.stdout = b""
    else:
        done.stdout = json.dumps(_PROFILER_DOC).encode("utf-8")
        done.stderr = b""
    done.returncode = 0
    return done


def test_list_devices_lists_inputs_verbatim():
    from text_c3po.runtimes.audio_devices import list_devices

    assert list_devices(run_fn=_stub_avfoundation) == [
        "MacBook Air Microphone",
        "BlackHole 2ch",
    ]


def test_device_index_resolves_audio_index():
    from text_c3po.runtimes.audio_devices import device_index

    assert device_index("BlackHole 2ch", run_fn=_stub_avfoundation) == 1
    assert device_index("MacBook Air Microphone", run_fn=_stub_avfoundation) == 0
    # Output-only devices never resolve (excluded from the picker).
    assert device_index("MacBook Air Speakers", run_fn=_stub_avfoundation) is None
    assert device_index("No Such Mic", run_fn=_stub_avfoundation) is None
    assert device_index(None, run_fn=_stub_avfoundation) is None


def test_list_devices_keeps_profiler_unseen_names():
    # Naming skew (ffmpeg and profiler disagree on a name) must never
    # hide a mic: unmatched names are kept, only positively
    # output-only devices drop out.
    import json

    from text_c3po.runtimes.audio_devices import list_devices

    listing = """\
[AVFoundation indev @ 0x1] AVFoundation audio devices:
[AVFoundation indev @ 0x1] [0] Oddly Named Mic
[AVFoundation indev @ 0x1] [1] MacBook Air Speakers
"""
    doc = {
        "SPAudioDataType": [
            {
                "_name": "g",
                "_items": [
                    {"_name": "Something Else Entirely", "coreaudio_device_input": 1},
                    {"_name": "MacBook Air Speakers", "coreaudio_device_output": 2},
                ],
            }
        ]
    }

    class Completed:
        returncode = 0

    def fake(argv):
        done = Completed()
        if "-list_devices" in argv:
            done.stderr = listing
            done.stdout = b""
        else:
            done.stdout = json.dumps(doc).encode("utf-8")
            done.stderr = b""
        return done

    assert list_devices(run_fn=fake) == ["Oddly Named Mic"]


def test_list_devices_never_raises():
    from text_c3po.runtimes.audio_devices import list_devices

    def boom(argv):
        raise OSError("no ffmpeg")

    class NoStderr:
        stderr = None
        stdout = None

    assert list_devices(run_fn=boom) == []
    assert list_devices(run_fn=lambda argv: None) == []
    assert list_devices(run_fn=lambda argv: NoStderr()) == []


def test_has_blackhole_case_insensitive():
    from text_c3po.runtimes.audio_devices import has_blackhole

    assert has_blackhole(["Mic", "BlackHole 2ch"]) is True
    assert has_blackhole(["mic", "blackhole 16ch"]) is True
    assert has_blackhole(["Mic", "Speakers"]) is False
    assert has_blackhole([]) is False
    assert has_blackhole(None) is False


def test_list_devices_skips_bad_entries():
    from text_c3po.runtimes.audio_devices import list_devices

    listing = """\
[AVFoundation indev @ 0x1] AVFoundation audio devices:
[AVFoundation indev @ 0x1] [0] Mic
[AVFoundation indev @ 0x1] not a device line
[AVFoundation indev @ 0x1] [abc] Ghost
"""
    import json

    class Completed:
        returncode = 0

    def fake(argv):
        done = Completed()
        if argv[0] == "ffmpeg":
            done.stderr = listing
            done.stdout = b""
        else:
            # Profiler unusable: fall back to the unfiltered ffmpeg list.
            done.stdout = b"not json"
            done.stderr = b""
        return done

    assert list_devices(run_fn=fake) == ["Mic"]


def test_pick_default_device_prefers_mic():
    from text_c3po.runtimes.audio_devices import pick_default_device

    assert pick_default_device(["MacBook Air Microphone", "BlackHole 2ch"]) == (
        "MacBook Air Microphone"
    )
    assert pick_default_device(["BlackHole 2ch", "USB Mic"]) == "USB Mic"
    assert pick_default_device(["BlackHole 2ch"]) == "BlackHole 2ch"
    assert pick_default_device([]) is None
    assert pick_default_device(None) is None


def test_live_view_builds_device_picker_headless():
    from text_c3po.ui.live_view import build_live_view

    view = build_live_view(["Mic", "BlackHole 2ch"], "Mic")
    dropdown = view.data["device_dropdown"]
    assert dropdown.value == "Mic"
    assert [o.key for o in dropdown.options] == ["Mic", "BlackHole 2ch"]
    empty = build_live_view([], None)
    assert empty.data["device_dropdown"].options == []
    seen = []
    wired = build_live_view(["Mic"], "Mic", lambda e: seen.append(True))
    assert wired.data["device_dropdown"].on_select is not None
    wired.data["device_dropdown"].on_select(None)
    assert seen == [True]
    assert "captions_pane" in wired.data


def _caption(seq, **over):
    base = {
        "seq": seq,
        "kind": "caption",
        "text": "Hallo",
        "translation": "Hello",
        "source_lang": "de",
        "at": "2026-09-11T12:00:{:02d}+00:00".format(seq),
    }
    base.update(over)
    return base


def test_captions_sync_appends_in_order_once():
    from text_c3po.ui.captions import build_captions_pane, sync_captions

    pane = build_captions_pane()
    assert sync_captions(pane, []) == 0
    assert sync_captions(pane, [_caption(1), _caption(2)]) == 2
    assert sync_captions(pane, [_caption(1), _caption(2), _caption(3)]) == 1
    feed = pane.data["list"]
    assert len(feed.controls) == 3
    assert pane.data["rendered"] == [1, 2, 3]
    assert sync_captions(None, [_caption(9)]) == 0
    assert sync_captions(pane, None) == 0


def test_captions_rows_carry_timestamps_and_announcements():
    from text_c3po.ui.captions import _announce, build_captions_pane, sync_captions

    pane = build_captions_pane()
    sync_captions(
        pane,
        [
            _caption(1),
            _caption(2, kind="gap", text="…(restart)…", translation=""),
            _caption(
                3, kind="error", text="Couldn't parse that one. Retry.", translation=""
            ),
        ],
    )
    rows = pane.data["list"].controls
    assert len(rows) == 3
    assert rows[0].label.startswith("Hello")
    assert "Gap in captions" in rows[1].label
    assert "failed" in rows[2].label
    assert _announce(None) == ""
    assert _announce({}) == ""


def test_captions_error_row_retry_and_follow():
    from text_c3po.ui.captions import (
        build_captions_pane,
        jump_to_latest,
        on_pane_scroll,
        sync_captions,
    )

    seen = []
    pane = build_captions_pane(on_retry=lambda seq: seen.append(seq))
    sync_captions(pane, [_caption(1, kind="error", text="Boom", translation="")])
    error_row = pane.data["list"].controls[0].content
    retry = [c for c in error_row.controls if getattr(c, "on_click", None)]
    assert len(retry) == 1
    retry[0].on_click(None)
    assert seen == [1]
    assert pane.data["list"].auto_scroll is True
    assert pane.data["jump"].visible is False
    on_pane_scroll(pane)
    assert pane.data["follow"]["on"] is False
    assert pane.data["jump"].visible is True
    assert pane.data["list"].auto_scroll is False
    jump_to_latest(pane)
    assert pane.data["follow"]["on"] is True
    assert pane.data["jump"].visible is False
    on_pane_scroll(pane)
    assert pane.data["follow"]["on"] is False
    jump_to_latest(object())
    on_pane_scroll(None)
    jump_to_latest(None)


def test_jump_async_awaits_scroll():
    import asyncio

    from text_c3po.ui.captions import (
        build_captions_pane,
        jump_to_latest_async,
        sync_captions,
    )

    async def drive():
        from text_c3po.ui.captions import on_pane_scroll

        pane = build_captions_pane()
        sync_captions(pane, [_caption(1)])
        # Break follow first: restoring unbroken state proves nothing.
        on_pane_scroll(pane, None)
        assert pane.data["follow"]["on"] is False
        assert pane.data["jump"].visible is True
        await asyncio.wait_for(jump_to_latest_async(pane), timeout=5)
        return pane

    pane = asyncio.run(drive())
    assert pane.data["follow"]["on"] is True
    assert pane.data["jump"].visible is False


def _vad_frame(value, n=8000):
    import struct

    return struct.pack("<" + "h" * n, *([value] * n))


def _wav_samples(payload):
    import io
    import struct
    import wave

    with wave.open(io.BytesIO(payload), "rb") as w:
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        assert w.getframerate() == 16000
        raw = w.readframes(w.getnframes())
    return [s for (s,) in struct.iter_unpack("<h", raw)]


def test_frame_rms_constant_values():
    from text_c3po.services.vad import frame_rms

    assert frame_rms(_vad_frame(1000)) == 1000.0
    assert frame_rms(_vad_frame(-1000)) == 1000.0
    assert frame_rms(_vad_frame(0)) == 0.0
    assert frame_rms(b"") == 0.0
    assert frame_rms(_vad_frame(100)) == 100.0


def test_silence_threshold_boundary_is_speech():
    from text_c3po.services.vad import VadChunker

    speech, silence = _vad_frame(350), _vad_frame(349)
    chunker = VadChunker()
    assert chunker.feed(speech) == []
    assert chunker.feed(silence) == []
    assert chunker.flush() is not None
    chunker2 = VadChunker()
    assert chunker2.feed(silence) == []
    assert chunker2.flush() is None


def test_leading_silence_ignored():
    from text_c3po.services.vad import VadChunker

    chunker = VadChunker()
    for _ in range(3):
        assert chunker.feed(_vad_frame(0)) == []
    assert chunker.flush() is None


def test_two_silent_frames_flush_with_trailing_silence():
    from text_c3po.services.vad import VadChunker

    chunker = VadChunker()
    speech, silence = _vad_frame(1000), _vad_frame(0)
    assert chunker.feed(speech) == []
    assert chunker.feed(speech) == []
    assert chunker.feed(silence) == []
    out = chunker.feed(silence)
    assert len(out) == 1
    samples = _wav_samples(out[0])
    assert samples == [1000] * 16000 + [0] * 16000
    assert chunker.flush() is None


def test_single_silent_frame_does_not_flush():
    from text_c3po.services.vad import VadChunker

    chunker = VadChunker()
    assert chunker.feed(_vad_frame(1000)) == []
    assert chunker.feed(_vad_frame(0)) == []
    assert chunker.flush() is not None


def test_max_utterance_forces_flush_mid_speech():
    from text_c3po.services.vad import VadChunker

    chunker = VadChunker(max_utterance_s=1.0)
    assert chunker.feed(_vad_frame(1000)) == []
    out = chunker.feed(_vad_frame(1000))
    assert len(out) == 1
    assert _wav_samples(out[0]) == [1000] * 16000
    assert chunker.flush() is None


def test_state_resets_after_flush():
    from text_c3po.services.vad import VadChunker

    chunker = VadChunker()
    chunker.feed(_vad_frame(1000))
    chunker.feed(_vad_frame(0))
    first = chunker.feed(_vad_frame(0))
    assert len(first) == 1
    chunker.feed(_vad_frame(2000))
    chunker.feed(_vad_frame(0))
    second = chunker.feed(_vad_frame(0))
    assert len(second) == 1
    assert _wav_samples(second[0]) == [2000] * 8000 + [0] * 16000


def test_flush_emits_pending_without_trailing_silence():
    from text_c3po.services.vad import VadChunker

    chunker = VadChunker()
    chunker.feed(_vad_frame(1000))
    out = chunker.flush()
    assert out is not None
    assert _wav_samples(out) == [1000] * 8000
    assert chunker.flush() is None


def test_vad_never_raises_on_malformed_input():
    from text_c3po.services.vad import VadChunker, frame_rms, utterance_to_wav

    chunker = VadChunker(silence_rms="bad", max_utterance_s=None)
    assert chunker.feed(b"") == []
    assert chunker.feed(b"\x01") == []
    assert chunker.feed(None) == []
    assert chunker.flush() is None
    assert frame_rms(None) == 0.0
    assert isinstance(utterance_to_wav([0, 1, -1]), bytes)


class _FakeProcess:
    def __init__(self, alive=True, hang_on_wait=False):
        self._alive = alive
        self.hang_on_wait = hang_on_wait
        self.calls = []

    def poll(self):
        return None if self._alive else 0

    def terminate(self):
        self.calls.append("terminate")
        if not self.hang_on_wait:
            self._alive = False

    def kill(self):
        self.calls.append("kill")
        self._alive = False

    def wait(self, timeout=None):
        self.calls.append(("wait", timeout))
        if self.hang_on_wait and "kill" not in self.calls:
            raise TimeoutError("hung")
        self._alive = False
        return 0


def _manager(process=None, probe=None, model_path=None, **kwargs):
    from text_c3po.runtimes.process_manager import ProcessManager

    made = {}
    if model_path is None:
        model_path = __file__

    def factory(cmd, **kw):
        made["cmd"] = cmd
        if isinstance(process, Exception):
            raise process
        return process

    probes = {"calls": 0}

    def probe_fn():
        probes["calls"] += 1
        if isinstance(probe, list):
            return probe.pop(0) if probe else False
        return bool(probe)

    slept = []
    mgr = ProcessManager(
        model_path=model_path,
        popen_factory=factory,
        probe_fn=probe_fn,
        sleep_fn=slept.append,
        **kwargs,
    )
    return mgr, made, probes, slept


def test_resolve_language_code_uses_constant_or_auto():
    from text_c3po.runtimes.process_manager import resolve_language_code

    assert resolve_language_code("de") == "de"
    assert resolve_language_code("xx") == "auto"
    assert resolve_language_code(None) == "auto"
    assert resolve_language_code(" de ") == "de"


def test_build_command_transcribe_only():
    mgr, _, _, _ = _manager(process=_FakeProcess())
    cmd = mgr.build_command()
    assert cmd[0] == "whisper-server"
    assert "--translate" not in cmd
    assert cmd == [
        "whisper-server",
        "-m",
        mgr.model_path,
        "--host",
        "127.0.0.1",
        "--port",
        "9001",
        "--inference-path",
        "/inference",
        "-l",
        "auto",
    ]


def test_start_refuses_missing_model_without_spawning():
    from text_c3po.runtimes.process_manager import ProcessManager

    spawned = []
    mgr = ProcessManager(
        model_path="/does/not/exist.bin",
        popen_factory=lambda *a, **k: spawned.append(a) or _FakeProcess(),
    )
    assert mgr.start() is False
    assert spawned == []
    assert mgr.is_alive() is False


def test_start_spawn_failure_is_false_not_raise():
    mgr, made, _, _ = _manager(process=OSError("no binary"))
    assert mgr.start() is False
    assert "cmd" in made
    assert mgr._process is None
    assert mgr.is_alive() is False


def test_stop_terminates_and_forgets():
    mgr, _, _, _ = _manager(process=_FakeProcess())
    assert mgr.start() is True
    mgr.stop()
    assert mgr.is_alive() is False
    mgr.stop()


def test_stop_kills_hung_process():
    proc = _FakeProcess(hang_on_wait=True)
    mgr, _, _, _ = _manager(process=proc)
    assert mgr.start() is True
    mgr.stop()
    assert "terminate" in proc.calls
    assert "kill" in proc.calls
    assert mgr.is_alive() is False


def test_wait_ready_polls_until_serving():
    mgr, _, probes, slept = _manager(process=_FakeProcess(), probe=[False, False, True])
    assert mgr.wait_ready(timeout_s=5.0) is True
    assert probes["calls"] == 3
    assert len(slept) == 2


def test_wait_ready_times_out():
    mgr, _, probes, _ = _manager(process=_FakeProcess(), probe=[])
    assert mgr.wait_ready(timeout_s=0) is False
    assert probes["calls"] >= 1


def test_wait_ready_fast_fails_on_dead_child():
    # D7-A review: a crashed child must not burn the 30 s cold-load
    # budget — one probe, no sleeps, immediate False.
    mgr, _, probes, slept = _manager(process=_FakeProcess(alive=False), probe=[])
    assert mgr.start() is False  # dead on arrival, but owned
    assert mgr.wait_ready(timeout_s=30.0) is False
    assert probes["calls"] == 1
    assert slept == []


def test_wait_ready_bad_timeout_forms():
    mgr, _, _, _ = _manager(process=_FakeProcess(), probe=True)
    assert mgr.wait_ready(timeout_s=None) is True
    assert mgr.wait_ready(timeout_s=-5) is True


def test_default_probe_uses_manager_port():
    import text_c3po.runtimes.process_manager as pm

    from text_c3po.runtimes.process_manager import ProcessManager

    seen = []
    orig = pm.probe_serving
    pm.probe_serving = lambda host, port=9001: seen.append((host, port)) or False
    try:
        mgr = ProcessManager(
            model_path=__file__,
            port=9999,
            sleep_fn=lambda s: None,
        )
        assert mgr.wait_ready(timeout_s=0) is False
    finally:
        pm.probe_serving = orig
    assert seen and seen[0] == ("127.0.0.1", 9999)


def test_default_model_path_resolution(tmp_path):
    from text_c3po.runtimes.process_manager import default_model_path

    # env={} throughout: the real os.environ may export WHISPER_MODEL
    # (the app's own documented variable) and flip hermetic asserts.
    assert default_model_path(search_dirs=[str(tmp_path)], env={}) is None
    model = tmp_path / "ggml-small.bin"
    model.write_bytes(b"fake")
    assert default_model_path(search_dirs=[str(tmp_path)]) == str(model)
    assert default_model_path(
        search_dirs=[str(tmp_path)], env={"WHISPER_MODEL": str(model)}
    ) == str(model)
    assert default_model_path(
        search_dirs=[str(tmp_path)], env={"WHISPER_MODEL": "/nope.bin"}
    ) == str(model)
    # Root-anchored default search (shared paths helper, no __file__
    # joins): a models/ dir under the given root resolves, and anything
    # returned must exist.
    import os

    assert default_model_path(env={}, root=str(tmp_path / "empty")) is None
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    (models_dir / "ggml-small.bin").write_bytes(b"fake")
    resolved = default_model_path(env={}, root=str(tmp_path))
    assert resolved == str(models_dir / "ggml-small.bin")
    assert os.path.isfile(resolved)


def test_ensure_running_reports_ready_restarted_failed():
    mgr, _, _, _ = _manager(process=_FakeProcess(), probe=True)
    assert mgr.start() is True
    assert mgr.ensure_running() == "ready"

    restarted, _, _, _ = _manager(process=_FakeProcess(), probe=[True])
    restarted._process = _FakeProcess(alive=False)
    assert restarted.ensure_running() == "restarted"

    dead, _, _, _ = _manager(process=_FakeProcess(), probe=[])
    dead._process = _FakeProcess(alive=False)
    dead.wait_ready = lambda timeout_s=0: False
    assert dead.ensure_running() == "failed"


def test_context_manager_stops_on_exit():
    mgr, _, _, _ = _manager(process=_FakeProcess(), probe=True)
    with mgr as entered:
        assert entered is mgr
        assert mgr.is_alive() is True
    assert mgr.is_alive() is False


class _FakeCompleted:
    def __init__(self, returncode=0, stdout=b"", stderr=b""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class _FakeResponse:
    def __init__(self, body: bytes):
        self._body = body

    def read(self):
        return self._body


def test_decode_rejects_before_any_subprocess(tmp_path):
    from text_c3po.runtimes.audio_file import decode_to_wav

    txt = tmp_path / "song.txt"
    txt.write_bytes(b"notes")
    calls = []
    out = decode_to_wav(str(txt), run_fn=lambda a: calls.append(a))
    assert calls == []
    assert out["retryable"] is False
    assert "mp3" in out["error"]
    ghost = tmp_path / "no-such-file.wav"
    assert not ghost.exists()
    missing = decode_to_wav(str(ghost), run_fn=lambda a: calls.append(a))
    assert calls == []
    assert missing["retryable"] is False
    assert decode_to_wav("", run_fn=lambda a: calls.append(a))["retryable"] is False


def test_decode_to_wav_success_and_failures(tmp_path):
    from text_c3po.runtimes.audio_file import decode_to_wav

    src = tmp_path / "clip.MP3"
    src.write_bytes(b"fake")
    seen = []

    def ok(argv):
        seen.append(argv)
        return _FakeCompleted(returncode=0, stdout=b"RIFF....WAVE")

    out = decode_to_wav(str(src), run_fn=ok)
    assert out == {"wav": b"RIFF....WAVE"}
    assert seen[0][:3] == ["ffmpeg", "-hide_banner", "-loglevel"]
    assert "-ac" in seen[0] and "1" in seen[0]
    assert "-ar" in seen[0] and "16000" in seen[0]

    bad = decode_to_wav(
        str(src), run_fn=lambda a: _FakeCompleted(returncode=1, stderr=b"boom")
    )
    assert bad["retryable"] is False
    assert "boom" in bad["error"]

    def no_ffmpeg(argv):
        raise FileNotFoundError("ffmpeg")

    gone = decode_to_wav(str(src), run_fn=no_ffmpeg)
    assert gone["retryable"] is True
    assert "ffmpeg" in gone["error"].lower()

    empty = decode_to_wav(str(src), run_fn=lambda a: _FakeCompleted(stdout=b""))
    assert empty["retryable"] is False


def test_transcribe_wav_success_and_failures():
    import json

    from text_c3po.runtimes.whisper_client import transcribe_wav

    seen = []

    def ok(request):
        seen.append(request)
        return _FakeResponse(json.dumps({"text": "  hallo welt "}).encode())

    assert transcribe_wav(b"WAVE", urlopen_fn=ok) == {"text": "hallo welt"}
    assert "multipart/form-data" in seen[0].get_header("Content-type")

    def down(request):
        raise ConnectionRefusedError("down")

    failed = transcribe_wav(b"WAVE", urlopen_fn=down)
    assert failed == {
        "error": "Couldn't reach whisper-server. Retry.",
        "retryable": True,
    }
    assert (
        transcribe_wav(b"WAVE", urlopen_fn=lambda r: _FakeResponse(b"nope"))[
            "retryable"
        ]
        is True
    )
    assert (
        transcribe_wav(
            b"WAVE",
            urlopen_fn=lambda r: _FakeResponse(json.dumps({"nada": 1}).encode()),
        )["retryable"]
        is True
    )
    assert (
        transcribe_wav(
            b"WAVE",
            urlopen_fn=lambda r: _FakeResponse(json.dumps([1, 2]).encode()),
        )["retryable"]
        is True
    )
    assert (
        transcribe_wav(
            b"WAVE",
            urlopen_fn=lambda r: _FakeResponse(json.dumps({"text": 123}).encode()),
        )["retryable"]
        is True
    )


def test_transcribe_file_end_to_end_with_stubs():
    from text_c3po.services.asr import transcribe_file

    calls = []

    def decode(path):
        calls.append(("decode", path))
        return {"wav": b"WAVE"}

    def transcribe(wav):
        calls.append(("transcribe", wav))
        return {"text": "Guten Morgen"}

    def translate(text, target, model):
        calls.append(("translate", text, target, model))
        return {"formal": "Good morning", "informal": "Morning!"}

    out = transcribe_file(
        "/tmp/a.wav",
        "English",
        "lfm2.5:latest",
        decode_fn=decode,
        transcribe_fn=transcribe,
        translate_fn=translate,
    )
    assert out == {"formal": "Good morning", "informal": "Morning!"}
    assert calls == [
        ("decode", "/tmp/a.wav"),
        ("transcribe", b"WAVE"),
        ("translate", "Guten Morgen", "English", "lfm2.5:latest"),
    ]


def test_transcribe_file_short_circuits():
    from text_c3po.services.asr import transcribe_file

    calls = []

    def boom_decode(path):
        return {"error": "Unsupported container '.txt'", "retryable": False}

    def translate(text, target, model):
        calls.append(text)
        return {"formal": text}

    out = transcribe_file(
        "/tmp/a.txt", "English", "m", decode_fn=boom_decode, translate_fn=translate
    )
    assert out["retryable"] is False
    assert calls == []

    def blank_transcribe(wav):
        return {"text": " [BLANK_AUDIO]\n"}

    out = transcribe_file(
        "/tmp/a.wav",
        "English",
        "m",
        decode_fn=lambda p: {"wav": b"WAVE"},
        transcribe_fn=blank_transcribe,
        translate_fn=translate,
    )
    assert out == {"error": "No speech found in that file.", "retryable": False}
    assert calls == []

    def down_transcribe(wav):
        return {"error": "Couldn't reach whisper-server. Retry.", "retryable": True}

    out = transcribe_file(
        "/tmp/a.wav",
        "English",
        "m",
        decode_fn=lambda p: {"wav": b"WAVE"},
        transcribe_fn=down_transcribe,
        translate_fn=translate,
    )
    assert out["retryable"] is True
    assert calls == []


def test_reset_pane_clears_for_new_session():
    from text_c3po.ui.captions import (
        build_captions_pane,
        on_pane_scroll,
        reset_pane,
        sync_captions,
    )

    pane = build_captions_pane()
    sync_captions(pane, [_caption(1), _caption(2)])
    on_pane_scroll(pane)
    reset_pane(pane)
    assert pane.data["list"].controls == []
    assert pane.data["rendered"] == []
    assert pane.data["follow"]["on"] is True
    assert pane.data["jump"].visible is False
    reset_pane(None)
    reset_pane(object())


def test_paint_status_with_fakes():
    from text_c3po.ui.status import LIVE_RED, paint_status, status_dot

    class Fake:
        pass

    dot, label = Fake(), Fake()
    paint_status(dot, label, LIVE_RED, "Live")
    assert (dot.bgcolor, label.value) == (LIVE_RED, "Live")
    paint_status(None, None, LIVE_RED, "x")
    paint_status(object(), object(), LIVE_RED, "x")
    assert status_dot(LIVE_RED).bgcolor == LIVE_RED


def test_live_view_session_controls():
    from text_c3po.ui.live_view import build_live_view

    view = build_live_view(["Mic"], "Mic")
    assert view.data["start_button"].content == "Start"
    assert view.data["stop_button"].visible is False
    assert view.data["capture_label"].value == "Idle"
    assert view.data["whisper_label"].value == "Whisper: ?"
    assert view.data["model_label"].value == "Model: ?"


class _FakeStream:
    def __init__(self, frames):
        self._frames = list(frames)
        self.started = False
        self.closed = False

    def start(self):
        self.started = True

    def read(self, n):
        if not self._frames:
            raise RuntimeError("stream ended")
        return self._frames.pop(0), False

    def close(self):
        self.closed = True


def _speech_frames(value=1000, n=2):
    return [_vad_frame(value) for _ in range(n)]


def _runner_controller():
    from text_c3po.services.session import SessionController

    return SessionController(
        target_language="English",
        model="m",
        translate_fn=lambda text, target, model: {"formal": text},
    )


def test_runner_posts_utterance_with_source_lang():
    from text_c3po.services.live_runner import LiveRunner

    ctl = _runner_controller()
    ctl.start_session()
    fired = []
    stream = _FakeStream(_speech_frames() + [_vad_frame(0)] * 2)
    runner = LiveRunner(
        ctl,
        device="Mic",
        source_lang="German",
        transcribe_fn=lambda wav: {"text": "Hallo"},
        stream_factory=lambda device: stream,
        on_utterance=lambda: fired.append(True),
    )
    assert runner.is_running() is False
    assert runner.run() == 1
    assert stream.closed is True
    assert fired
    assert ctl.pending() == 1
    added = ctl.drain()
    assert added[0]["source_lang"] == "German"
    assert added[0]["translation"] == "Hallo"


def test_runner_gap_on_transcribe_failure():
    from text_c3po.services.live_runner import LiveRunner

    ctl = _runner_controller()
    ctl.start_session()
    stream = _FakeStream(_speech_frames() + [_vad_frame(0)] * 2)

    def down(wav):
        raise ConnectionError("down")

    runner = LiveRunner(ctl, transcribe_fn=down, stream_factory=lambda device: stream)
    assert runner.run() == 0
    assert ctl.drain() == []
    gaps = [c for c in ctl.captions() if c["kind"] == "gap"]
    assert len(gaps) == 1
    assert "whisper" in gaps[0]["text"].lower()


def test_runner_no_audio_trip_on_digital_silence():
    from text_c3po.services.live_runner import REASON_NO_AUDIO, LiveRunner

    ctl = _runner_controller()
    ctl.start_session()

    def never_called(wav):
        raise AssertionError("no utterance should flush from pure zeros")

    stream = _FakeStream([_vad_frame(0)] * 120)
    runner = LiveRunner(
        ctl, transcribe_fn=never_called, stream_factory=lambda d: stream
    )
    assert runner.run() == 0
    assert runner.end_reason == REASON_NO_AUDIO
    assert runner.was_stopped() is False


def test_runner_speech_resets_no_audio_counter():
    from text_c3po.services.live_runner import LiveRunner

    ctl = _runner_controller()
    ctl.start_session()
    frames = [_vad_frame(0)] * 119 + _speech_frames() + [_vad_frame(0)] * 119
    runner = LiveRunner(
        ctl,
        transcribe_fn=lambda wav: {"text": "x"},
        stream_factory=lambda d: _FakeStream(frames),
    )
    runner.run()
    assert runner.end_reason is None


def test_runner_no_stream_returns_zero():
    from text_c3po.services.live_runner import LiveRunner

    ctl = _runner_controller()
    ctl.start_session()

    def no_factory(device):
        raise OSError("no ffmpeg")

    assert LiveRunner(ctl, stream_factory=no_factory).run() == 0
    assert LiveRunner(ctl, stream_factory=lambda device: None).run() == 0
    # Default factory with no device resolves nothing and never touches
    # hardware: clean zero, no raise.
    assert LiveRunner(ctl, transcribe_fn=lambda w: {"text": "x"}).run() == 0


class _BlockingStream(_FakeStream):
    """read() parks until released; records lifecycle call order."""

    def __init__(self):
        super().__init__([])
        self.entered = threading.Event()
        self.release = threading.Event()
        self.calls = []

    def read(self, n):
        self.calls.append("read")
        self.entered.set()
        assert self.release.wait(timeout=10), "worker never released"
        raise RuntimeError("stream ended")

    def close(self):
        self.calls.append("close")
        self.closed = True


def test_runner_stop_is_prompt():
    import threading

    from text_c3po.services.live_runner import LiveRunner

    ctl = _runner_controller()
    ctl.start_session()
    stream = _BlockingStream()
    runner = LiveRunner(
        ctl,
        transcribe_fn=lambda wav: {"text": "x"},
        stream_factory=lambda device: stream,
    )
    done = []
    worker = threading.Thread(target=lambda: done.append(runner.run()))
    worker.start()
    # Event-gated: no sleep-race — the worker is provably inside read().
    assert stream.entered.wait(timeout=5) is True
    assert runner.is_running() is True
    assert runner.run() == 0
    runner.request_stop()
    stream.release.set()
    worker.join(timeout=5)
    assert not worker.is_alive()
    assert done == [0]
    assert runner.is_running() is False
    # Close ordering: the blocked reader is released by close; both
    # owners (request_stop and the loop finally) close exactly once.
    assert stream.calls[0] == "read"
    assert stream.calls.count("close") == 2
    assert stream.closed is True


def test_runner_was_stopped_distinguishes_stop_from_stream_end():
    from text_c3po.services.live_runner import LiveRunner

    ctl = _runner_controller()
    ctl.start_session()
    runner = LiveRunner(
        ctl,
        transcribe_fn=lambda wav: {"text": "x"},
        stream_factory=lambda device: _FakeStream([_vad_frame(0)]),
    )
    assert runner.was_stopped() is False
    runner.run()
    assert runner.was_stopped() is False
    runner.request_stop()
    assert runner.was_stopped() is True


def test_runner_stop_before_run():
    from text_c3po.services.live_runner import LiveRunner

    ctl = _runner_controller()
    ctl.start_session()
    reads = []
    stream = _FakeStream([_vad_frame(0)])
    orig_read = stream.read
    stream.read = lambda n: reads.append(n) or orig_read(n)
    runner = LiveRunner(
        ctl,
        transcribe_fn=lambda wav: {"text": "x"},
        stream_factory=lambda device: stream,
    )
    runner.request_stop()
    assert runner.run() == 0
    assert reads == []


def test_runner_reports_open_status():
    from text_c3po.services.live_runner import LiveRunner

    ctl = _runner_controller()
    ctl.start_session()
    statuses = []
    stream = _FakeStream([_vad_frame(0)])
    runner = LiveRunner(
        ctl,
        transcribe_fn=lambda wav: {"text": "x"},
        stream_factory=lambda device: stream,
        on_status=lambda opened, reason="": statuses.append((opened, reason)),
    )
    stream.read = lambda n: (_ for _ in ()).throw(RuntimeError("end"))
    assert runner.run() == 0
    assert statuses[0] == (True, "open")

    ctl2 = _runner_controller()
    ctl2.start_session()
    statuses2 = []
    runner2 = LiveRunner(
        ctl2,
        transcribe_fn=lambda wav: {"text": "x"},
        stream_factory=lambda device: (_ for _ in ()).throw(OSError("nope")),
        on_status=lambda opened, reason="": statuses2.append((opened, reason)),
    )
    assert runner2.run() == 0
    # D7-A: the failure reason carries the underlying detail so the UI
    # can surface it instead of a bare "couldn't open".
    assert statuses2 == [(False, "open-failed: nope")]

    ctl3 = _runner_controller()
    ctl3.start_session()
    statuses3 = []
    runner3 = LiveRunner(
        ctl3,
        transcribe_fn=lambda wav: {"text": "x"},
        stream_factory=lambda device: _FakeStream([]),
        on_status=lambda opened, reason="": statuses3.append((opened, reason)),
    )
    runner3.request_stop()
    assert runner3.run() == 0
    assert statuses3 == [(False, "stop")]


def test_runner_flushes_tail_on_stream_end():
    from text_c3po.services.live_runner import LiveRunner

    ctl = _runner_controller()
    ctl.start_session()
    stream = _FakeStream(_speech_frames())
    runner = LiveRunner(
        ctl,
        transcribe_fn=lambda wav: {"text": "Hallo"},
        stream_factory=lambda device: stream,
    )
    assert runner.run() == 1
    assert ctl.drain()[0]["translation"] == "Hallo"


def test_open_input_stream_spawn_failure():
    from text_c3po.services.live_runner import open_input_stream

    def missing(argv):
        raise FileNotFoundError("no ffmpeg")

    try:
        open_input_stream(device="Mic", popen_factory=missing)
        raised = False
    except OSError as exc:
        raised = "ffmpeg" in str(exc).lower()
    assert raised is True


def test_open_input_stream_reaps_instant_death(monkeypatch):
    # Child already exited (stale index): raises readably and reaps it.
    import text_c3po.services.live_runner as lr

    from text_c3po.services.live_runner import open_input_stream

    monkeypatch.setattr(lr, "_resolve_av_index", lambda device: 99)

    class DeadProc:
        def __init__(self):
            self.waited = False

        def poll(self):
            return 1

        def wait(self, timeout=None):
            self.waited = True
            return 1

    made = []

    def factory(argv):
        assert argv[argv.index("-i") + 1] == ":99"
        proc = DeadProc()
        made.append(proc)
        return proc

    try:
        open_input_stream(device="Mic", popen_factory=factory)
        raised = False
    except OSError:
        raised = True
    assert raised is True
    assert made and made[0].waited is True


def test_open_input_stream_kills_byte_starved_child(monkeypatch):
    # Field case 2026-09-18: ffmpeg hung pre-first-byte on a busy device
    # (alive, SIGTERM-immune, zero evidence). The watchdog must kill it
    # and refuse readably instead of wedging the capture thread.
    import os

    import text_c3po.services.live_runner as lr
    from text_c3po.services.live_runner import open_input_stream

    monkeypatch.setattr(lr, "FIRST_BYTES_TIMEOUT_S", 0.05)
    monkeypatch.setattr(lr, "_resolve_av_index", lambda device: 3)
    rfd, wfd = os.pipe()

    class StarvedProc:
        def __init__(self):
            self.stdout = os.fdopen(rfd, "rb")
            self.stderr = None
            self.terminated = False
            self.killed = False

        def poll(self):
            return None

        def terminate(self):
            self.terminated = True

        def kill(self):
            self.killed = True

        def wait(self, timeout=None):
            return 0

    made = []

    def factory(argv):
        assert argv[argv.index("-i") + 1] == ":3"
        proc = StarvedProc()
        made.append(proc)
        return proc

    try:
        open_input_stream(device="Mic", popen_factory=factory)
        raised = False
    except OSError as exc:
        raised = "busy" in str(exc)
    assert raised is True
    assert made and (made[0].terminated or made[0].killed)
    try:
        made[0].stdout.close()
    except Exception:
        pass
    try:
        os.close(wfd)
    except Exception:
        pass


def test_ffmpeg_pipe_stream_exact_read_and_eof():
    import io

    from text_c3po.services.live_runner import FfmpegPipeStream

    class ShortReader(io.BytesIO):
        def read(self, n=-1):  # at most 1 byte: forces accumulation
            if n == 0:
                return b""
            return super().read(1)

    class Proc:
        def __init__(self, buf):
            self.stdout = ShortReader(buf)
            self.terminated = False
            self.waited = False

        def poll(self):
            return None

        def terminate(self):
            self.terminated = True

        def kill(self):
            pass

        def wait(self, timeout=None):
            self.waited = True
            return 0

    proc = Proc(b"\x01\x02\x03\x04\x05\x06")
    stream = FfmpegPipeStream(proc)
    data, overflow = stream.read(2)  # 4 bytes from 1-byte reads
    assert data == b"\x01\x02\x03\x04" and overflow is False
    data, _ = stream.read(1)
    assert data == b"\x05\x06"
    # EOF raises so the capture loop breaks instead of spinning.
    try:
        stream.read(1)
        eof = False
    except IOError:
        eof = True
    assert eof is True
    stream.close()
    assert proc.terminated is True and proc.waited is True


def test_concurrent_drains_keep_unique_seqs():
    import threading

    ctl = _session_controller()
    ctl.start_session()
    for i in range(50):
        assert ctl.post_utterance("u{}".format(i)) is True

    def drain_all():
        while ctl.pending():
            ctl.drain()

    threads = [threading.Thread(target=drain_all) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert all(not t.is_alive() for t in threads)
    seqs = sorted(c["seq"] for c in ctl.captions())
    assert seqs == list(range(1, 51))


def test_non_dict_translate_becomes_error_caption():
    from text_c3po.services.session import SessionController

    ctl = SessionController(
        target_language="English",
        model="m",
        translate_fn=lambda text, target, model: ["not", "a", "dict"],
    )
    ctl.start_session()
    ctl.post_utterance("Hallo")
    added = ctl.drain()
    assert len(added) == 1
    assert added[0]["kind"] == "error"
    assert "Retry" in added[0]["text"]


def test_retry_flips_row_in_place():
    from text_c3po.services.session import SessionController
    from text_c3po.ui.captions import build_captions_pane, sync_captions

    states = {"fail": True}

    def flip(text, target, model):
        if states["fail"]:
            return {"error": "down", "retryable": True}
        return {"formal": "OK:" + text}

    ctl = SessionController(target_language="English", model="m", translate_fn=flip)
    ctl.start_session()
    ctl.post_utterance("Hallo")
    ctl.drain()
    pane = build_captions_pane()
    assert sync_captions(pane, ctl.captions()) == 1
    assert len(pane.data["list"].controls) == 1
    states["fail"] = False
    assert ctl.retry_caption(1)["kind"] == "caption"
    assert sync_captions(pane, ctl.captions()) == 1
    assert len(pane.data["list"].controls) == 1
    body = pane.data["list"].controls[0].content.controls[1]
    assert body.value == "OK:Hallo"


def test_scroll_filter_user_only():
    from flet.controls.scrollable_control import ScrollType

    from text_c3po.ui.captions import build_captions_pane, on_pane_scroll, sync_captions

    class FakeEvent:
        def __init__(self, event_type):
            self.event_type = event_type

    pane = build_captions_pane()
    sync_captions(pane, [_caption(1)])
    on_pane_scroll(pane, FakeEvent(ScrollType.UPDATE))
    assert pane.data["follow"]["on"] is True
    assert pane.data["jump"].visible is False
    on_pane_scroll(pane, FakeEvent(ScrollType.USER))
    assert pane.data["follow"]["on"] is False
    assert pane.data["jump"].visible is True


def test_jump_empty_leaves_follow_armed():
    from text_c3po.ui.captions import (
        build_captions_pane,
        jump_to_latest,
        on_pane_scroll,
    )

    pane = build_captions_pane()
    jump_to_latest(pane)
    assert pane.data["follow"]["on"] is True
    on_pane_scroll(pane, None)
    assert pane.data["follow"]["on"] is False


def test_runner_tail_posts_after_stop():
    # Speech buffered when Stop lands still transcribes: the closed
    # session drops the late post, but an open session keeps it.
    from text_c3po.services.live_runner import LiveRunner

    ctl = _runner_controller()
    ctl.start_session()
    calls = {"reads": 0}

    class StopAfterSpeech(_FakeStream):
        def __init__(self, runner_box):
            super().__init__(_speech_frames())
            self._box = runner_box

        def read(self, n):
            if not self._frames:
                self._box[0].request_stop()
                raise RuntimeError("stream ended")
            return super().read(n)

    box = [None]
    stream = StopAfterSpeech(box)
    runner = LiveRunner(
        ctl,
        transcribe_fn=lambda wav: {"text": "Hallo"},
        stream_factory=lambda device: stream,
    )
    box[0] = runner
    assert runner.run() == 1
    assert ctl.drain()[0]["translation"] == "Hallo"


def test_whisper_response_closed_on_read_failure():
    import json

    from text_c3po.runtimes.whisper_client import transcribe_wav

    closed = []

    class ClosingResponse(_FakeResponse):
        def close(self):
            closed.append(True)

    class BadRead(ClosingResponse):
        def read(self):
            raise OSError("truncated")

    out = transcribe_wav(b"WAVE", urlopen_fn=lambda r: BadRead(b'{"text":"x"}'))
    assert out["retryable"] is True
    assert closed == [True]

    closed.clear()
    out = transcribe_wav(
        b"WAVE",
        urlopen_fn=lambda r: ClosingResponse(json.dumps({"text": "hi"}).encode()),
    )
    assert out == {"text": "hi"}
    assert closed == [True]


def test_eval_main_offline_paths(monkeypatch, tmp_path):
    import text_c3po.services.eval_harness as harness

    monkeypatch.setattr(harness, "check_ollama", lambda: (True, ["m"]))
    monkeypatch.setattr(harness, "list_models", lambda: ["m"])

    def good(text, target, model):
        return {"formal": text}

    research = tmp_path / "r.md"
    code = harness.main(
        ["--models", "m", "--languages", "German", "--research-path", str(research)],
        translate_fn=good,
    )
    assert code == harness.EXIT_PASS
    body = research.read_text()
    assert "## E4 gate — 1x5 matrix" in body

    def bad(text, target, model):
        return {"error": "x", "retryable": True}

    research2 = tmp_path / "r2.md"
    code = harness.main(
        ["--models", "m", "--languages", "all", "--research-path", str(research2)],
        translate_fn=bad,
    )
    assert code == harness.EXIT_GATE_FAIL
    assert "## E4 gate — 23x5 full matrix" in research2.read_text()


def test_decode_default_runner_carries_timeout(monkeypatch, tmp_path):
    import subprocess

    import text_c3po.runtimes.audio_file as af

    seen = {}

    class Completed:
        returncode = 0
        stdout = b"WAVE"
        stderr = b""

    def fake_run(argv, **kwargs):
        seen.update(kwargs)
        return Completed()

    monkeypatch.setattr(subprocess, "run", fake_run)
    ghost = tmp_path / "whatever.wav"
    out = af.decode_to_wav(str(ghost), run_fn=None)
    assert out["retryable"] is False
    assert seen == {}
    src = tmp_path / "c.wav"
    src.write_bytes(b"fake")
    out = af.decode_to_wav(str(src), run_fn=None)
    assert out == {"wav": b"WAVE"}
    assert seen.get("timeout") == af.DECODE_TIMEOUT_S
    assert af.DECODE_TIMEOUT_S == 300.0


def test_format_table_zero_total():
    from text_c3po.services.eval_harness import format_table

    table = format_table(
        {"m": {"valid": 0, "total": 0, "per_language": {}}}, ["German"]
    )
    assert "0%" in table and "FAIL" in table


def _web_smoke_helpers():
    """Import test_web_smoke.py by path (tests/ is not a package)."""
    import importlib.util
    import os

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_web_smoke.py")
    spec = importlib.util.spec_from_file_location("test_web_smoke_probe", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_port_closed_probe():
    import socket

    helpers = _web_smoke_helpers()
    port = helpers._free_port()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", port))
        sock.listen(1)
        assert helpers._port_closed(port) is False
    assert helpers._port_closed(port) is True


def test_e3_5_scroll_event_forwarding():
    """E3-5: USER scroll disables follow, programmatic does not."""
    from text_c3po.ui.captions import build_captions_pane

    pane = build_captions_pane()
    feed = pane.data["list"]
    assert callable(feed.on_scroll)

    class FakeType:
        name = "USER"

    class FakeEvent:
        event_type = FakeType()

    feed.on_scroll(FakeEvent())
    assert pane.data["follow"]["on"] is False

    from text_c3po.ui.captions import jump_to_latest

    jump_to_latest(pane)
    assert pane.data["follow"]["on"] is True

    class ProgType:
        name = "UPDATE"

    class ProgEvent:
        event_type = ProgType()

    feed.on_scroll(ProgEvent())
    assert pane.data["follow"]["on"] is True


def test_e3_7_mark_gap_single_lock_ordering():
    """E3-7: mark_gap seq+append atomic; drain cannot interleave."""
    from text_c3po.services.session import SessionController

    ctl = SessionController(
        target_language="English",
        model="m",
        translate_fn=lambda text, target, model: {"formal": text},
    )
    ctl.start_session()
    ctl.post_utterance("a")
    ctl.drain()
    gap = ctl.mark_gap("restart")
    assert gap["seq"] == 2
    assert [c["seq"] for c in ctl.captions()] == [1, 2]


def test_e3_7_restart_labels_queued_as_gap():
    """E3-7: start_session no longer silently drops queued utterances."""
    from text_c3po.services.session import SessionController

    ctl = SessionController(
        target_language="English",
        model="m",
        translate_fn=lambda text, target, model: {"formal": text},
    )
    ctl.start_session()
    ctl.post_utterance("queued-but-never-drained")
    sid = ctl.start_session()
    assert sid == 2
    caps = ctl.captions()
    assert len(caps) == 1 and caps[0]["kind"] == "gap"
    assert "discarded" in caps[0]["text"]


def test_e3_7_stale_drain_after_restart_is_dropped():
    """Review #6: items posted in session 1 never land in session 2."""
    from text_c3po.services.session import SessionController

    translated = []
    ctl = SessionController(
        target_language="English",
        model="m",
        translate_fn=lambda text, target, model: (
            translated.append(text) or {"formal": text}
        ),
    )
    ctl.start_session()
    ctl.post_utterance("stale-from-session-1")
    ctl.start_session()  # restart without draining: gap row + new epoch
    added = ctl.drain()
    assert added == []
    caps = ctl.captions()
    assert len(caps) == 1 and caps[0]["kind"] == "gap"
    ctl.post_utterance("fresh-in-session-2")
    added = ctl.drain()
    assert [c["seq"] for c in added] == [2]
    assert added[0]["translation"] == "fresh-in-session-2"


def test_e3_8_source_picker_is_auto_detect():
    """D2-A: source picker is read-only Auto-detect, not 23 languages."""
    from text_c3po.languages import name_for_code
    from text_c3po.ui.language_pickers import build_source_dropdown

    picker = build_source_dropdown()
    assert picker.disabled is True
    assert picker.value == "auto"
    assert [o.key for o in picker.options] == ["auto"]
    assert "auto" in str(picker.label).lower()
    # Review #11 close-out: "auto" normalizes to "" at the app boundary
    # (no such language code), so it never reaches whisper or the UI.
    assert name_for_code("auto") == ""


def test_e3_6_overflow_marks_gap_and_callback_async():
    """E3-6: capture overflow becomes a gap row; callback off read path."""
    from text_c3po.services.live_runner import LiveRunner
    from text_c3po.services.session import SessionController

    ctl = SessionController(
        target_language="English",
        model="m",
        translate_fn=lambda text, target, model: {"formal": text},
    )
    ctl.start_session()

    class OverflowOnceStream:
        """First read reports overflow, then the stream ends."""

        def __init__(self):
            self.closed = False
            self.calls = 0

        def read(self, n):
            import struct

            self.calls += 1
            if self.calls == 1:
                return struct.pack("<8000h", *([0] * 8000)), True
            raise RuntimeError("stream ended")

        def close(self):
            self.closed = True

    fired = []
    runner = LiveRunner(
        ctl,
        transcribe_fn=lambda wav: {"text": "x"},
        stream_factory=lambda device: OverflowOnceStream(),
        on_utterance=lambda: fired.append(True),
    )
    assert runner.run() == 0
    gaps = [c for c in ctl.captions() if c["kind"] == "gap"]
    assert gaps and "overflow" in gaps[0]["text"]
    assert fired


def test_e3_10_global_stop_aborts_all_streams():
    """D4-A: cancel_inflight closes every registered stream (global)."""
    from text_c3po.services import translation as tmod

    closed = []

    class S1:
        def close(self):
            closed.append("s1")

    class S2:
        def close(self):
            closed.append("s2")

    s1, s2 = S1(), S2()
    tmod._ACTIVE_STREAMS.add(s1)
    tmod._ACTIVE_STREAMS.add(s2)
    try:
        assert tmod.cancel_inflight() >= 2
    finally:
        tmod._ACTIVE_STREAMS.discard(s1)
        tmod._ACTIVE_STREAMS.discard(s2)
    assert sorted(closed) == ["s1", "s2"]


def test_e3_9_render_point_tripwire():
    """E3-9 B+ (loop marshaling 2026-09-14): page.update() is direct only here.

    AST-scans app.py: every `page.update()` call must live in
    _locked_update (the single render point, reached via _ui_update's
    loop marshaling) or one of the six main-thread event handlers; all
    background paths must go through _ui_update. Prevents regression to
    raw-thread updates, which flet 0.86 silently drops.
    """
    import ast
    import os

    from text_c3po.paths import find_project_root

    path = os.path.join(find_project_root(), "src", "text_c3po", "app.py")
    tree = ast.parse(open(path).read())
    whitelist = {
        "_ui_update",
        "_locked_update",
        "on_mode_change",
        "_reprobe_and_refresh",
        "on_translate",
        "on_start_live",
        "on_stop_live",
        "main",
    }
    offenders = []

    def visit(node, stack):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                visit(child, stack + [child.name])
            elif (
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Attribute)
                and child.func.attr == "update"
                and isinstance(child.func.value, ast.Name)
                and child.func.value.id == "page"
            ):
                innermost = stack[-1] if stack else "<module>"
                if innermost not in whitelist:
                    offenders.append(innermost)
            else:
                visit(child, stack)

    visit(tree, [])
    assert offenders == [], "direct page.update() outside whitelist: {}".format(
        sorted(set(offenders))
    )


def test_ui_update_marshals_to_session_loop():
    """Loop marshaling 2026-09-14: a background _ui_update posts to the loop.

    Raw-thread page.update() is silently dropped by flet 0.86 (the
    stuck-spinner symptom), so _ui_update must schedule the locked update
    via call_soon_threadsafe instead of updating inline.
    """
    from text_c3po.app import _ui_update

    posted = []

    class FakeLoop:
        def is_running(self):
            return True

        def call_soon_threadsafe(self, cb, *args):
            posted.append((cb, args))

    class FakePage:
        def __init__(self):
            self.session = type(
                "S", (), {"connection": type("C", (), {"loop": FakeLoop()})()}
            )()
            self.updated = 0

        def update(self):
            self.updated += 1

    page = FakePage()
    # Call from a real worker thread, as the translate/file/live workers do:
    # raw-thread page.update() is what flet 0.86 silently drops.
    t = threading.Thread(target=_ui_update, args=(page,))
    t.start()
    t.join(timeout=30)
    assert not t.is_alive()
    assert page.updated == 0  # not inline: must go through the loop
    assert len(posted) == 1
    cb, args = posted[0]
    cb(*args)  # loop thread runs it
    assert page.updated == 1


def test_ui_update_falls_back_without_loop():
    """No session loop (headless fakes): _ui_update updates inline, locked."""

    from text_c3po.app import _ui_update

    class FakePage:
        def __init__(self):
            self.updated = 0

        def update(self):
            self.updated += 1

    page = FakePage()
    _ui_update(page)
    assert page.updated == 1


def test_session_loop_chain_pinned_to_installed_flet():
    """The F3 fix reads page.session.connection.loop: pin the first link.

    If a Flet upgrade renames the chain, _session_loop returns None and
    _ui_update warns (next test) instead of silently dropping renders.
    """
    import flet as ft

    assert hasattr(ft.Page, "session")


def test_ui_update_warns_on_loop_fallback_with_session(caplog):
    """A real-looking page without a usable loop warns instead of silently dropping."""
    import logging

    from text_c3po.app import _ui_update

    class FakePage:
        def __init__(self):
            self.session = object()  # present but no connection.loop
            self.updated = 0

        def update(self):
            self.updated += 1

    page = FakePage()
    with caplog.at_level(logging.WARNING, logger="text_c3po.app"):
        _ui_update(page)
    assert page.updated == 1
    assert any("loop fallback" in r.message for r in caplog.records)


def test_snackbar_prefers_show_dialog_branch():
    """Production branch: show_dialog receives the SnackBar, overlay untouched."""
    from text_c3po.app import _show_snackbar

    class FakeOverlay(list):
        pass

    class FakePage:
        def __init__(self):
            self.overlay = FakeOverlay()
            self.shown = []
            self.updated = 0

        def show_dialog(self, dialog):
            self.shown.append(dialog)

        def update(self):
            self.updated += 1

    seen = []
    page = FakePage()
    _show_snackbar(page, "Retry me.", lambda: seen.append(True))
    assert len(page.shown) == 1
    assert len(page.overlay) == 0
    assert page.updated >= 1
    page.shown[0].on_action(None)
    assert seen == [True]


def test_snackbar_marshals_to_session_loop():
    """Retry toasts from worker threads present via the loop, like _ui_update."""
    from text_c3po.app import _show_snackbar

    posted = []

    class FakeLoop:
        def is_running(self):
            return True

        def call_soon_threadsafe(self, cb, *args):
            posted.append((cb, args))

    class FakePage:
        def __init__(self):
            self.session = type(
                "S", (), {"connection": type("C", (), {"loop": FakeLoop()})()}
            )()
            self.shown = []
            self.updated = 0

        def show_dialog(self, dialog):
            self.shown.append(dialog)

        def update(self):
            self.updated += 1

    page = FakePage()
    _show_snackbar(page, "Retry me.", lambda: None)
    assert page.shown == [] and page.updated == 0
    assert len(posted) == 1
    posted[0][0](*posted[0][1])
    assert len(page.shown) == 1 and page.updated == 1


def _render_fakes():
    class Fake:
        def __init__(self):
            self.value = ""

    class FakePage:
        def __init__(self):
            self.shown = []
            self.updated = 0

        def show_dialog(self, dialog):
            self.shown.append(dialog)

        def update(self):
            self.updated += 1

    refs = {
        "formal_text": Fake(),
        "informal_text": Fake(),
        "origin_caption": Fake(),
    }
    return refs, FakePage()


def test_render_blank_informal_shows_hint_without_snackbar():
    """F2 ruling: blank informal + good formal renders NA hint, never toasts."""
    from text_c3po.app import _render_translation_result
    from text_c3po.ui.text_view import NO_VARIANT_HINT

    refs, page = _render_fakes()
    _render_translation_result(
        refs,
        page,
        {"formal": "Hallo", "informal": "", "origin_language": "English"},
        lambda: None,
    )
    assert refs["formal_text"].value == "Hallo"
    assert refs["informal_text"].value == NO_VARIANT_HINT
    assert refs["origin_caption"].value == "Detected: English"
    assert page.shown == []


def test_render_blank_formal_triggers_retry_snackbar():
    """Blank primary output is a technical failure: hint plus toast."""
    from text_c3po.app import RETRY_CARD_HINT, _render_translation_result

    refs, page = _render_fakes()
    _render_translation_result(
        refs,
        page,
        {"formal": "", "informal": "Hi", "origin_language": "English"},
        lambda: None,
    )
    assert refs["formal_text"].value == RETRY_CARD_HINT
    assert refs["informal_text"].value == "Hi"
    assert len(page.shown) == 1


def test_render_error_result_toasts():
    """Retryable error: error text shows, caption resets, toast fires."""
    from text_c3po.app import RETRY_CARD_HINT, _render_translation_result
    from text_c3po.ui.text_view import SOURCE_TITLE

    refs, page = _render_fakes()
    _render_translation_result(
        refs, page, {"error": "x", "retryable": True}, lambda: None
    )
    assert refs["formal_text"].value == "x"
    assert refs["informal_text"].value == "x"
    assert refs["origin_caption"].value == SOURCE_TITLE
    assert len(page.shown) == 1


def test_render_nonretryable_error_shows_message_without_toast():
    """Output-ceiling style error: message renders, no retry offered."""
    from text_c3po.app import _render_translation_result

    refs, page = _render_fakes()
    _render_translation_result(
        refs,
        page,
        {"error": "Translation ran too long.", "retryable": False},
        lambda: None,
    )
    assert refs["formal_text"].value == "Translation ran too long."
    assert page.shown == []


def test_render_missing_formal_ref_toasts():
    """A missing primary control is a wiring break: never render nothing silently."""
    from text_c3po.app import WIRING_HINT, _render_translation_result

    refs, page = _render_fakes()
    del refs["formal_text"]
    _render_translation_result(
        refs,
        page,
        {"formal": "Hallo", "informal": "Hi", "origin_language": "English"},
        lambda: None,
    )
    assert len(page.shown) == 1
    assert page.shown[0].content.value == WIRING_HINT


def test_mount_overlay_rejects_services():
    """D7 runtime guard: a Service on the overlay fails fast, not at render."""
    import flet as ft

    from text_c3po.app import _mount_overlay

    class FakeOverlay(list):
        pass

    class FakePage:
        def __init__(self):
            self.overlay = FakeOverlay()

    page = FakePage()
    with pytest.raises(TypeError):
        _mount_overlay(page, ft.FilePicker())
    assert len(page.overlay) == 0
    label = ft.Text("hello")
    _mount_overlay(page, label)
    assert page.overlay == [label]


def test_spill_and_discard_web_pick_roundtrip(tmp_path):
    """Spilled browser audio lands on disk tracked, then unlinks cleanly."""
    import os

    from text_c3po.app import _SPILLED_TEMPS, _discard_spilled, _spill_web_pick

    path, cleanup = _spill_web_pick(b"RIFF-bytes", "clip.m4a")
    assert cleanup is True
    assert path and os.path.isfile(path) and path in _SPILLED_TEMPS
    assert path.endswith(".m4a")
    _discard_spilled(path)
    assert not os.path.exists(path) and path not in _SPILLED_TEMPS
    assert _spill_web_pick(b"", "x.wav") == (None, False)
    assert _spill_web_pick(None, "x.wav") == (None, False)
    _discard_spilled(None)  # never raises


def test_spill_dir_and_sweep(tmp_path):
    """Spills land in the owned dir; startup sweep reaps only ours."""
    import os

    from text_c3po.app import _spill_dir, _spill_web_pick, _sweep_spills

    spill = _spill_dir(str(tmp_path))
    assert spill.endswith("text-c3po-spills")
    assert oct(os.stat(spill).st_mode & 0o777) == "0o700"
    foreign = os.path.join(str(tmp_path), "not-ours.wav")
    open(foreign, "wb").write(b"x")
    path, cleanup = _spill_web_pick(b"RIFF", "clip.m4a", base=str(tmp_path))
    assert cleanup and os.path.dirname(path) == spill
    # Simulate the kill -9 orphan: tracker state lost, file remains.
    from text_c3po.app import _SPILLED_LOCK, _SPILLED_TEMPS

    with _SPILLED_LOCK:
        _SPILLED_TEMPS.discard(path)
    # _sweep_spills takes the shared parent base, like main() relies on.
    assert _sweep_spills(str(tmp_path)) == 1
    assert not os.path.exists(path)
    assert os.path.isfile(foreign)  # neighbor dir untouched
    assert _sweep_spills(os.path.join(str(tmp_path), "nope")) == 0


def test_sweep_skips_live_tracked_spills(tmp_path):
    """Same-process in-flight spills (sibling web tab) survive the sweep."""
    import os

    from text_c3po.app import _discard_spilled, _spill_dir
    from text_c3po.app import _spill_web_pick, _sweep_spills

    spill = _spill_dir(str(tmp_path))
    live, _ = _spill_web_pick(b"live", "live.wav", base=str(tmp_path))
    orphan = os.path.join(spill, "orphan.wav")
    open(orphan, "wb").write(b"orphan")
    try:
        assert _sweep_spills(str(tmp_path)) == 1
        assert os.path.isfile(live)
        assert not os.path.exists(orphan)
    finally:
        _discard_spilled(live)


def test_reap_spilled_clears_tracking():
    """Exit-time reaper drains the tracked set without raising."""
    import os

    from text_c3po.app import _SPILLED_TEMPS, _reap_spilled, _spill_web_pick

    path, _ = _spill_web_pick(b"data", "a.wav")
    assert path in _SPILLED_TEMPS
    _reap_spilled()
    assert not os.path.exists(path) and len(_SPILLED_TEMPS) == 0


def test_snackbar_fallback_warns_on_real_page(caplog):
    """Degraded toast path is loud: warning names the fallback."""
    import logging

    from text_c3po.app import _show_snackbar

    class FakePage:
        def __init__(self):
            self.session = object()
            self.shown = []
            self.updated = 0

        def show_dialog(self, dialog):
            self.shown.append(dialog)

        def update(self):
            self.updated += 1

    page = FakePage()
    with caplog.at_level(logging.WARNING, logger="text_c3po.app"):
        _show_snackbar(page, "Retry me.", lambda: None)
    assert len(page.shown) == 1 and page.updated == 1
    assert any("snackbar" in r.message.lower() for r in caplog.records)


def test_render_missing_informal_ref_toasts_wiring_hint():
    """Informal wiring break with good values: wiring toast, not retry copy."""
    from text_c3po.app import WIRING_HINT, _render_translation_result

    refs, page = _render_fakes()
    del refs["informal_text"]
    _render_translation_result(
        refs,
        page,
        {"formal": "Hallo", "informal": "", "origin_language": "English"},
        lambda: None,
    )
    assert len(page.shown) == 1
    assert page.shown[0].content.value == WIRING_HINT


def test_identity_blank_formal_records_blank():
    """Blank formal on the identity pair is still unsupported (blank kind)."""
    from text_c3po.services.eval_harness import run_matrix

    results = run_matrix(
        models=["m"],
        translate_fn=lambda text, target, model: {"formal": "  "},
        languages=["English"],
    )
    summary = results["m"]
    assert [e["kind"] for e in summary["echoes"]] == ["blank"] * 5


def test_no_overlay_mount_of_file_picker_tripwire():
    """F1 guard: FilePicker is a Service — never mount it on page.overlay.

    AST-scans app.py like the E3-9 render tripwire: re-adding the mount
    restores the red Unknown-control panel on web. Tracks any local name
    bound to a FilePicker() construction (Assign incl. multi-target and
    AnnAssign, not just `file_picker`), any overlay append/extend/insert
    spelling including list-form args, direct `page.overlay = ...`
    rebinding, subscript stores (`page.overlay[0] = ...`, `+=`),
    and receiver aliases transitively (``ov = page.overlay``,
    ``ov2 = ov``). Factory-returned pickers stay out of scope — the
    runtime ``_mount_overlay`` guard (TypeError on Services) covers
    those paths instead.
    """
    import ast
    import os

    from text_c3po.paths import find_project_root

    path = os.path.join(find_project_root(), "src", "text_c3po", "app.py")
    tree = ast.parse(open(path).read())
    picker_names = set()

    def is_picker_call(node):
        if not isinstance(node, ast.Call):
            return False
        func = node.func
        name = getattr(func, "id", None) or getattr(func, "attr", None)
        return name == "FilePicker"

    def bind_picker(target, value):
        if is_picker_call(value) and isinstance(target, ast.Name):
            picker_names.add(target.id)

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                bind_picker(target, node.value)
        elif isinstance(node, ast.AnnAssign):
            bind_picker(node.target, node.value)
    assert picker_names, "no FilePicker() construction found — tripwire blind"
    overlay_aliases = set()
    # Fixpoint: ov2 = ov must resolve regardless of visit order.
    changed = True
    while changed:
        changed = False
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            if isinstance(node.value, ast.Attribute) and node.value.attr == "overlay":
                for target in node.targets:
                    if (
                        isinstance(target, ast.Name)
                        and target.id not in overlay_aliases
                    ):
                        overlay_aliases.add(target.id)
                        changed = True
            elif isinstance(node.value, ast.Name) and node.value.id in overlay_aliases:
                # Transitive alias: ov2 = ov.
                for target in node.targets:
                    if (
                        isinstance(target, ast.Name)
                        and target.id not in overlay_aliases
                    ):
                        overlay_aliases.add(target.id)
                        changed = True

    def arg_is_picker(arg):
        if isinstance(arg, ast.Name) and arg.id in picker_names:
            return True
        if is_picker_call(arg):
            return True
        if isinstance(arg, (ast.List, ast.Tuple)):
            return any(arg_is_picker(elt) for elt in arg.elts)
        return False

    def receiver_is_overlay(func_value) -> bool:
        if isinstance(func_value, ast.Attribute):
            return func_value.attr == "overlay"
        return isinstance(func_value, ast.Name) and func_value.id in overlay_aliases

    offenders = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if (
                node.func.attr in ("append", "extend", "insert")
                and receiver_is_overlay(node.func.value)
                and any(arg_is_picker(arg) for arg in node.args)
            ):
                offenders.append(ast.dump(node))
        elif isinstance(node, ast.AugAssign):
            # page.overlay += [picker]: rebinding-with-append in one step.
            target = node.target
            if isinstance(target, ast.Attribute) and target.attr == "overlay":
                offenders.append(ast.dump(node))
            elif isinstance(target, ast.Name) and target.id in overlay_aliases:
                offenders.append(ast.dump(node))
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Attribute) and target.attr == "overlay":
                    offenders.append(ast.dump(node))
                elif isinstance(target, ast.Subscript):
                    value = target.value
                    if (
                        isinstance(value, ast.Attribute)
                        and value.attr == "overlay"
                        or isinstance(value, ast.Name)
                        and value.id in overlay_aliases
                    ):
                        offenders.append(ast.dump(node))
    assert offenders == []


def test_copy_handler_skips_error_prose_via_flag():
    """Error text blocked by the render-set copyable flag, not just sentinels."""
    import asyncio

    from text_c3po.ui.text_view import _make_copy_handler

    written = []

    class FakeClipboard:
        def set(self, text):
            written.append(text)

    class FakePage:
        clipboard = FakeClipboard()

    class FakeControl:
        page = FakePage()

    class FakeEvent:
        control = FakeControl()

    class FakeBody:
        def __init__(self, value, data=None):
            self.value = value
            self.data = data

    body = FakeBody(
        "Translation ran too long — try a shorter input.",
        {"copyable": False},
    )
    asyncio.run(_make_copy_handler(body)(FakeEvent()))
    assert written == []
    body_ok = FakeBody("Hallo", {"copyable": True})
    asyncio.run(_make_copy_handler(body_ok)(FakeEvent()))
    assert written == ["Hallo"]


def test_snackbar_present_failure_warns(caplog):
    """A raising show_dialog warns instead of vanishing the toast."""
    import logging

    from text_c3po.app import _show_snackbar

    class FakePage:
        def __init__(self):
            self.updated = 0

        def show_dialog(self, dialog):
            raise RuntimeError("dialog system changed")

        def update(self):
            self.updated += 1

    page = FakePage()
    with caplog.at_level(logging.WARNING, logger="text_c3po.app"):
        _show_snackbar(page, "Retry me.", lambda: None)
    assert page.updated == 1
    assert any("present failed" in r.message for r in caplog.records)


def test_normalize_text_public_alias():
    """Integration tripwires import normalize_text; pin the alias."""
    from text_c3po.services.eval_harness import _norm_text, normalize_text

    assert normalize_text is _norm_text
    assert normalize_text("  Good MORNING ") == "good morning"


def test_copy_handler_skips_placeholders():
    """Copy on a hint/NA placeholder must not touch the clipboard."""
    import asyncio

    from text_c3po.ui.text_view import NO_VARIANT_HINT, RETRY_HINT, _make_copy_handler

    written = []

    class FakeClipboard:
        def set(self, text):
            written.append(text)

    class FakePage:
        clipboard = FakeClipboard()

    class FakeControl:
        page = FakePage()

    class FakeEvent:
        control = FakeControl()

    class FakeBody:
        def __init__(self, value):
            self.value = value

    for placeholder in ("", "   ", RETRY_HINT, NO_VARIANT_HINT):
        written.clear()
        asyncio.run(_make_copy_handler(FakeBody(placeholder))(FakeEvent()))
        assert written == []
    asyncio.run(_make_copy_handler(FakeBody("Hallo"))(FakeEvent()))
    assert written == ["Hallo"]


def test_capability_cli_writes_support_section(monkeypatch, tmp_path):
    """--capability pins the support table plus echo/blank detail to file."""
    import text_c3po.services.eval_harness as harness

    monkeypatch.setattr(harness, "check_ollama", lambda: (True, ["m"]))
    monkeypatch.setattr(harness, "list_models", lambda: ["m"])

    def stub(text, target, model):
        if target == "German":
            # A rendered (non-echo) German cell: must satisfy the
            # target-language check or the gate fails on lang, not echo.
            return {"formal": "Das ist ein Test, freundlich und nett."}
        if target == "French":
            return {"formal": ""}
        return {"formal": text}

    research = tmp_path / "cap.md"
    code = harness.main(
        [
            "--models",
            "m",
            "--languages",
            "German,French,Kannada",
            "--capability",
            "--research-path",
            str(research),
        ],
        translate_fn=stub,
    )
    assert code == harness.EXIT_PASS  # echoes still gate-valid
    body = research.read_text()
    # Default runs stamp the wall-clock time so same-day re-runs never
    # share a heading; the capability section trails the gate section.
    assert "capability" in body
    assert body.index("## E4 gate") < body.index("capability")
    assert "ECHO" in body and "BLANK" in body


def test_capability_cli_label_tags_sections(monkeypatch, tmp_path):
    """--label discriminates same-day re-runs in research.md."""
    import text_c3po.services.eval_harness as harness

    monkeypatch.setattr(harness, "check_ollama", lambda: (True, ["m"]))
    monkeypatch.setattr(harness, "list_models", lambda: ["m"])

    def stub(text, target, model):
        return {"formal": "Das ist ein Test, freundlich und nett."}

    research = tmp_path / "lab.md"
    code = harness.main(
        [
            "--models",
            "m",
            "--languages",
            "German",
            "--capability",
            "--label",
            "Rerun demo",
            "--research-path",
            str(research),
        ],
        translate_fn=stub,
    )
    assert code == harness.EXIT_PASS
    body = research.read_text()
    assert "## Rerun demo (" in body
    assert "## Rerun demo — capability (" in body


def test_retry_hint_single_sourced():
    """Every user-facing message string lives once in text_c3po.messages."""
    from text_c3po import app as app_module
    from text_c3po import messages
    from text_c3po.services import asr, session, translation
    from text_c3po.ui import text_view

    assert app_module.RETRY_CARD_HINT is messages.RETRY_HINT
    assert app_module.EMPTY_INPUT_HINT is messages.EMPTY_INPUT_HINT
    assert app_module.WIRING_HINT is messages.WIRING_HINT
    assert app_module.NO_VARIANT_HINT is messages.NO_VARIANT_HINT
    assert app_module.TRUNCATED_TALLY is messages.TRUNCATED_TALLY
    assert app_module.DISCONNECT_SNACKBAR_HINT is messages.DISCONNECT_SNACKBAR_HINT
    assert text_view.RETRY_HINT is messages.RETRY_HINT
    assert text_view.EMPTY_HINT is messages.EMPTY_INPUT_HINT
    assert text_view.NO_VARIANT_HINT is messages.NO_VARIANT_HINT
    assert translation.RETRY_MESSAGE is messages.RETRY_HINT
    assert translation.EMPTY_INPUT_MESSAGE is messages.EMPTY_INPUT_HINT
    assert translation.MISSING_TARGET_MESSAGE is messages.MISSING_TARGET_MESSAGE
    assert translation.MISSING_MODEL_MESSAGE is messages.MISSING_MODEL_MESSAGE
    assert session.RETRY_MESSAGE is messages.RETRY_HINT
    assert asr.RETRY_MESSAGE is messages.RETRY_HINT
    assert asr.NO_SPEECH_MESSAGE is messages.NO_SPEECH_MESSAGE
    assert messages.RETRY_HINT == "Couldn't parse that one. Retry."
    assert messages.EMPTY_INPUT_HINT == "Type or paste something first."
    assert translation.LOOP_MESSAGE is messages.LOOP_MESSAGE
    assert "repetition" in messages.LOOP_MESSAGE
    assert messages.NO_VARIANT_HINT == (
        "No separate informal version for this translation — see Formal."
    )
    assert messages.WIRING_HINT.startswith("Something's off")
    assert messages.TRUNCATED_TALLY.format(5).startswith("Partial · 5 chars")


def test_translate_single_output_ceiling_stops_degenerate_stream():
    """A runaway repetition loop ends in a non-retryable error, not a hang."""
    import text_c3po.services.translation as tr
    from langchain_core.output_parsers import JsonOutputParser

    class FakeChunk:
        content = "x" * 5000
        response_metadata = {"done_reason": "length", "eval_count": 99999}

    class FakeLLM:
        def __init__(self, **kwargs):
            pass

        def stream(self, messages):
            for _ in range(20):
                yield FakeChunk()

    orig = tr.ChatOllama
    tr.ChatOllama = FakeLLM
    try:
        parser = JsonOutputParser(pydantic_object=tr.Translation)
        out = tr._translate_single("Hello", "German", "m", parser)
    finally:
        tr.ChatOllama = orig
    assert out.get("retryable") is False
    assert "shorter input" in out.get("error", "")


def test_translate_single_ceiling_returns_usable_partial():
    """Ceiling trip with a varied formal prefix yields truncated content."""
    import text_c3po.services.translation as tr
    from langchain_core.output_parsers import JsonOutputParser

    class FakeChunk:
        def __init__(self, content):
            self.content = content
            self.response_metadata = {"done_reason": "length"}

    class FakeLLM:
        def __init__(self, **kwargs):
            pass

        def stream(self, messages):
            import hashlib

            yield FakeChunk('{"formal": "Der alte Leuchtturm stand. ')
            # High-entropy per chunk (hash hex is incompressible) so the
            # loop detector stays quiet: total well past the 60000 floor.
            for index in range(1500):
                yield FakeChunk(hashlib.sha256(str(index).encode()).hexdigest() + " ")

    orig = tr.ChatOllama
    tr.ChatOllama = FakeLLM
    try:
        parser = JsonOutputParser(pydantic_object=tr.Translation)
        out = tr._translate_single("Hello", "German", "m", parser)
    finally:
        tr.ChatOllama = orig
    assert out.get("truncated") is True
    assert "error" not in out
    assert out.get("formal", "").startswith("Der alte Leuchtturm")


def test_result_tally_names_partial_state():
    """Status tally: full count, partial notice, or silence on error/blank."""
    from text_c3po.app import _result_tally

    assert _result_tally({"formal": "Hallo"}) == "Translated · 5 chars"
    partial = _result_tally({"formal": "Hallo", "truncated": True})
    assert partial.startswith("Partial · 5 chars") and "shorten" in partial
    assert _result_tally({"error": "x", "retryable": True}) == ""
    assert _result_tally({"formal": "  "}) == ""
    assert _result_tally(None) == ""


def test_render_truncated_result_shows_partial_without_toast():
    """Truncated formal renders as content; status (not toast) tells the story."""
    from text_c3po.app import _render_translation_result
    from text_c3po.messages import TRUNCATED_INFORMAL_HINT

    refs, page = _render_fakes()
    _render_translation_result(
        refs,
        page,
        {
            "formal": "Hallo Welt",
            "informal": "",
            "origin_language": "",
            "truncated": True,
        },
        lambda: None,
    )
    assert refs["formal_text"].value == "Hallo Welt"
    assert refs["informal_text"].value == TRUNCATED_INFORMAL_HINT
    assert page.shown == []


def test_render_error_with_missing_refs_leads_with_error():
    """Wiring break plus service error: actionable error copy wins."""
    from text_c3po.app import _render_translation_result

    refs, page = _render_fakes()
    del refs["formal_text"]
    _render_translation_result(
        refs, page, {"error": "boom", "retryable": True}, lambda: None
    )
    assert len(page.shown) == 1
    assert page.shown[0].content.value == "boom"
    assert page.shown[0].action == "Retry"


def test_render_wiring_break_blanks_stale_cards():
    """Surviving cards are blanked on wiring breaks, error or not."""
    from text_c3po.app import _render_translation_result

    for result in (
        {"formal": "Hallo", "informal": "Hi", "origin_language": "English"},
        {"error": "boom", "retryable": True},
    ):
        refs, page = _render_fakes()
        refs["informal_text"].value = "STALE"
        refs["informal_text"].data = {"copyable": True}
        del refs["formal_text"]
        _render_translation_result(refs, page, result, lambda: None)
        assert refs["informal_text"].value == ""
        assert refs["informal_text"].data == {"copyable": False}


def test_ceiling_partial_cuts_trailing_json_debris():
    """Closed formal plus later-field junk renders the formal only."""
    from text_c3po.services.translation import extract_partial_formal

    raw = '{"formal": "Hallo Welt", "informal": "la la la'
    assert extract_partial_formal(raw) == "Hallo Welt"


def test_ceiling_looped_partial_falls_back_to_error():
    """Repetition-loop junk never ships as copyable truncated content."""
    import text_c3po.services.translation as tr
    from langchain_core.output_parsers import JsonOutputParser

    class FakeChunk:
        def __init__(self, content):
            self.content = content
            self.response_metadata = {"done_reason": "length"}

    class FakeLLM:
        def __init__(self, **kwargs):
            pass

        def stream(self, messages):
            yield FakeChunk('{"formal": "')
            for _ in range(12):
                yield FakeChunk("Hallo Welt. " * 500)

    orig = tr.ChatOllama
    tr.ChatOllama = FakeLLM
    try:
        parser = JsonOutputParser(pydantic_object=tr.Translation)
        out = tr._translate_single("Hello", "German", "m", parser)
    finally:
        tr.ChatOllama = orig
    assert out.get("retryable") is False
    assert "error" in out and "truncated" not in out


def test_looks_looped_relative_to_input():
    """Repetition is judged against the input: chants pass, loops trip."""
    from text_c3po.services.translation import _looks_looped

    looped = "Hallo Welt. " * 500
    chant_in = "na na na " * 200
    chant_out = "na na na " * 300
    assert _looks_looped(looped) is True
    assert _looks_looped(looped, "Der alte Leuchtturm stand am Rand.") is True
    assert _looks_looped(chant_out, chant_in) is False
    assert _looks_looped(chant_out * 10, chant_in) is True
    assert _looks_looped("Short text", "Short text") is False
    german = (
        "Der alte Leuchtturm stand am Rand der Klippe. Die Möwen kreisten "
        "über dem kalten Wasser, und der Wärter stieg die Treppe hinauf. "
        "Am Abend zog ein Sturm auf, und das Dorf feierte am Hafen. " * 4
    )
    assert _looks_looped(german) is False
    assert _looks_looped("") is False
    assert _looks_looped(None) is False


def test_translate_single_full_parse_loop_rejected():
    """A clean-ending loop under the ceiling still errors, non-retryably."""
    import text_c3po.services.translation as tr
    from langchain_core.output_parsers import JsonOutputParser

    class FakeChunk:
        def __init__(self, content):
            self.content = content
            self.response_metadata = {"done_reason": "stop"}

    class FakeLLM:
        def __init__(self, **kwargs):
            pass

        def stream(self, messages):
            yield FakeChunk(
                '{"formal": "'
                + "Hallo Welt. " * 40
                + '", "informal": "Hi", "origin_language": "English"}'
            )

    orig = tr.ChatOllama
    tr.ChatOllama = FakeLLM
    try:
        parser = JsonOutputParser(pydantic_object=tr.Translation)
        out = tr._translate_single("Hello there friend", "German", "m", parser)
    finally:
        tr.ChatOllama = orig
    assert out.get("retryable") is False
    assert "repetition" in out.get("error", "")


def test_translate_single_ceiling_scales_with_input():
    """The ceiling is proportional: long-but-legit output must survive."""
    import hashlib

    import text_c3po.services.translation as tr
    from langchain_core.output_parsers import JsonOutputParser

    class FakeChunk:
        def __init__(self, content):
            self.content = content
            self.response_metadata = {"done_reason": "stop"}

    class FakeLLM:
        def __init__(self, **kwargs):
            pass

        def stream(self, messages):
            yield FakeChunk('{"formal": "')
            # ~75KB of high-entropy prose under the 12x7200=86400
            # ceiling: varied enough to pass the loop check, long enough
            # that a flat 60000 ceiling would have killed it.
            for index in range(1000):
                digest = hashlib.sha256(str(index).encode()).hexdigest()
                yield FakeChunk("Satz {} über den Wärter. ".format(digest))
            yield FakeChunk('", "informal": "y", "origin_language": "z"}')

    orig = tr.ChatOllama
    tr.ChatOllama = FakeLLM
    try:
        parser = JsonOutputParser(pydantic_object=tr.Translation)
        out = tr._translate_single("Hallo " * 1200, "German", "m", parser)
    finally:
        tr.ChatOllama = orig
    assert "error" not in out, out
    assert len(out.get("formal", "")) > 60000


def test_translate_single_unbounded_output():
    """Long translations must not hit the server's default token cap.

    The installed langchain_ollama documents a 128-token server default;
    multi-paragraph output truncated mid-JSON surfaces as a parse error or
    a cut-off formal text. _translate_single must request infinite
    generation (num_predict=-1).
    """
    import text_c3po.services.translation as tr
    from langchain_core.output_parsers import JsonOutputParser

    seen = {}

    class FakeChunk:
        def __init__(self, content, meta=None):
            self.content = content
            self.response_metadata = meta or {}

    payload = '{"formal": "Hallo", "informal": "Hi", "origin_language": "English"}'

    class FakeLLM:
        def __init__(self, **kw):
            seen.update(kw)

        def stream(self, messages):
            return iter([FakeChunk(payload, {"done_reason": "stop", "eval_count": 10})])

    orig = tr.ChatOllama
    tr.ChatOllama = FakeLLM
    try:
        parser = JsonOutputParser(pydantic_object=tr.Translation)
        out = tr._translate_single("Hello", "German", "m", parser)
    finally:
        tr.ChatOllama = orig
    assert seen.get("num_predict") == -1
    assert out.get("formal") == "Hallo"
    assert out.get("informal") == "Hi"


def test_e3_9_ui_update_serializes_concurrent_calls():
    """E3-9 B+: concurrent _ui_update calls never interleave page.update()."""
    import threading

    from text_c3po.app import _ui_update

    violations = []
    state = {"active": False, "count": 0}
    guard = threading.Lock()

    class StrictPage:
        def update(self):
            with guard:
                if state["active"]:
                    violations.append(True)
                    return
                state["active"] = True
            try:
                state["count"] += 1
            finally:
                with guard:
                    state["active"] = False

    page = StrictPage()
    errors = []

    def hammer():
        try:
            for _ in range(50):
                _ui_update(page)
        except Exception as exc:  # never raises by contract
            errors.append(exc)

    threads = [threading.Thread(target=hammer) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not [t for t in threads if t.is_alive()]
    assert errors == []
    assert violations == []
    assert state["count"] == 8 * 50


# Story 4-9 (D8): file logging with rotation and per-module diagnostics.


def test_default_log_path_override(monkeypatch, tmp_path):
    from text_c3po.app import _default_log_path

    monkeypatch.setenv("TEXT_C3PO_LOG", str(tmp_path / "custom.log"))
    assert _default_log_path() == str(tmp_path / "custom.log")
    monkeypatch.delenv("TEXT_C3PO_LOG", raising=False)
    assert _default_log_path().endswith("Library/Logs/text-c3po/text-c3po.log")


def test_make_file_handler_writes_and_rotates(tmp_path):
    import logging

    from text_c3po.app import _make_file_handler

    handler = _make_file_handler(str(tmp_path / "sub" / "t.log"))
    assert handler is not None
    try:
        handler.emit(
            logging.LogRecord("x", logging.INFO, __file__, 1, "hello-%d", (7,), None)
        )
        handler.flush()
        assert "hello-7" in (tmp_path / "sub" / "t.log").read_text()
    finally:
        try:
            handler.close()
        except Exception:
            pass


def test_make_file_handler_unwritable_returns_none(tmp_path):
    from text_c3po.app import _make_file_handler

    blocker = tmp_path / "file"
    blocker.write_text("not a dir")
    assert _make_file_handler(str(blocker / "t.log")) is None


def test_raising_handler_never_breaks_pipeline(monkeypatch):
    import logging

    from text_c3po.runtimes.audio_devices import list_devices
    from text_c3po.runtimes.whisper_client import transcribe_wav
    from text_c3po.services.asr import transcribe_file

    class RaisingHandler(logging.Handler):
        def emit(self, record):
            raise RuntimeError("broken handler")

    root = logging.getLogger()
    saved_handlers = root.handlers[:]
    saved_raise = logging.raiseExceptions
    logging.raiseExceptions = False
    root.addHandler(RaisingHandler())
    try:
        assert (
            list_devices(run_fn=lambda argv: (_ for _ in ()).throw(OSError("x"))) == []
        )

        def down(req):
            raise ConnectionRefusedError("down")

        out = transcribe_wav(b"\x01\x02", urlopen_fn=down)
        assert out.get("error") and out.get("retryable") is True

        out = transcribe_file(
            "/tmp/does-not-exist-4-9.wav",
            "German",
            "m",
            decode_fn=lambda p: (_ for _ in ()).throw(OSError("nope")),
        )
        assert out.get("error") and out.get("retryable") is True
    finally:
        root.handlers = saved_handlers
        logging.raiseExceptions = saved_raise


def test_translate_payload_gated_from_log(monkeypatch, caplog):
    import logging

    import text_c3po.services.translation as tr
    from langchain_core.output_parsers import JsonOutputParser

    marker = "ZZZGARBAGEPAYLOADZZZ"

    class FakeChunk:
        content = marker
        response_metadata = {"done_reason": "stop"}

    class FakeLLM:
        def __init__(self, **kwargs):
            pass

        def stream(self, messages):
            yield FakeChunk()

    orig = tr.ChatOllama
    tr.ChatOllama = FakeLLM
    try:
        parser = JsonOutputParser(pydantic_object=tr.Translation)
        monkeypatch.delenv("TEXT_C3PO_DEBUG_PAYLOADS", raising=False)
        with caplog.at_level(logging.ERROR, logger="text_c3po.services.translation"):
            out = tr._translate_single("Hello", "German", "m", parser)
        assert out.get("error")
        assert not any(marker in r.message for r in caplog.records)
        assert any("done_reason" in r.message for r in caplog.records)

        caplog.clear()
        monkeypatch.setenv("TEXT_C3PO_DEBUG_PAYLOADS", "1")
        with caplog.at_level(logging.ERROR, logger="text_c3po.services.translation"):
            out = tr._translate_single("Hello", "German", "m", parser)
        assert out.get("error")
        assert any(marker in r.message for r in caplog.records)
    finally:
        tr.ChatOllama = orig
