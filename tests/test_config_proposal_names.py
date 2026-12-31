"""The test-file names proposal of headrace init and generate_rules (stream init-names; design-init-proposals.md
the model and its section on several families, H11 to H13; the refresh's L2, L6, L11; the lead's rulings N1 to N7 of 2026-11-30 and the
ruling of 2026-12-01 on the pairing): tests 1, 3, 4 and 6 of the brief's "Tests to write first" (test 2, a file a list would lose, went with
repair 1 of test-file-salvage: no Python layout loses one now; the property is held where a list does lose, by
tests/test_patterns_append.py::test_a2_a_shared_append_keeps_the_lookup_no_list_can_say). Each test names the
mutant it kills."""
import json
import re
import shutil

import pytest
import yaml

from headrace import Headrace
from proposal_projects import make_names_project, write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_trial import run



def _rules(root) -> dict:
    return yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))


def _text(root) -> str:
    """The rules file with the lines of an indented comment joined, as a person reads the comment"""
    return re.sub(r"(?m)^(  # .*)\n  # ", r"\1 ", re.sub(r"(?m)^(  # .*)\n  # ", r"\1 ", (
        root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")))


def _findings(monkeypatch, capsys, root) -> dict:
    """path -> the sorted (type, severity, message) of the check of root; a test-file finding without its message,
    which names test_presence.patterns once a list is written (the check's own wording, checkers/coverage_rules.py)"""
    _, out = run(monkeypatch, capsys, "check", str(root), "--format", "json")
    found: dict = {}
    for item in json.loads(out)["violations"]:
        message = "" if item["type"] == "test_presence" else item["message"]
        found.setdefault(item["file"], []).append((item["type"], item["severity"], message))
    return {path: sorted(items) for path, items in found.items()}


def _pair(tmp_path, family, parts, monkeypatch, capsys):
    """(the project init wrote with its proposals, its console, the one written with --no-proposals)"""
    w = make_names_project(tmp_path / "w", family, parts)
    n = make_names_project(tmp_path / "n", family, parts)
    code, out = run(monkeypatch, capsys, "init", str(w))
    assert code == 0
    assert run(monkeypatch, capsys, "init", str(n), "--no-proposals")[0] == 0
    return w, out, n


def _names_item(root) -> dict:
    found = [item for item in Headrace(str(root)).generate_rules().get("proposals", [])
             if item["proposal"] == "test_file_names"]
    return found[0] if found else {}


def _test_presence(findings: dict) -> dict:
    return {path: [item for item in items if item[0] == "test_presence"] for path, items in findings.items()}


def _without_test_presence(findings: dict) -> dict:
    return {path: [item for item in items if item[0] != "test_presence"] for path, items in findings.items()}


def test_a_python_convention_is_proposed_said_and_counted(tmp_path, monkeypatch, capsys):
    """Test 1, with the stream append (answer 4.2): the candidates alone, added to the default names. Mutants: the
    default names written into the list; the count not what the first check loses; no comment"""
    w, out, n = _pair(tmp_path, "python", ("gain", "gain_2", "finding"), monkeypatch, capsys)
    patterns = _rules(w)["test_presence"]["patterns"]
    assert patterns == {"append": ["test_{stem}_*.py", "test_*_{stem}.py"]}
    assert ("test_presence:\n  # Proposed by headrace init from this project: 2 more source files have a test file "
            "under these names; the names are added to the default test-file names.\n  patterns:") in _text(w)
    assert "replaces the default test-file names" not in _text(w)
    assert ("note: proposed test_presence.patterns for the Python files: 2 more source files have a test file under "
            "these names, and the names are added to the default test-file names (test_{stem}_*.py, "
            "test_*_{stem}.py)") in out
    assert "review the layers and the proposal in" in out or "review the proposal in" in out
    item = _names_item(n)
    assert (item["key"], item["files"], item["findings"], item["entries"], item["family"]) == (
        "test_presence.patterns", 2, 2, patterns["append"], "python")
    under_n, under_w = _findings(monkeypatch, capsys, n), _findings(monkeypatch, capsys, w)
    lost = {path for path, items in _test_presence(under_n).items() if items} - {
        path for path, items in _test_presence(under_w).items() if items}
    assert lost == {"shop/orders.py", "shop/billing.py"}
    assert _test_presence(under_w).get("shop/views.py")
    assert _without_test_presence(under_n) == _without_test_presence(under_w)


@pytest.mark.parametrize("family", ["python", "php"])
def test_the_threshold_counts_true_gains_only(family, tmp_path, monkeypatch, capsys):
    """Test 3 with the designer's reply 12, Q2: a test file belongs to the longest stem that names it, in the check
    itself, so a gain through a longer stem's test file is no gain. One gain fewer than the threshold (none: the only
    candidate match is a longer stem's test file) writes nothing; one gain writes the list, its count the finding the
    first check loses, and the longer stem's file keeps its finding there too. Mutants: the check's ownership left out
    (init then counts and writes the false gain); the threshold raised"""
    w, out, _ = _pair(tmp_path / "a", family, ("claimed",), monkeypatch, capsys)
    assert "test_presence" not in _rules(w) and "test_presence.patterns" not in out
    w, out, n = _pair(tmp_path / "b", family, ("claimed", "gain"), monkeypatch, capsys)
    assert _rules(w)["test_presence"]["patterns"]
    item = _names_item(n)
    assert item["files"] == item["findings"] == 1
    assert "longer name" not in _text(w)
    under_n, under_w = _findings(monkeypatch, capsys, n), _findings(monkeypatch, capsys, w)
    assert sum(bool(items) for items in _test_presence(under_n).values()) - sum(
        bool(items) for items in _test_presence(under_w).values()) == 1


def test_a_js_convention_and_js_files_beside_python(tmp_path, monkeypatch, capsys):
    """Test 4, with the stream append: the default names of every family the list reaches are kept by the built-in
    lookup, so a .ts file's .test.js test and the JS files beside Python keep theirs. Mutant: the default names written
    into the list"""
    w, _, n = _pair(tmp_path / "js", "js", ("gain", "gain_2", "finding"), monkeypatch, capsys)
    assert _rules(w)["test_presence"]["patterns"] == {"append": ["{stem}-test.{ext}", "{stem}.*.spec.{ext}"]}
    assert _names_item(n)["files"] == 2
    mixed = tmp_path / "mixed"
    for root in (mixed / "w", mixed / "n"):
        make_names_project(root, "python", ("gain",))
        write(root, "web/app.ts", "export const a = 1;\n")
        write(root, "web/app.test.js", "test('a', () => {});\n")
        write(root, "web/menu.js", "export const m = 1;\n")
    assert run(monkeypatch, capsys, "init", str(mixed / "w"))[0] == 0
    assert run(monkeypatch, capsys, "init", str(mixed / "n"), "--no-proposals")[0] == 0
    assert _rules(mixed / "w")["test_presence"]["patterns"] == {"append": ["test_{stem}_*.py"]}
    under_n, under_w = _findings(monkeypatch, capsys, mixed / "n"), _findings(monkeypatch, capsys, mixed / "w")
    assert {path: items for path, items in under_n.items() if path.startswith("web/")} == {
        path: items for path, items in under_w.items() if path.startswith("web/")}
    assert under_w.get("web/menu.js")


GO_MOD = {"go.mod": "module example.com/shop\n\ngo 1.22\n"}
NOT_BUILT = {
    "go": {**GO_MOD, "store/store.go": "package store\n", "store/store_extra_test.go": "package store\n"},
    "jvm": {"pom.xml": "<project></project>\n", "src/main/java/shop/Core.java": "package shop;\nclass Core {}\n",
            "src/test/java/shop/CoreExtraTest.java": "package shop;\nclass CoreExtraTest {}\n"},
    "kotlin": {"build.gradle.kts": "\n", "src/main/kotlin/shop/Core.kt": "package shop\nclass Core\n",
               "src/test/kotlin/shop/CoreExtraTest.kt": "package shop\nclass CoreExtraTest\n"},
    "csharp": {"Shop.sln": "\n", "src/Shop/Shop.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>\n',
               "src/Shop/Core.cs": "namespace Shop;\npublic class Core {}\n",
               "tests/Shop.Tests/Shop.Tests.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>\n',
               "tests/Shop.Tests/CoreExtraTests.cs": "namespace Shop;\npublic class CoreExtraTests {}\n"},
    "swift": {"Package.swift": "// swift-tools-version:5.9\nimport PackageDescription\n",
              "Sources/Shop/Core.swift": "public struct Core {}\n",
              "Tests/ShopTests/CoreExtraTests.swift": "struct CoreExtraTests {}\n"},
}


@pytest.mark.parametrize("family", sorted(NOT_BUILT))
def test_no_names_for_the_families_a_list_cannot_stand_for(family, tmp_path, monkeypatch, capsys):
    """Test 6 (ruling 6, answer 4.2). Mutant: a family outside Python, JS/TS and PHP proposed for"""
    for rel, text in NOT_BUILT[family].items():
        write(tmp_path, rel, text)
    assert _names_item(tmp_path) == {}
    assert run(monkeypatch, capsys, "init", str(tmp_path))[0] == 0
    assert "test_presence" not in _rules(tmp_path)


def test_no_names_for_python_files_beside_a_go_primary(tmp_path, monkeypatch, capsys):
    """Test 6 (L6). Mutant: the Python files beside another primary given a list"""
    for rel, text in {**GO_MOD, "store/store.go": "package store\n", "store/store_test.go": "package store\n",
                      "api/api.go": "package api\n", "api/api_test.go": "package api\n"}.items():
        write(tmp_path, rel, text)
    for rel, text in {"tools/orders.py": "X = 1\n", "tools/tests/test_orders_create.py": "X = 1\n"}.items():
        write(tmp_path, rel, text)
    assert _names_item(tmp_path) == {}
    assert run(monkeypatch, capsys, "init", str(tmp_path))[0] == 0
    assert "test_presence" not in _rules(tmp_path)
    shutil.rmtree(tmp_path / ".headrace")


MIXED = {
    # the review's pyB: every Python file has its default test; web/util.js has none, and tests/test_util.py is a
    # Python default name for its stem
    "a Python default test with a JS file's stem": {
        "pyproject.toml": "[project]\nname = 'shop'\n", "pkg/alpha.py": "X = 1\n", "pkg/util.py": "X = 1\n",
        "tests/test_alpha.py": "X = 1\n", "tests/test_util.py": "X = 1\n", "web/util.js": "export const u = 1;\n"},
    # a Python convention to propose, beside a JS file whose stem a Python default test also carries
    "a Python gain beside it": {
        "pyproject.toml": "[project]\nname = 'shop'\n", "shop/orders.py": "X = 1\n",
        "tests/test_orders_create.py": "X = 1\n", "shop/util.py": "X = 1\n", "tests/test_util.py": "X = 1\n",
        "web/util.js": "export const u = 1;\n"},
    # the only candidate that gains a Python file also gains a JS file of the same stem
    "a candidate's gain across the families": {
        "pyproject.toml": "[project]\nname = 'shop'\n", "shop/orders.py": "X = 1\n",
        "tests/test_orders_create.py": "X = 1\n", "web/orders.js": "export const o = 1;\n"},
}


@pytest.mark.parametrize("shape", sorted(MIXED))
def test_a_test_of_one_family_never_counts_for_a_file_of_another(shape, tmp_path, monkeypatch, capsys):
    """Test 4 with a stem shared across the families (the review's H1; H12 and the design's "so nothing changes for
    them"): a shared list is written only when its default names give every file of every family it reaches the
    findings of no list, and a candidate counts only for files of its own family. Mutants: the candidates' gains
    measured against no list; a candidate kept on a gain in another family's file"""
    for label in ("w", "n"):
        for rel, text in MIXED[shape].items():
            write(tmp_path / label, rel, text)
    w, n = tmp_path / "w", tmp_path / "n"
    code, out = run(monkeypatch, capsys, "init", str(w))
    assert run(monkeypatch, capsys, "init", str(n), "--no-proposals")[0] == 0
    if shape == "a Python gain beside it":  # the append form writes no default name a JS file could take (append)
        assert code == 0 and _rules(w)["test_presence"]["patterns"] == {"append": ["test_{stem}_*.py"]}
        assert _names_item(n)["files"] == 1
    else:
        assert code == 0 and "test_presence.patterns" not in out
        assert "test_presence" not in _rules(w) and _names_item(n) == {}
    under_w = _findings(monkeypatch, capsys, w)
    assert _test_presence(under_w).get("web/" + ("orders.js" if "candidate" in shape else "util.js"))


def test_l4_a_candidate_that_loses_a_file_is_not_written():
    """The designer's threshold "at least one true gain, none loses" (reply 12 Q2) in _proposal_for itself, fed a
    measure that reports a loss (the review's L4: under append no project can reach it, config_proposal_names says why)"""
    from headrace.config_proposal_names import THRESHOLD, _proposal_for

    class _Losing:
        def __init__(self, losses):
            self.losses = losses

        def gains_and_losses(self, rules, families):
            return {f"pkg/m{index}.py" for index in range(THRESHOLD)}, set(self.losses), None

        def family_of(self, rel):
            return "python"

    assert _proposal_for(_Losing(["pkg/old.py"]), {}, "python", True) is None
    assert _proposal_for(_Losing([]), {}, "python", True) is not None
