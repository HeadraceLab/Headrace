"""Packaging and version consistency checks.

Metadata comes only from pyproject.toml; the version is defined once, in headrace/_version.py (re-exported as
headrace.__version__), and the CLI, the MCP serverInfo, the CHANGELOG and the GUIDE must all agree with it.
The build tests copy the git-tracked files to a temporary directory and then call the setuptools PEP 517
backend, which keeps the working tree clean and also catches files that were never committed.
"""
import email
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

import pytest

import _changelog

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - 3.10 uses tomli
    tomllib = pytest.importorskip("tomli")

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "headrace"
PYPROJECT = ROOT / "pyproject.toml"
PEP440 = re.compile(r"^\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?(?:\.post\d+)?(?:\.dev\d+)?$")
EXPECTED_SCRIPTS = {
    "headrace": "headrace.cli:main",
    "headrace-mcp": "headrace.mcp_server:main",
}
# The public repository; every address of the metadata begins with it
REPOSITORY = "https://github.com/HeadraceLab/Headrace"
# The supported Python versions, oldest first: requires-python, the classifiers and the test matrix follow this list
SUPPORTED_PYTHONS = ["3.10", "3.11", "3.12", "3.13", "3.14", "3.15"]


def _pyproject():
    assert PYPROJECT.is_file(), "missing pyproject.toml"
    with open(PYPROJECT, "rb") as f:
        return tomllib.load(f)


def _version():
    import headrace
    return headrace.__version__


def test_single_metadata_source():
    assert not (ROOT / "setup.py").exists(), "metadata lives only in pyproject.toml; remove setup.py"
    assert not (ROOT / "setup.cfg").exists(), "metadata lives only in pyproject.toml; no setup.cfg"


def test_build_system_supports_spdx_license():
    build = _pyproject()["build-system"]
    assert build["build-backend"] == "setuptools.build_meta"
    req = " ".join(build["requires"])
    m = re.search(r"setuptools>=(\d+)", req)
    assert m and int(m.group(1)) >= 77, "an SPDX license expression needs setuptools>=77"


def test_project_metadata():
    project = _pyproject()["project"]
    assert project["name"] == "headrace"
    assert project["license"] == "Apache-2.0"
    assert set(project["license-files"]) >= {"LICENSE", "NOTICE"}
    assert project["requires-python"] == f">={SUPPORTED_PYTHONS[0]}"
    assert project["readme"] == "README.md"
    assert "version" in project["dynamic"] and "version" not in project
    deps = [d.replace(" ", "").lower() for d in project["dependencies"]]
    assert any(d.startswith("pyyaml") for d in deps)
    classifiers = project.get("classifiers", [])
    assert not [c for c in classifiers if c.startswith("License ::")], \
        "with an SPDX license, License classifiers must not be used (PEP 639)"
    listed = [c.rsplit(" :: ", 1)[1] for c in classifiers if re.fullmatch(r"Programming Language :: Python :: 3\.\d+", c)]
    assert listed == SUPPORTED_PYTHONS, f"the version classifiers should list exactly {SUPPORTED_PYTHONS}: {listed}"


def _project_urls():
    """The links of the package's metadata; the documents are those of this version's tag"""
    tagged = f"{REPOSITORY}/blob/v{_version()}"
    return {
        "Homepage": REPOSITORY,
        "Documentation": f"{tagged}/README.md",
        "Changelog": f"{tagged}/docs/CHANGELOG.md",
        "Repository": REPOSITORY,
        "Issues": f"{REPOSITORY}/issues",
    }


def test_project_urls():
    urls = _pyproject()["project"].get("urls")
    assert urls == _project_urls()
    assert all(url.startswith(REPOSITORY) for url in urls.values())


def test_console_scripts():
    assert _pyproject()["project"]["scripts"] == EXPECTED_SCRIPTS


