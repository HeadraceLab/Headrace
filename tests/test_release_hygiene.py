"""Release hygiene checks.

The open-source repository must not carry private internal terms, copyright notices that conflict with
Apache-2.0, machine paths, unsafe deserialization or generated artifacts, and the license files must be
complete. The scan covers git-tracked files plus new files that are not ignored.

The private term list is not kept in this repository: set the environment variable HEADRACE_PRIVATE_TERMS to
the internal list file (one regex per line, case-insensitive, lines starting with # are comments). Without it
the related checks are skipped; the internal release gate must set it.

Commit messages and author and committer details are published with the repository too, so git commit
metadata is checked as well (see the end of this file).
"""
import ast
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "headrace"
PRIVATE_TERMS_ENV = "HEADRACE_PRIVATE_TERMS"

RIGHTS_RESERVED = [
    # CJK fixture: CJK copyright notices must not appear in release files
    re.compile("保留所有" + "权利"),
    re.compile("all rights " + "reserved", re.IGNORECASE),
]
MACHINE_PATHS = [
    re.compile(r"/Users/[A-Za-z]"),
    re.compile(r"/home/[A-Za-z]"),
    # the drive letter must be upper case, so that "a:\n ... \n" in source code is not taken for a path
    re.compile(r"(?<![\w])[A-Z]:(?:\\{1,2}|/)[\w .()-]+(?:\\{1,2}|/)"),
]
# The license texts contain general legal wording and are left out of the private term check.
LICENSE_FILES = {"LICENSE", "NOTICE"}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".whl", ".gz", ".zip", ".pdf"}


def _git_output(args, purpose):
    """Run git at the repository root and return its standard output (bytes). Skip the check when git is not
    available or this is not a git working tree."""
    try:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        # With the private term list set this is the release gate, which must not skip quietly for lack of git
        # (for example when git is missing in a container)
        if os.environ.get(PRIVATE_TERMS_ENV):
            pytest.fail(f"the release gate needs git to {purpose}, but git is not available or this is not a git "
                        f"working tree: {type(e).__name__}")
        pytest.skip("not a git working tree; skipping the repository hygiene checks")


def _repo_files():
    out = _git_output(["ls-files", "-z", "--cached", "--others", "--exclude-standard"], "list the repository files")
    files = []
    for rel in sorted(set(p for p in out.decode("utf-8").split("\0") if p)):
        path = ROOT / rel
        if path.is_file():
            files.append(rel)
    return files


def _text_files():
    for rel in _repo_files():
        if Path(rel).suffix.lower() in BINARY_SUFFIXES:
            continue
        try:
            yield rel, (ROOT / rel).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue


def _hits(patterns, skip=()):
    hits = []
    for rel, text in _text_files():
        if rel in skip:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for pat in patterns:
                if pat.search(line):
                    hits.append(f"{rel}:{lineno}: {line.strip()[:120]}")
                    break
    return hits


def _private_terms():
    path = os.environ.get(PRIVATE_TERMS_ENV)
    if not path:
        pytest.skip(f"{PRIVATE_TERMS_ENV} is not set; skipping the private term check (the internal release gate must set it)")
    terms_file = Path(path).expanduser()
    assert terms_file.is_file(), f"the file {PRIVATE_TERMS_ENV} points to does not exist: {terms_file}"
    if terms_file.resolve().is_relative_to(ROOT.resolve()):
        pytest.fail("the private term list must not be kept inside the open-source repository")
    patterns = []
    for line in terms_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            patterns.append(re.compile(line, re.IGNORECASE))
    assert patterns, "the private term list is empty"
    return patterns


def test_no_private_terms():
    hits = _hits(_private_terms(), skip=LICENSE_FILES)
    assert not hits, "private terms in the open-source repository:\n" + "\n".join(hits)


def test_no_rights_reserved_claims():
    hits = _hits(RIGHTS_RESERVED)
    assert not hits, "copyright notices that conflict with Apache-2.0:\n" + "\n".join(hits)


