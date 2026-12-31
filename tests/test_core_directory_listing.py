"""The listing of directory mode below both front ends (core_directory_listing, stream dir-move of 2026-11-29): the
files check <dir> and report <dir> check under a directory, returned with the directories that cannot be read and
nothing printed; cli_commands re-exports the names it moved, as the very same objects."""
from headrace.core_directory_listing import _code_files_under, _listing_index, directory_listing
from headrace.guard import Headrace


def _write(root, rel, text="x = 1\n"):
    path = root.joinpath(*rel.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_the_listing_is_the_code_files_of_the_project_s_rules(tmp_path, capsys):
    for rel in ("src/a.py", "src/b.py", "src/app.min.js", "docs/readme.md", "node_modules/x/y.py", "gen/z.py"):
        _write(tmp_path, rel)
    _write(tmp_path, ".headrace/rules.yaml", "scope: ['src/**']\n")
    guard = Headrace(str(tmp_path))
    assert directory_listing(guard, tmp_path, tmp_path) == (["src/a.py", "src/b.py"], [])
    assert directory_listing(guard, tmp_path, tmp_path / "src") == (["src/a.py", "src/b.py"], [])
    assert capsys.readouterr() == ("", "")


def test_the_listing_reads_a_directory_the_gitignore_files_ignore_with_the_hard_coded_rules_only(tmp_path):
    _write(tmp_path, ".gitignore", "generated/\n")
    _write(tmp_path, "generated/out.py")
    _write(tmp_path, "src/a.py")
    guard = Headrace(str(tmp_path))
    assert _listing_index(guard, tmp_path, tmp_path) is guard.gitignore_index
    assert _listing_index(guard, tmp_path, tmp_path / "generated") is None
    assert directory_listing(guard, tmp_path, tmp_path) == (["src/a.py"], [])
    assert directory_listing(guard, tmp_path, tmp_path / "generated") == (["generated/out.py"], [])
    assert _code_files_under(tmp_path, tmp_path, "python", gitignore=None)[0] == ["generated/out.py", "src/a.py"]


def test_cli_commands_re_exports_the_listing_as_the_same_objects():
    from headrace import cli_commands, core_directory_listing
    for name in ("_code_files_under", "_listing_index", "_is_checked_file", "directory_listing"):
        assert getattr(cli_commands, name) is getattr(core_directory_listing, name), name