def test_test_extra_declares_tooling():
    extras = _pyproject()["project"]["optional-dependencies"]
    test = " ".join(extras["test"]).lower()
    assert "pytest" in test
    assert "tomli" in test and "python_version" in test, "3.10 needs tomli to read pyproject"
    assert "setuptools>=77" in test, "the build tests need setuptools>=77"


def test_tree_sitter_extra():
    extra = " ".join(_pyproject()["project"]["optional-dependencies"]["tree-sitter"]).lower()
    assert "tree-sitter>=0.25,<0.27" in extra
    for pack in ("javascript", "typescript", "php", "c-sharp", "swift>=0.7.4,<0.7.5", "kotlin>=1.1.0,<1.1.1",
                 "cpp>=0.23.4,<0.24"):
        assert f"tree-sitter-{pack}" in extra


def test_version_attr_is_single_source():
    dynamic = _pyproject()["tool"]["setuptools"]["dynamic"]["version"]
    assert dynamic == {"attr": "headrace._version.__version__"}
    assert PEP440.match(_version()), f"the version does not follow PEP 440: {_version()}"


VERSION_LITERAL = re.compile(r"""["'][^"']*\b\d+\.\d+\.\d+\b[^"']*["']""")


@pytest.mark.parametrize("module", ["cli.py", "mcp_server.py"])
def test_no_hardcoded_version_strings(module):
    text = (SRC / module).read_text(encoding="utf-8")
    hits = [line.strip() for line in text.splitlines() if VERSION_LITERAL.search(line)]
    assert not hits, f"{module} must not hard-code the version; use __version__:\n" + "\n".join(hits)


def test_cli_version_matches():
    from headrace.cli import create_parser
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(SystemExit) as exc:
        create_parser().parse_args(["--version"])
    assert exc.value.code == 0
    assert buf.getvalue().strip() == f"headrace {_version()}"


def test_mcp_server_info_version_matches(capsys):
    from headrace.mcp_server import handle_request
    handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                    "params": {"protocolVersion": "2024-11-05"}}, None, {})
    data = json.loads(capsys.readouterr().out.strip())
    assert data["result"]["serverInfo"] == {"name": "headrace", "version": _version()}


def test_changelog_top_entry_matches_version():
    """The newest version entry matches __version__; an [Unreleased] section above it (Keep a Changelog) collects the
    changes made since"""
    text = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = re.findall(r"^## \[([^\]]+)\]", text, re.MULTILINE)
    versions = [entry for entry in entries if entry != "Unreleased"]
    assert versions, "the CHANGELOG has no version entry"
    assert versions[0] == _version()
    assert entries.count("Unreleased") <= 1 and entries.index(versions[0]) <= 1


def _versions_named(text):
    """The versions x.y.z that a text gives, but for one that directly follows the word git, which is a version of git"""
    return set(re.findall(r"(?<!(?<![\w-])git )\bv?(\d+\.\d+\.\d+)\b", text))


@pytest.mark.parametrize("doc", ["README.md", "docs/GUIDE.md"])
def test_readme_versions_match(doc):
    found = _versions_named((ROOT / doc).read_text(encoding="utf-8"))
    assert found <= {_version()}, f"versions in {doc} do not match __version__: {sorted(found)}"


@pytest.mark.parametrize("text, named", [
    ("headrace 9.8.7", {"9.8.7"}),
    ("headrace v9.8.7, tested with git 2.20.1 and newer", {"9.8.7"}),
    ("git 2.20.1 runs headrace 9.8.7", {"9.8.7"}),
    ("git and headrace 9.8.7", {"9.8.7"}),
    ("headrace-git 9.8.7", {"9.8.7"}),
    ("legit 9.8.7", {"9.8.7"}),
    ("headrace (from git) 9.8.7", {"9.8.7"}),
    ("tested with git 2.20.1 and newer", set()),
])
def test_a_version_of_git_is_none_of_headrace_and_every_other_is(text, named):
    assert _versions_named(text) == named


