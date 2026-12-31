"""Ruling L7 of step D1 of rules per language: one sentence of the MCP instructions names the families that have rules
of their own (languages). The fitting (headrace.mcp_fitting, 2026-12-06) adds it after the weights where the text with
it still fits, else its shorter form (the designer's answer G1: the sentence, the pointer, nothing), and before every
longer list: the lists start at the length main gave them, so the sentence never costs an entry main sent."""
import pytest

from headrace import Headrace, mcp_sections, mcp_server
from headrace.languages import language_family
from headrace.mcp_sections import LANGUAGES_POINTER, languages_sentence
from _instructions_fitting import assert_fitted, instructions, sent
from test_mcp_instructions_weights import PATH_120, project

FAMILIES = "languages:\n  js:\n    naming: {files: kebab-case}\n  go:\n    size: {max_file_lines: 80}\n"
SENTENCE = languages_sentence({"languages": {"js": {}, "go": {}}})


@pytest.fixture(autouse=True)
def _width_120(monkeypatch):
    """The shown path at the width the budget counts every path at (AZ13-5): the lengths measured are the budget's"""
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: PATH_120)


def _with_families(root):
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8") + FAMILIES, encoding="utf-8")
    return root


def _form(text: str) -> str:
    """The form of the families' sentence a text sends: the sentence, its shorter form, or neither"""
    forms = [form for form in (SENTENCE, LANGUAGES_POINTER) if form in text.splitlines()]
    assert len(forms) <= 1, text
    return forms[0] if forms else ""


def test_the_sentence_names_the_families_in_the_order_of_the_languages():
    assert languages_sentence({"languages": {"js": {}, "go": {}}}) == (
        "Rules per language (languages) apply to the files of js = JavaScript + TypeScript and go, laid over "
        "the rest of the rules.")
    assert languages_sentence({}) == ""


@pytest.mark.parametrize("several", [False, True], ids=["python", "python-go-js"])
@pytest.mark.parametrize("roots", [False, True], ids=["env", "roots"])
@pytest.mark.parametrize("extras", [False, True], ids=["plain", "exemptions-overrides"])
@pytest.mark.parametrize("layers", [1, 4, 8, 9, 12])
def test_the_sentence_is_sent_in_its_longest_form_that_fits_and_costs_no_entry_main_sent(tmp_path, layers, extras,
                                                                                        roots, several):
    """Test 10 of the design, as the designer's answer G1 words it and the fitting builds it: never above 1,500
    characters, one of three forms (the sentence, the pointer, nothing), a longer form never left out where it fits
    beside what is sent, and no list shorter than main sent it (sent: tests/_instructions_fitting.py); also in a
    project of several languages (step D3)"""
    root = project(tmp_path / "p", layers, extras)
    if several:
        for rel, text in (("svc/go.mod", "module x\n"), ("svc/main.go", "package main\n\nfunc main() {}\n"),
                          ("web/package.json", "{}\n"), ("web/app.js", "function run() { return 1; }\n")):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        assert len({language_family(name) for name in Headrace(str(root)).languages}) >= 2
    guard, text = sent(_with_families(root), roots)
    assert _form(text) in (SENTENCE, LANGUAGES_POINTER, "")


def test_the_three_forms_occur_as_the_room_shrinks(tmp_path, monkeypatch):
    """The budget swept down over one project: the sentence, then its pointer, then neither, each held as every text
    of the fitting is (assert_fitted). Lower down, other pieces give way and the forms come round again, at budgets
    that move with the path's width (at 40 the sweep ends on the pointer), so the order of the first three is held,
    not the form at the sweep's last budget. The sweep starts at 1,800 since 2026-12-12: with every value quoted and
    the path at 80 the sentence gives way at 1,730 (swept from 2,400 down on b440690d: the sentence to 1,740, its
    pointer from 1,730, neither from 1,680), so a start at 1,700 began on the pointer; the test fails if any of the
    three forms stops occurring"""
    guard, seen = Headrace(str(_with_families(project(tmp_path / "p", 4, True)))), []
    for budget in range(1800, 900, -10):
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
        text = instructions(guard)
        assert_fitted(guard, False, text)
        seen.append(_form(text))
    changes = [form for at, form in enumerate(seen) if at == 0 or form != seen[at - 1]]
    assert set(seen) == {SENTENCE, LANGUAGES_POINTER, ""} and changes[:3] == [SENTENCE, LANGUAGES_POINTER, ""]


def test_a_project_without_family_rules_has_no_sentence(tmp_path):
    guard, text = sent(project(tmp_path / "p", 2))
    assert _form(text) == "" and "languages" not in text


def test_a_nine_layer_project_lists_its_layers_as_without_the_sentence(tmp_path):
    """The lists start at the length main gave them, whatever piece is sent after: the nine layers are listed as in
    the same project without family rules"""
    def layers(root):
        return [line for line in sent(root)[1].splitlines() if line.startswith("Layers: ")]
    without = layers(project(tmp_path / "without" / ("p" * 170), 9))
    assert layers(_with_families(project(tmp_path / "with" / ("p" * 170), 9))) == without and len(without) == 1


def test_the_forms_of_the_family_sentence_and_where_they_stand():
    """The designer's answer G1: the sentence or its pointer is a line of its own before the workflow; the pointer
    names where the agent finds the family information"""
    config, lines = {"languages": {"js": {}, "go": {}}}, ["x" * 100, "workflow"]

    def placed(form):
        return mcp_sections.with_pieces(lines, config, [], [], False, form, None, ())
    assert placed(0) == ["x" * 100, SENTENCE, "workflow"]
    assert placed(1) == ["x" * 100, LANGUAGES_POINTER, "workflow"]
    assert placed(None) == lines
    assert mcp_sections.with_pieces(lines, {}, [], [], False, 0, None, ()) == lines
    # the check of round 3, finding 5: it names what a tool answer carries, a checked file's thresholds.sources
    assert len(LANGUAGES_POINTER) < len(SENTENCE) and "thresholds.sources" in LANGUAGES_POINTER
    assert "by_family" not in LANGUAGES_POINTER