@pytest.mark.parametrize("text,hit", [
    ("F" + ":\\Work\\proj\\x.py", True),  # joined at run time, so that the scan does not flag this file
    ("C" + ":/Us" + "ers/someone/", True),
    ("/Us" + "ers/someone/x", True),
    ("/ho" + "me/dev/x", True),
    ('"def f(a):\\n    if a:\\n        return 2\\n"', False),
    ("https://example.com/a/b", False),
])
def test_machine_path_patterns(text, hit):
    assert any(p.search(text) for p in MACHINE_PATHS) is hit


def test_no_machine_paths():
    hits = _hits(MACHINE_PATHS)
    assert not hits, "machine paths in the repository:\n" + "\n".join(hits)


# A person's initials. In capitals: wherever no capital or digit stands before them and no letter or digit behind
# them (so "from<initials>-reply.md" is found, a name of code that merely begins with the two letters is not). In
# small letters, as the names of old branches wrote them: as a word of their own, or before a digit, a hyphen or an
# underscore. Joined at run time, so that this file does not hold them
INITIALS = "A" + "Z"
INITIALS_AS_A_WORD = re.compile(rf"(?<![A-Z0-9]){INITIALS}(?![A-Za-z0-9])"
                                rf"|(?<![A-Za-z0-9]){INITIALS.lower()}(?![a-z])")


@pytest.mark.parametrize("text,hit", [
    (f"({INITIALS}-1234b :5)", True),
    (f"{INITIALS}'s round", True),
    (f"answers_{INITIALS}_2026.md", True),
    (f"plant-{INITIALS}-2.patch", True),
    (f"{INITIALS}_RL = 1", True),
    (f"queue row {INITIALS}L-31", False),
    ("[A-Za-z0-9]", False),
    ("a-z", False),
    (f"from{INITIALS}-reply.md", True),
    (f"fix/{INITIALS.lower()}-b", True),
    (f"{INITIALS.lower()}10-fallback", True),
    (f"test_explain_{INITIALS.lower()}_2026.py", True),
    (f"j{INITIALS.lower()}z in a m{INITIALS.lower()}e", False),
], ids=["letter-number", "possessive", "in-a-file-name", "in-a-path", "name-of-code", "row-name",
        "character-class", "character-range", "after-small-letters", "branch-in-small-letters",
        "small-letters-before-a-digit", "small-letters-in-a-path", "inside-a-word"])
def test_initials_pattern(text, hit):
    assert bool(INITIALS_AS_A_WORD.search(text)) is hit


# The mark of content credentials (a signed statement of who or what made a file, carried inside the file); joined at
# run time, so that this file does not hold it
CREDENTIALS_MARK = ("c2" + "pa").encode()


def test_no_file_carries_content_credentials():
    """No file of the project carries content credentials: a picture or a document goes out as its content alone.
    Every file is read as bytes, the packed and binary ones too"""
    hits = [rel for rel in _repo_files() if CREDENTIALS_MARK in (ROOT / rel).read_bytes().lower()]
    assert not hits, "content credentials in the repository:\n" + "\n".join(hits)


def test_no_initials_of_a_person():
    """No text file of the project, and no path, holds the initials of a person. Packed and binary files are left out:
    a suffix of BINARY_SUFFIXES, or bytes that are no UTF-8 (_text_files)"""
    hits = [f"{rel}: the path" for rel in _repo_files() if INITIALS_AS_A_WORD.search(rel)]
    for rel, text in _text_files():
        for lineno, line in enumerate(text.splitlines(), 1):
            if INITIALS_AS_A_WORD.search(line):
                hits.append(f"{rel}:{lineno}: {line.strip()[:120]}")
    assert not hits, "a person's initials in the repository:\n" + "\n".join(hits)


UNSAFE_MODULES = {"pickle", "cPickle", "marshal", "shelve", "dill"}


def test_no_unsafe_deserialization_in_package():
    offenders = []
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module.split(".")[0]]
            for name in names:
                if name in UNSAFE_MODULES:
                    offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}: import {name}")
    assert not offenders, "the package must not use unsafe deserialization modules:\n" + "\n".join(offenders)


