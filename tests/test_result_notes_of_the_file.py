"""The one judge of whose a record is (design K6, section 2.2, "The one judge" and "Where the judge lives", and its test 8;
the lead's ruling of its section 8, points 6 to 9): result_notes.of_the_file. A record belongs to the entry of file F
when its file is F (both project-relative, compared as the product normalizes them); a record with no file, or another
file's, is not F's own. A note with a record is judged by its record, a note of the loader is no file's own, every
other note is the file's own: nothing is judged by the road a note came by. The judge reads and stores nothing, and
changes no result."""
import sys

import pytest

from headrace.budgets import over_budget_words
from headrace.checkers.path_globs import normalize_name  # the product's form of a name it judged (K2 line 2)
from headrace.result_notes import Cut, of_the_file
from headrace.visible import visible

IMPORTS = ("dependency", "dependency_cycle")
TREE = Cut(cause="budget", rule="rust use trees", words=over_budget_words("rust use trees", at=3),
           consequence="it records no import, as a statement longer than that limit does", checks=IMPORTS,
           file="src/lib.rs", at=3, limit=20000)
MANIFEST = Cut(cause="not_read", rule="cargo_manifest", words="cannot read Cargo.toml: not a regular file",
               consequence="its crates are not used to resolve Rust imports", checks=IMPORTS, source="Cargo.toml")
OTHER = Cut(cause="budget", rule="rust use trees", words=over_budget_words("rust use trees", at=7),
            consequence="it records no import, as a statement longer than that limit does", checks=IMPORTS,
            file="src/m1.rs", at=7, limit=20000)
OWN_NOTE = "function length for Rust (functions in macro invocations are not measured)"
LOADER = "unknown top-level key 'forbiden_packages' in .headrace/rules.yaml has no effect"
NOTES = (visible(TREE.note()), visible(MANIFEST.note()), OWN_NOTE, visible(OTHER.note()), LOADER)


def _judged(file, notes=NOTES, records=(TREE, MANIFEST, OTHER), loader=(LOADER,)):
    return of_the_file(file, notes, records, loader, normalize=normalize_name)


def test_a_record_of_the_file_is_its_own_with_its_line():
    own = _judged("src/lib.rs")
    assert own.records == (TREE,)
    assert own.notes == (visible(TREE.note()), OWN_NOTE)
    assert own.others == 2


def test_a_record_of_another_file_or_of_none_is_not_the_file_s_own():
    """The twin of the test above: the file whose reading made no cut owns no record and no line of one"""
    own = _judged("src/other.rs")
    assert own.records == ()
    assert own.notes == (OWN_NOTE,)
    assert own.others == 3


def test_a_record_with_no_file_belongs_to_no_entry():
    assert MANIFEST.file == "" and _judged("").records == ()


def test_the_paths_are_compared_as_the_product_normalizes_them():
    assert _judged("./src//lib.rs").records == (TREE,)
    moved = TREE._replace(file="./src/lib.rs")
    assert of_the_file("src/lib.rs", (visible(moved.note()),), (moved,), normalize=normalize_name).records == (
        moved,)


@pytest.mark.skipif(sys.platform == "win32", reason="a backslash is a separator on Windows")
def test_a_name_with_a_backslash_is_another_file_s_name():
    """C07-6, K2 line 2: on macOS and Linux src/a\\b.rs is a file of its own, never src/a/b.rs; the judge compares
    names as the product forms them (checkers.path_globs.normalize_name), as the layouts ask it"""
    from headrace import core_result_json
    from types import SimpleNamespace
    tree = TREE._replace(file="src/a/b.rs")
    source = SimpleNamespace(file="src/a\\b.rs", skipped_checks=[visible(tree.note())], skips=[tree])
    own = core_result_json._own(SimpleNamespace(source=source))
    assert own.records == () and own.others == 1 and own.notes == ()
    twin = SimpleNamespace(file="src/a/b.rs", skipped_checks=[visible(tree.note())], skips=[tree])
    assert core_result_json._own(SimpleNamespace(source=twin)).records == (tree,)


def test_a_line_that_is_also_an_own_record_s_stays():
    twin = OTHER._replace(file="src/lib.rs")
    shared = OTHER._replace(words=twin.words, consequence=twin.consequence, source="src/lib.rs", file="")
    assert visible(shared.note()) == visible(twin.note())
    own = of_the_file("src/lib.rs", (visible(twin.note()),), (twin, shared), normalize=normalize_name)
    assert own.notes == (visible(twin.note()),) and own.records == (twin,) and own.others == 1


def test_a_record_s_line_is_compared_as_skipped_checks_writes_it():
    """A note leaves the collector as visible writes it (notes_in_hand): the judge finds a record's line in that form"""
    odd = OTHER._replace(words="cannot read src/a\tb.rs: not a regular file", cause="not_read", file="", source="x")
    assert visible(odd.note()) != odd.note()
    own = of_the_file("src/lib.rs", (visible(odd.note()), OWN_NOTE), (odd,), normalize=normalize_name)
    assert own.notes == (OWN_NOTE,) and own.records == () and own.others == 1