def test_the_version_of_headrace_passes_beside_one_of_git():
    assert _versions_named(f"headrace {_version()}, tested with git 2.20.1 and newer") == {_version()}


def _tracked_files():
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others",
                              "--exclude-standard"], capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git working tree")
    return [p for p in out.decode("utf-8").split("\0") if p and (ROOT / p).is_file()]


def _copy_tracked(tree: Path) -> Path:
    for rel in _tracked_files():
        dest = tree / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, dest)
    return tree


def _run_backend(hook: str, out_dir: Path, cwd: Path) -> Path:
    """Call the setuptools PEP 517 hook (build_wheel / build_sdist) in cwd and return the path of the artifact."""
    code = f"import sys; from setuptools import build_meta as b; print(b.{hook}(sys.argv[1]))"
    proc = subprocess.run([sys.executable, "-c", code, str(out_dir)], cwd=str(cwd),
                          capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, f"{hook} failed:\n{proc.stdout}\n{proc.stderr}"
    return out_dir / proc.stdout.strip().splitlines()[-1]


@pytest.fixture(scope="module")
def built_wheel(tmp_path_factory):
    pytest.importorskip("setuptools", minversion="77")
    tree = _copy_tracked(tmp_path_factory.mktemp("src_tree"))
    return _run_backend("build_wheel", tmp_path_factory.mktemp("wheel"), tree)


def _dist_info(names):
    roots = {n.split("/")[0] for n in names if n.split("/")[0].endswith(".dist-info")}
    assert len(roots) == 1
    return roots.pop()


def test_wheel_contains_every_package_module(built_wheel):
    with zipfile.ZipFile(built_wheel) as zf:
        names = set(zf.namelist())
    expected = {"headrace/" + p.relative_to(SRC).as_posix() for p in SRC.rglob("*.py")}
    missing = expected - names
    assert not missing, f"modules missing from the wheel: {sorted(missing)}"


def test_wheel_ships_the_type_marker(built_wheel):
    """G-18: the package carries py.typed (PEP 561), so a type checker reads the package's own annotations; the
    wheel's RECORD lists it"""
    with zipfile.ZipFile(built_wheel) as zf:
        names = set(zf.namelist())
        record = zf.read(f"{_dist_info(names)}/RECORD").decode("utf-8")
    assert "headrace/py.typed" in names
    assert any(line.startswith("headrace/py.typed,") for line in record.splitlines())


def test_wheel_has_no_tests_or_bytecode(built_wheel):
    with zipfile.ZipFile(built_wheel) as zf:
        names = zf.namelist()
    bad = [n for n in names if n.startswith(("tests/", "examples/")) or n.endswith((".pyc", ".pyo"))
           or "__pycache__" in n]
    assert not bad, f"the wheel should not contain: {bad}"
    top = {n.split("/")[0] for n in names}
    assert top == {"headrace", _dist_info(names)}, f"the wheel's top level should hold only the package and dist-info: {top}"


def test_wheel_metadata(built_wheel):
    with zipfile.ZipFile(built_wheel) as zf:
        names = zf.namelist()
        info = _dist_info(names)
        meta = email.message_from_bytes(zf.read(f"{info}/METADATA"))
        raw = zf.read(f"{info}/METADATA").decode("utf-8").replace("\r\n", "\n")
        entry_points = zf.read(f"{info}/entry_points.txt").decode("utf-8")
    assert meta["Name"] == "headrace"
    assert meta["Author-email"] == "Headrace AB <info@headrace.ai>"
    assert sorted(meta.get_all("Project-URL") or []) == sorted(f"{name}, {url}" for name, url in _project_urls().items())
    assert meta["Description-Content-Type"] == "text/markdown"
    page = (ROOT / "README.md").read_text(encoding="utf-8")
    assert raw.partition("\n\n")[2].strip() == page.strip(), "the description is not README.md"
    assert meta["Version"] == _version()
    assert meta["License-Expression"] == "Apache-2.0"
    assert meta["Requires-Python"] == f">={SUPPORTED_PYTHONS[0]}"
    assert any(r.lower().startswith("pyyaml") for r in meta.get_all("Requires-Dist") or [])
    for lic in ("LICENSE", "NOTICE"):
        assert f"{info}/licenses/{lic}" in names, f"the wheel does not carry {lic}"
    for script, target in EXPECTED_SCRIPTS.items():
        assert re.search(rf"^{re.escape(script)}\s*=\s*{re.escape(target)}$", entry_points, re.MULTILINE)


# ---------- Building release packages: the sdist first, then the wheel from the sdist ----------

def _testing_section(title):
    text = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1) if m else None