GENERATED = [
    re.compile(r"(^|/)__pycache__/"),
    re.compile(r"\.py[cod]$"),
    re.compile(r"\.egg-info(/|$)"),
    re.compile(r"(^|/)graphify-out/"),
    re.compile(r"(^|/)\.headrace/external-graph\.json$"),
    re.compile(r"(^|/)\.headrace/cache/"),
    re.compile(r"(^|/)\.coverage"),
    re.compile(r"^(build|dist|htmlcov)/"),
    re.compile(r"(^|/)\.DS_Store$"),
]


def test_no_generated_artifacts_in_repo():
    offenders = [rel for rel in _repo_files() if any(p.search(rel) for p in GENERATED)]
    assert not offenders, "generated artifacts in the repository:\n" + "\n".join(offenders)


def test_headrace_dirs_only_in_examples():
    """Outside examples/, the one .headrace path is the repository's own rules file (tests/test_self_rules.py): no
    baseline, no enforcement file, and no .headrace directory left behind by tests or tool runs"""
    found = [rel for rel in _repo_files()
             if "/.headrace/" in "/" + rel and not rel.startswith("examples/")]
    assert found == [".headrace/rules.yaml"], ".headrace paths outside examples/:\n" + "\n".join(found)


IGNORE_PROBES = [
    ".headrace/cache/scan_cache.json",
    "tests/.headrace/cache/scan_cache.json",
    "examples/sub/.headrace/cache/scan_cache.json",
    "build/lib/x.py",
    "dist/headrace-0.0.0-py3-none-any.whl",
    "src/headrace.egg-info/PKG-INFO",
    "graphify-out/graph.json",
    ".headrace/external-graph.json",
    "examples/sub/.headrace/external-graph.json",
    ".venv/bin/python",
    ".coverage",
    "htmlcov/index.html",
]


@pytest.mark.parametrize("probe", IGNORE_PROBES)
def test_generated_paths_are_git_ignored(probe):
    _repo_files()  # skips when this is not a git working tree
    result = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--no-index", probe])
    assert result.returncode == 0, f".gitignore does not cover {probe}"


def test_license_is_apache_2():
    license_file = ROOT / "LICENSE"
    assert license_file.is_file(), "missing LICENSE"
    text = license_file.read_text(encoding="utf-8")
    assert "Apache License" in text and "Version 2.0, January 2004" in text
    assert "TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION" in text
    assert "END OF TERMS AND CONDITIONS" in text, "LICENSE must be the complete Apache-2.0 text"


def test_notice_names_project_and_copyright():
    notice = ROOT / "NOTICE"
    assert notice.is_file(), "missing NOTICE"
    text = notice.read_text(encoding="utf-8")
    assert "headrace" in text.lower()
    assert re.search(r"Copyright\s+(\(c\)\s+)?20\d\d", text), "NOTICE needs a Copyright line with the year"


COPYRIGHT_HOLDER = "Headrace AB"
CONTACT_ADDRESS = "info@headrace.ai"


def test_copyright_holder_is_consistent():
    """The copyright holder is the same in NOTICE and in the package metadata, which also gives the company's contact
    address (the company's name is Headrace AB since 2026-12-20)."""
    import sys
    text = (ROOT / "NOTICE").read_text(encoding="utf-8")
    assert re.search(rf"^Copyright\s+20\d\d\s+{re.escape(COPYRIGHT_HOLDER)}\s*$", text, re.MULTILINE), text
    assert f"This product includes software developed by {COPYRIGHT_HOLDER}." in text, text
    assert "Authors" not in text, "NOTICE should no longer have a placeholder author name"
    if sys.version_info >= (3, 11):
        import tomllib
    else:
        tomllib = pytest.importorskip("tomli")
    with open(ROOT / "pyproject.toml", "rb") as f:
        authors = tomllib.load(f)["project"]["authors"]
    assert authors == [{"name": COPYRIGHT_HOLDER, "email": CONTACT_ADDRESS}]


@pytest.mark.parametrize("doc", ["README.md", "docs/GUIDE.md"])
def test_readme_states_apache_license(doc):
    readme = (ROOT / doc).read_text(encoding="utf-8")
    assert "Apache-2.0" in readme or "Apache License 2.0" in readme