def test_without_the_loader_s_notes_a_note_with_no_record_is_the_file_s_own():
    """What the MCP answers ask today: the notes of the settings not read stay in every entry until the designer
    answers question 1 of the file sent to him on 2026-12-22 (design K6, step 2b)"""
    own = of_the_file("src/other.rs", NOTES, (TREE, MANIFEST, OTHER), normalize=normalize_name)
    assert own.notes == (OWN_NOTE, LOADER)


def test_the_judge_changes_nothing_it_is_given():
    notes, records = list(NOTES), [TREE, MANIFEST, OTHER]
    first = of_the_file("src/lib.rs", notes, records, (LOADER,), normalize=normalize_name)
    assert notes == list(NOTES) and records == [TREE, MANIFEST, OTHER]
    assert of_the_file("src/lib.rs", notes, records, (LOADER,), normalize=normalize_name) == first


# ---------- test 8 of design K6: three roads, one answer, and no output moves ----------

_TREE_TEXT = "::".join(f"segment_{i:03d}" for i in range(18)) + "::{" + ", ".join(f"leaf{i}" for i in range(150)) + "}"
RULES = "forbiden_packages: [os]\nsizee: 1\n"


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A Rust project with a Cargo.toml that is a directory (a manifest refused and kept with the map: file ""), a use
    tree past its budget in src/lib.rs (the file's own content: file src/lib.rs), and two unknown keys of the rules"""
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / "Cargo.toml").mkdir()
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "lib.rs").write_text(f"pub fn f() {{}}\n\nuse {_TREE_TEXT};\n", encoding="utf-8")
    (root / "src" / "other.rs").write_text("pub fn g() {}\n", encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def _directory_road(root, monkeypatch):
    """The results of a directory's check, inside its road: the MCP tool check_project's, as its layout is handed them"""
    from headrace import Headrace
    from headrace.tools import get_all_tools, project_tools
    handed = {}
    real = project_tools.answer

    def keep(layout, source, **arguments):
        handed.update({result.file: result for result in arguments["context"]["files"]})
        return real(layout, source, **arguments)
    monkeypatch.setattr(project_tools, "answer", keep)
    guard = Headrace(str(root), language="rust")
    tool = next(tool for tool in get_all_tools() if tool.get_name() == "check_project")
    tool.execute_tool(guard, {"detail": "full"})
    return guard, handed


def _api_road(root, monkeypatch):
    """The results of the API's check_file, each call its own road"""
    from headrace import Headrace
    guard = Headrace(str(root), language="rust")
    return guard, {rel: guard.check_file(rel) for rel in ("src/lib.rs", "src/other.rs")}


def _held_road(root, monkeypatch):
    """Outside a check, the guard holds the scan's map first; the checks then use the map it holds"""
    from headrace import Headrace
    guard = Headrace(str(root), language="rust")
    guard.project_map  # noqa: B018 (the map built and held outside a check)
    return guard, {rel: guard.check_file(rel) for rel in ("src/lib.rs", "src/other.rs")}


@pytest.mark.parametrize("road", [_directory_road, _api_road, _held_road], ids=["directory", "api", "held-map"])
def test_three_roads_give_one_judgement(project, monkeypatch, road):
    guard, results = road(project, monkeypatch)
    loader = tuple(guard._checker.config_manager.not_read_notes)
    assert len([note for note in loader if "forbiden_packages" in note or "sizee" in note]) == 2, loader
    for rel in ("src/lib.rs", "src/other.rs"):
        result = results[rel]
        notes, records = list(result.skipped_checks), list(result.skips)
        own = of_the_file(result.file, result.skipped_checks, result.skips, loader, normalize=normalize_name)
        refused = [record for record in records if record.cause == "not_read"]
        assert refused and all(record.file == "" for record in refused), records  # the manifest, kept with the map
        assert not set(refused) & set(own.records)
        trees = [record for record in records if record.rule == "rust use trees"]
        assert [record.file for record in trees] == ["src/lib.rs"], records  # the map's record reaches every file
        assert [record.rule for record in own.records] == (["rust use trees"] if rel == "src/lib.rs" else []), rel
        assert all(note in notes for note in loader) and not set(loader) & set(own.notes), (rel, notes)
        # own plus the others is the result's whole skipped_checks and skips
        others = {visible(record.note()) for record in records if record not in own.records}
        assert set(own.notes) | others | set(loader) == set(notes), rel
        assert len(own.records) + own.others == len(records), rel
        # and the result is as it was: the judge changes no output
        assert list(result.skipped_checks) == notes and list(result.skips) == records