def test_testing_doc_describes_release_build():
    section = _testing_section("Building release packages")
    assert section, "docs/TESTING.md has no \"Building release packages\" section"
    assert "uv build" in section
    assert "unzip" in section and "dist-info" in section, "the top-level contents of the wheel should be checked after the build"


def test_wheel_from_sdist_leaves_out_stale_build_dir(tmp_path):
    """With stale build/lib leftovers in the source tree, building along sdist -> wheel leaves only the package and
    dist-info at the top level of the wheel."""
    pytest.importorskip("setuptools", minversion="77")
    tree = _copy_tracked(tmp_path / "tree")
    stale = tree / "build" / "lib" / "stale_pkg"
    stale.mkdir(parents=True)
    (stale / "__init__.py").write_text("STALE = True\n", encoding="utf-8")

    (tmp_path / "sdist").mkdir()
    sdist = _run_backend("build_sdist", tmp_path / "sdist", tree)
    unpacked = tmp_path / "unpacked"
    with tarfile.open(sdist) as tf:
        members = tf.getnames()
        if hasattr(tarfile, "data_filter"):
            tf.extractall(unpacked, filter="data")
        else:  # pragma: no cover - older patch releases without extraction filters
            tf.extractall(unpacked)
    assert not [n for n in members if "/build/" in n or "stale_pkg" in n], "the sdist should not carry build/ leftovers"
    (project,) = [p for p in unpacked.iterdir() if p.is_dir()]

    (tmp_path / "wheel").mkdir()
    wheel = _run_backend("build_wheel", tmp_path / "wheel", project)
    with zipfile.ZipFile(wheel) as zf:
        names = zf.namelist()
    top = {n.split("/")[0] for n in names}
    assert top == {"headrace", _dist_info(names)}, f"the wheel's top level should hold only the package and dist-info: {top}"


def test_sdist_carries_the_hook_definition_and_the_license_files(tmp_path):
    """The source distribution carries the hook definition for the pre-commit framework at its root (ruling H1.3 of
    2026-11-21), beside LICENSE and NOTICE, which come through license-files"""
    pytest.importorskip("setuptools", minversion="77")
    tree = _copy_tracked(tmp_path / "tree")
    (tmp_path / "sdist").mkdir()
    sdist = _run_backend("build_sdist", tmp_path / "sdist", tree)
    with tarfile.open(sdist) as tf:
        names = {name.split("/", 1)[1] for name in tf.getnames() if "/" in name}
    assert {".pre-commit-hooks.yaml", "LICENSE", "NOTICE"} <= names, sorted(names)


# ---------- Release version (decided 2026-10-30: the first release is 0.1.0; the previously planned 1.1 becomes 0.1.1;
# decided 2026-11-17: what main holds after 0.1.1 is 0.1.2; decided 2026-12-08: what main holds after 0.1.2 is 0.1.3;
# decided 2026-12-30: none of these was published, and the first public release is 0.1.0, with all that they hold)
# ----------

RELEASE_VERSION = "0.1.0"
# The first published version: every later version has its own CHANGELOG section above this one
FIRST_RELEASE = "0.1.0"
# The versions tagged before it and never published, newest first: the first release's section holds their entries, each
# under a line that names the internal version (tests/_changelog.py reads such a part as "internal <version>")
INTERNAL_VERSIONS = ["0.1.3", "0.1.2", "0.1.1", "0.1.0"]