def _import_time_children(node):
    """Child nodes that run at import time: for a function only the decorators and default values (and, to be
    conservative, the annotations); for a lambda only the default values; for a class the decorators, bases,
    keyword arguments and body all run. Other nodes are entered as usual."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        args = node.args
        return [*node.decorator_list, *args.defaults, *[d for d in args.kw_defaults if d is not None],
                *([node.returns] if node.returns else []),
                *[a.annotation for a in [*args.posonlyargs, *args.args, *args.kwonlyargs,
                                          *([args.vararg] if args.vararg else []), *([args.kwarg] if args.kwarg else [])]
                  if a.annotation is not None]]
    if isinstance(node, ast.Lambda):
        return [*node.args.defaults, *[d for d in node.args.kw_defaults if d is not None]]
    return list(ast.iter_child_nodes(node))


def _walk_at_import_time(node):
    """Like ast.walk, but only over code that runs when the module is imported (function and lambda bodies are skipped)."""
    pending = [node]
    while pending:
        current = pending.pop()
        yield current
        pending.extend(_import_time_children(current))


def _is_main_guard(test):
    """if __name__ == "__main__": (either operand order)"""
    if not (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)):
        return False
    sides = [test.left, test.comparators[0]]
    return (any(isinstance(n, ast.Name) and n.id == "__name__" for n in sides)
            and any(isinstance(n, ast.Constant) and n.value == "__main__" for n in sides))


def _module_level_exit_calls(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    roots = []
    for node in tree.body:
        if isinstance(node, ast.If) and _is_main_guard(node.test):
            roots.extend(node.orelse)  # only the body is exempt: else and elif branches run at import time
        else:
            roots.append(node)
    for root in roots:
        for sub in _walk_at_import_time(root):
            if isinstance(sub, ast.Call):
                func = sub.func
                name = None
                if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                    name = f"{func.value.id}.{func.attr}"
                elif isinstance(func, ast.Name):
                    name = func.id
                if name in {"sys.exit", "os._exit", "exit", "quit"}:
                    found.append(sub.lineno)
    return sorted(found)


def test_no_test_module_exits_at_import():
    offenders = []
    for path in sorted((ROOT / "tests").rglob("test_*.py")):
        lines = _module_level_exit_calls(path)
        if lines:
            offenders.append(f"{path.relative_to(ROOT)}: {lines}")
    assert not offenders, "test modules call exit at import time, which aborts pytest:\n" + "\n".join(offenders)


def test_mcp_config_is_portable():
    text = (ROOT / ".mcp.json").read_text(encoding="utf-8")
    import json
    cfg = json.loads(text)
    server = cfg["mcpServers"]["headrace"]
    assert server["command"].startswith("${") and ":-" in server["command"], "command must allow an environment variable override"
    for value in list(server.get("args", [])) + list(server.get("env", {}).values()):
        assert not value.startswith("/"), f"absolute path in .mcp.json: {value}"


# ---- git commit metadata: commit messages and author and committer details are published with the repository,
# so they must not carry AI attribution, internal terms or internal email domains either ----
# The attribution strings are joined at run time so that this file does not contain them (as with the machine
# path cases above)
AI_ATTRIBUTION = [
    re.compile("Co-Authored" + "-By:", re.IGNORECASE),
    re.compile(r"\b" + "Generated" + " with", re.IGNORECASE),  # at a word start: "regenerated with" is a plain verb
    re.compile("\U0001F916"),  # robot emoji
]
UNIT_SEP = "\x1f"
IDENTITY_LABELS = ["author name", "author email", "committer name", "committer email"]
MAX_SHOWN_HITS = 30


def _commit_records(fmt, nfields):
    """Commits on all local branches and on the current HEAD (a release checkout with a detached HEAD has no local
    branches, hence HEAD); non-branch refs such as refs/backup are not included. Each record is (full hash,
    fields), the fields separated by %x1f in fmt."""
    out = _git_output(["log", "--branches", "HEAD", "-z", f"--format=%H%x1f{fmt}"], "read the commit history")
    records = []
    for chunk in out.decode("utf-8", errors="replace").split("\0"):
        chunk = chunk.strip("\n")
        if chunk:
            sha, *fields = chunk.split(UNIT_SEP, nfields)
            records.append((sha, fields))
    assert records, "git log returned no commits, so the commit metadata cannot be checked"
    return records


def _commit_message_hits(patterns):
    hits = []
    for sha, (body,) in _commit_records("%B", 1):
        for lineno, line in enumerate(body.splitlines(), 1):
            if any(pat.search(line) for pat in patterns):
                hits.append(f"{sha[:10]} message line {lineno}: {line.strip()[:120]}")
    return hits


def _commit_identity_hits(is_bad, labels=IDENTITY_LABELS):
    """Author and committer fields for which is_bad(value) is true; each field value is listed once, with its
    count and one example commit."""
    found = {}
    for sha, fields in _commit_records("%an%x1f%ae%x1f%cn%x1f%ce", 4):
        for label, value in zip(IDENTITY_LABELS, fields):
            if label in labels and is_bad(value):
                found.setdefault((label, value), [0, sha])[0] += 1
    return [f"{label}: {value} ({count} commit(s), e.g. {sha[:10]})" for (label, value), (count, sha) in found.items()]


def _shown(hits):
    shown = hits[:MAX_SHOWN_HITS]
    if len(hits) > len(shown):
        shown.append(f"... and {len(hits) - len(shown)} more not shown")
    return "\n".join(shown)


def _is_local_domain(email):
    domain = email.rpartition("@")[2].strip().lower().rstrip(".")
    return domain == "local" or domain.endswith(".local")


@pytest.mark.parametrize("text,hit", [
    ("Co-Authored" + "-By: Someone <a@b.c>", True),
    ("co-authored" + "-by: Someone <a@b.c>", True),
    ("Generated" + " with a tool", True),
    ("\U0001F916 robot", True),
    ("Regenerated" + " with the test's own helper", False),
    ("fix(core): repair the scan cache", False),
    ("docs: describe the author and committer fields", False),
], ids=["co-authored-by", "co-authored-by-lower-case", "generated-with", "robot-emoji", "regenerated-with", "fix-message",
        "docs-message"])
def test_ai_attribution_patterns(text, hit):
    assert any(p.search(text) for p in AI_ATTRIBUTION) is hit


@pytest.mark.parametrize("email,hit", [
    ("dev@host.local", True),
    ("dev@HOST.LOCAL", True),
    ("dev@local", True),
    ("info@headrace.ai", False),
    ("dev@notlocal.com", False),
    ("dev@local.example.org", False),
    ("dev@localhost", False),
    ("", False),
])
def test_local_email_domain_detection(email, hit):
    assert _is_local_domain(email) is hit


def test_commit_messages_have_no_ai_attribution():
    hits = _commit_message_hits(AI_ATTRIBUTION)
    assert not hits, "AI attribution lines in commit messages:\n" + _shown(hits)


def test_commit_messages_have_no_private_terms():
    patterns = _private_terms()
    hits = _commit_message_hits(patterns)
    assert not hits, "private terms in commit messages:\n" + _shown(hits)


def test_commit_identities_have_no_private_terms():
    patterns = _private_terms()
    hits = _commit_identity_hits(lambda value: any(pat.search(value) for pat in patterns))
    assert not hits, "private terms in author or committer details:\n" + _shown(hits)


def test_commit_identity_emails_are_not_local():
    hits = _commit_identity_hits(_is_local_domain, labels={"author email", "committer email"})
    assert not hits, "author or committer emails with a .local domain:\n" + _shown(hits)


def test_no_byte_order_mark_characters_in_package_sources():
    """U+FEFF belongs in source code as the escape \\ufeff, never as the character itself (editors and diff tools
    show it as nothing, or as a stray mark)"""
    hits = [str(path.relative_to(ROOT)) for path in sorted(SRC.rglob("*.py"))
            if "﻿" in path.read_text(encoding="utf-8")]
    assert hits == []
