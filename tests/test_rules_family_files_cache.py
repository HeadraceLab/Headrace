"""The scan cache is unchanged by the family files (design 0.3, sections 2.5 and 6), and its safety is the design's
test 8 for a family file (step D2 of rules per language): adding, editing or deleting a family file changes the
results of that family's files in the next run and of no other file"""
import yaml

from headrace import Headrace

GO = "package b\n\nfunc F() int {\n\treturn 1\n}\n"


def _root(path):
    path.mkdir(parents=True, exist_ok=True)
    (path / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (path / "b.go").write_text(GO, encoding="utf-8")
    (path / ".headrace").mkdir(exist_ok=True)
    (path / ".headrace" / "rules.yaml").write_text("size: {max_function_lines: 40}\n", encoding="utf-8")
    return path


def _results(root, go_rules) -> dict:
    family_file = root / ".headrace" / "rules.go.yaml"
    if go_rules is None:
        family_file.unlink(missing_ok=True)
    else:
        family_file.write_text(yaml.safe_dump(go_rules, sort_keys=False), encoding="utf-8")
    guard = Headrace(str(root), language="python,go", baseline=False)
    guard.scan_project()  # the scan and its caches under .headrace/cache
    return {rel: sorted((v.type, v.severity, v.message, v.line or 0) for v in guard.check_file(rel).violations)
            for rel in ("a.py", "b.go")}


def test_a_family_file_added_edited_or_deleted_changes_that_family_s_files_and_no_other(tmp_path):
    """One working directory whose scan cache is kept from run to run, each run against a fresh copy with the same
    rules files"""
    root = _root(tmp_path / "kept")
    steps = [None, {"size": {"max_file_lines": 2}}, {"size": {"max_file_lines": 3}, "naming": {"functions": "snake_case"}},
             None]
    before = None
    for number, go_rules in enumerate(steps):
        kept = _results(root, go_rules)
        fresh = _root(tmp_path / f"fresh{number}")
        assert kept == _results(fresh, go_rules)
        if before is not None:
            assert kept["a.py"] == before["a.py"]
            assert kept["b.go"] != before["b.go"]
        before = kept
    assert (root / ".headrace" / "cache").is_dir()


def test_no_family_file_enters_the_key_of_a_cached_entry(tmp_path):
    root = _root(tmp_path)

    def key():
        return Headrace(str(root), language="python,go", baseline=False)._scanner._entry_key()

    base = key()
    (root / ".headrace" / "rules.go.yaml").write_text("size: {max_file_lines: 2}\nduplication: {enabled: false}\n",
                                                    encoding="utf-8")
    assert key() == base
    (root / ".headrace" / "rules.go.yaml").unlink()
    assert key() == base