def test_release_version_is_0_1_0():
    assert _version() == RELEASE_VERSION


# The date of each released version's tag (`git tag -l --format='%(refname:short) %(creatordate:short)'`)
RELEASE_DATES = {"0.1.0": "2026-12-31"}


def test_each_released_version_of_the_changelog_carries_the_date_of_its_tag():
    """Keep a Changelog: every release has a number and a date; [Unreleased] alone has neither"""
    text = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = re.findall(r"^## \[[^\]]+\].*$", text, re.MULTILINE)
    assert headings == ["## [Unreleased]", *(f"## [{version}] - {date}" for version, date in RELEASE_DATES.items())]


def test_the_first_release_is_the_oldest_section_and_holds_the_internal_versions():
    """No section stands below the first public release's; the versions tagged before it stand inside it, newest first,
    and its first paragraph says that they were not published"""
    assert _changelog.releases()[-1] == FIRST_RELEASE
    assert _changelog.internal_versions() == INTERNAL_VERSIONS
    text = _changelog.text()
    assert text.index(f"\n## [{FIRST_RELEASE}]") < text.index("\n**Internal version ")
    first = _changelog.section(FIRST_RELEASE).split("\n\n", 2)[1]
    assert first.startswith("The first public release.") and "were never published" in first, first


def test_public_docs_name_current_version():
    """The GUIDE version line and the opening of API.md both name the current version (the first CHANGELOG entry
    has its own test)."""
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert f"- Version: {_version()}" in readme
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    assert f"This document lists the public Python API of Headrace {_version()}" in api


def test_readme_version_line_is_the_version_alone():
    """At a tagged version the GUIDE version line holds the version and nothing else: what the document describes
    is what that version holds. (While main ran ahead of 0.1.1 the line also said which languages the tag covered.)"""
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    lines = [line for line in readme.splitlines() if line.startswith("- Version:")]
    assert lines == [f"- Version: {RELEASE_VERSION}"], lines


def test_changelog_current_section_holds_the_entries_made_since_the_version_before():
    """The entries that collected under [Unreleased] since the version before are the section of the current version,
    with what it deprecates under Deprecated; the [Unreleased] heading stays above it for what comes next (Keep a
    Changelog). Those of the internal versions follow, each under its own version's line."""
    assert _changelog.versions()[:2] == ["Unreleased", RELEASE_VERSION], _changelog.versions()
    for name, entries in {
            RELEASE_VERSION: ("- **A project can state where Python starts and which names are installed**",),
            "internal 0.1.3": ("- Methods per class for JavaScript/TypeScript,",
                               "- docs/COMPATIBILITY.md, the compatibility policy:", "- The MCP tool `check_project`"),
    }.items():
        current = _changelog.section(name)
        for heading in ("### Added", "### Changed", "### Fixed", "### Deprecated"):
            assert f"\n{heading}\n" in current, (name, heading)
        for entry in entries:
            assert f"\n{entry}" in current, (name, entry)


def _python_floor():
    """The oldest supported Python version, from requires-python in pyproject.toml (for example "3.10")."""
    m = re.fullmatch(r">=(3\.\d+)", _pyproject()["project"]["requires-python"])
    assert m, "requires-python should be a plain lower bound such as >=3.10"
    return m.group(1)


def _minor(version):
    return int(version.split(".")[1])


