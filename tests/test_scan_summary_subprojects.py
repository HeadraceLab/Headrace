"""The sub-projects in the summary of scan_project (claim fr-35 of 2026-11-20): the summary listed every sub-project,
19,783 characters for the 131 Composer packages of one repository, the one unbounded part of a result meant to be a
few KB. It now lists the first SUMMARY_MAX_SUBPROJECTS of each language, and when it leaves some out, gives the total
per language and says how to get them all; detail "full" lists every one, and a project with few sub-projects sees
the summary it saw before.
"""
from pathlib import Path

from headrace import Headrace
from headrace.tools import get_all_tools

MORE = ("the first 20 sub-projects of each language are listed, 26 in all (php 26); call scan_project with detail "
        "\"full\" to get them all")


def _project(root: Path, packages: int) -> Path:
    files = {"composer.json": '{"name": "root/app"}\n', "src/a.php": "<?php\nfunction a() {}\n"}
    for number in range(1, packages + 1):
        files[f"pkgs/p{number:02d}/composer.json"] = f'{{"name": "x/p{number:02d}"}}\n'
        files[f"pkgs/p{number:02d}/src/f.php"] = f"<?php\nfunction f{number}() {{}}\n"
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _scan(root: Path, **arguments) -> dict:
    tool = next(t for t in get_all_tools() if t.get_name() == "scan_project")
    return tool.execute_tool(Headrace(str(root), language="php"), arguments)


def test_the_summary_lists_the_first_ones_and_the_total(tmp_path):
    from headrace.tools import scan_tools
    subprojects = _scan(_project(tmp_path, 25))["subprojects"]
    assert getattr(scan_tools, "SUMMARY_MAX_SUBPROJECTS", None) == 20
    roots = subprojects["roots"]["php"]
    assert [entry["root"] for entry in roots] == ["."] + [f"pkgs/p{number:02d}" for number in range(1, 20)]
    assert subprojects["total"] == {"php": 26}
    assert subprojects["more"] == MORE


def test_the_full_result_lists_every_one(tmp_path):
    subprojects = _scan(_project(tmp_path, 25), detail="full")["subprojects"]
    assert len(subprojects["roots"]["php"]) == 26
    assert "total" not in subprojects and "more" not in subprojects


def test_a_project_with_few_sub_projects_keeps_its_summary(tmp_path):
    root = _project(tmp_path, 19)
    assert _scan(root)["subprojects"] == _scan(root, detail="full")["subprojects"]


def test_the_documents_say_so():
    root = Path(__file__).resolve().parent.parent
    for name in ("docs/GUIDE.md", "docs/API.md"):
        text = (root / name).read_text(encoding="utf-8")
        assert ("`subprojects` (the first 20 sub-projects of each language; when there are more, `total` gives their "
                "number per language and `more` says how to get them all)") in text, name