def test_changelog_python_support_matches_requires_python():
    """What the current CHANGELOG section says about Python support agrees with requires-python: it states the
    floor ("requires Python 3.N or later", naming no other version), and a removal that an internal version planned
    for a later one is listed under that one's "Removed" heading, for a version below the floor."""
    floor = _python_floor()
    current = _changelog.section(_version())
    claims = re.findall(r"requires Python (3\.\d+) or later", current)
    assert claims, f"the {_version()} section of the CHANGELOG does not state which Python versions it requires"
    assert set(claims) == {floor}, f"the {_version()} section names {sorted(set(claims))}, requires-python says >={floor}"
    internal = [f"internal {version}" for version in _changelog.internal_versions()]
    planned = [(old, target) for name in internal
               for old, target in re.findall(r"Support for (3\.\d+) is planned to be dropped in (\d+\.\d+\.\d+)",
                                             _changelog.section(name))]
    assert planned, "the internal versions no longer hold the planned Python removal; update this test"
    for old, target in planned:
        assert f"internal {target}" in internal, f"the planned removal of Python {old} names {target}, which has no part"
        assert _minor(old) < _minor(floor), f"Python {old} was to be dropped in {target}, yet requires-python is >={floor}"
        assert f"Support for Python {old}" in _changelog.subsection(f"internal {target}", "Removed"), \
            f"the part of {target} should list \"Support for Python {old}\" under ### Removed"


@pytest.mark.parametrize("doc, pattern", [
    ("docs/GUIDE.md", r"^- Runtime: Python (3\.\d+) or later"),
    ("docs/GUIDE.md", r"Requires Python (3\.\d+) or later"),
    ("docs/CONTRIBUTING.md", r"^Python (3\.\d+) or later is required"),
    ("docs/CONTRIBUTING.md", r"Code must run on Python (3\.\d+)\b"),
], ids=["readme-runtime", "readme-requires", "contributing-required", "contributing-code"])
def test_docs_state_the_requires_python_floor(doc, pattern):
    text = (ROOT / doc).read_text(encoding="utf-8")
    m = re.search(pattern, text, re.MULTILINE)
    assert m, f"{doc} has no sentence matching {pattern}"
    assert m.group(1) == _python_floor(), f"{doc} says {m.group(1)}, requires-python says >={_python_floor()}"


def test_test_matrix_covers_the_supported_versions():
    """scripts/test-matrix.sh runs exactly the supported versions, its Linux containers run the oldest and the
    newest of them, and the commands in docs/TESTING.md install and name the same versions."""
    script = (ROOT / "scripts" / "test-matrix.sh").read_text(encoding="utf-8")
    m = re.search(r"^VERSIONS=\(([^)]*)\)", script, re.MULTILINE)
    assert m and re.findall(r'"([^"]+)"', m.group(1)) == SUPPORTED_PYTHONS, m and m.group(1)
    m = re.search(r'^if \[\[ \$WITH_LINUX == 1 \]\]; then run_lanes\+=\("linux([\d.]+)" "linux([\d.]+)"\); fi$', script,
                  re.MULTILINE)  # the list of a run's lanes, in one place since the stream gate-statement
    assert m and list(m.groups()) == [SUPPORTED_PYTHONS[0], SUPPORTED_PYTHONS[-1]], m and m.groups()
    testing = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
    m = re.search(r"^uv python install ([\d. ]+?)\s+#", testing, re.MULTILINE)
    assert m and m.group(1).split() == SUPPORTED_PYTHONS, m and m.group(1)
    m = re.search(r"^scripts/test-matrix\.sh\s+# Python ([\d., ]+)$", testing, re.MULTILINE)
    assert m and re.findall(r"3\.\d+", m.group(1)) == SUPPORTED_PYTHONS, m and m.group(1)
    for container in (SUPPORTED_PYTHONS[0], SUPPORTED_PYTHONS[-1]):
        assert f"python:{container}-slim" in testing and f"linux{container}" in testing, container


def test_the_compatibility_policy_starts_with_the_first_public_release():
    """docs/COMPATIBILITY.md names the first public release by its number, and says of no version that it is still to
    come"""
    text = (ROOT / "docs" / "COMPATIBILITY.md").read_text(encoding="utf-8")
    status = text.split("\n## Status\n", 1)[1].split("\n## ", 1)[0]
    assert f"Headrace {FIRST_RELEASE} is the first public release, and this policy starts with it." in status
    assert "has not been released" not in text and "no version has been published" not in text
