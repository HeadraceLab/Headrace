"""The cases behind CONFIG.md's table of names spelt in two ways (ledger rows N-328, N-329, N-335, N-336 and N-369), each a small
project under git, and what headrace answers in it.

A case is what git holds (held, links), how the volume then stores it (stored: a directory or a file renamed without telling
git), the change on disk (change), the rules file, and for each command its answer. tests/test_config_names_spelt_in_two_ways.py
makes each project on macOS, on a volume that ignores letter case, runs the commands and compares; on every system it holds
the table of CONFIG.md equal to the one written here from these fields. A row says what was measured for its case, and nothing
of another; every line on standard error, every note and every finding of an answer has its word in the row, or the test
fails. Where no command finds a fault, twin() is the same project with its names spelt alike, in which it is found. The change that mends a ledger row changes the answers of its cases here, and the table with them."""
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Dict, List, NamedTuple, Tuple

SRC = Path(__file__).resolve().parents[1] / "src"
RULES = ".headrace/rules.yaml"
NFC, NFD = (unicodedata.normalize(form, "caf\u00e9") for form in ("NFC", "NFD"))
CLEAN, GOOD = "def alpha():\n    return 1\n", "def alpha():\n    return 2\n"
CALL = "def alpha():\n    return legacy_call()\n"
IMPORT = "from lib import two\n"
LONG = "def alpha():\n" + "".join(f"    x{n} = {n}\n" for n in range(40)) + "    return 1\n"
CYCLE = "from . import b\n"
LIB = {"lib/__init__.py": "", "lib/two.py": "X = 1\n"}
STAGED = "pre-commit --staged"
BASE, PLAINLY, COMMIT = "check . --base HEAD", "check .", "pre-commit"


class Rules(NamedTuple):
    text: str
    shown: str  # how the table names them; "" where they write no path


class Finding(NamedTuple):
    shown: str
    marks: Tuple[str, ...]  # a text of the finding, in check and in pre-commit
    answer: str = "finds it"  # what the table says of an answer that has it


PATTERN = Finding("a forbidden pattern", ("no-legacy",))
# An exemption releases a file only where it fits both of its names (the designer's answer H1 of 2026-12-25)
EXEMPT = Finding("a forbidden pattern", PATTERN.marks, "finds it, rightly: the exemption fits one of the file's two names only")
LAYER = Finding("a forbidden import", ("layer is forbidden",))
SIZE = Finding("a function over the limit", ("exceeds 20 lines",))
CLOSED = Finding("a new dependency cycle", ("closes a circular dependency", "close a circular dependency"))
NOT_RUN = Finding("a change, where the comparison of cycles cannot run",
                  ("[dependency_cycle] the dependency cycle check of the changes since HEAD did not",),
                  "reports, as an error, that the comparison did not run")
NO_FAULT = Finding("a change without a fault", ())

PLAIN = Rules("language: python\n", "")
STRICT = Rules(PLAIN.text + "duplication:\n  severity: error\n", "`duplication.severity: error`")
FORBID = "forbidden_patterns:\n  custom:\n    - id: no-legacy\n      regex: 'legacy_call'\n      severity: error\n"
NO_CALL = Rules(PLAIN.text + FORBID, "")


def layer(*globs: str, last: str = "") -> Rules:
    """A layer of these patterns that must not use lib/**, and a last layer that takes every other file"""
    text = PLAIN.text + f"layers:\n  - name: views\n    pattern: {list(globs)}\n    forbidden_dependencies: [repos]\n" \
        "  - name: repos\n    pattern: 'lib/**'\n" + (f"  - name: base\n    pattern: '{last}'\n" if last else "")
    return Rules(text, f"layer {', '.join(map(_code, globs))}" + (f", last layer {_code(last)}" if last else ""))


def scope(glob: str) -> Rules:
    return Rules(NO_CALL.text + f"scope: ['{glob}']\n", f"`scope` {_code(glob)}")


def exemption(glob: str) -> Rules:
    return Rules(NO_CALL.text + f"exemptions:\n  - pattern: '{glob}'\n    reason: why\n    checks: [pattern]\n",
                 f"exemption {_code(glob)}")


def override(glob: str) -> Rules:
    return Rules(PLAIN.text + f"size:\n  severity: error\noverrides:\n  - pattern: '{glob}'\n    max_function_lines: 20\n",
                 f"override {_code(glob)}")


class Case(NamedTuple):
    name: str
    held: Dict[str, str]
    stored: Tuple[str, str]  # a name git holds, and that name as the volume stores it; the two alike: nothing renamed
    rules: Rules
    change: Dict[str, str]
    finding: Finding
    answers: Dict[str, str]  # for each command, its verdict and what stands beside it (VERDICTS, SIGNS)
    links: Tuple[Tuple[str, str], ...] = ()  # a link and its text
    lost: str = ""  # a file whose object is taken out of git's store, so that no revision can be read whole
    below: str = ""  # the project's directory, where it is not the repository's root


def _code(text: str) -> str:
    return f"`{ascii(text)[1:-1]}`"


APP = {"app/__init__.py": "", "app/alpha.py": CLEAN}
ACCENT = {"app/__init__.py": "", f"app/{NFC}.py": CLEAN}
SAME = ("app/", "app/")
CASED = ("app/", "App/")
ROUND = {"app/__init__.py": "", "app/a.py": "X = 1\n", "app/b.py": "from . import a\n"}
LAYERED = {**LIB, "app/__init__.py": "", "app/a.py": "X = 1\n"}


def _spelt(files: Dict[str, str], old: str, new: str) -> Dict[str, str]:
    return {new + rel[len(old):] if rel.startswith(old) else rel: text for rel, text in files.items()}


def _layers(name: str, stored: Tuple[str, str], rules: Rules, given: Dict[str, str], **more) -> Case:
    held = _spelt(LAYERED, "app/", stored[0])
    return Case(name, {**held, **more}, stored, rules, {stored[1] + "a.py": IMPORT}, LAYER, given)


CASES: List[Case] = [
    # a name typed
    Case("typed", APP, SAME, NO_CALL, {"app/alpha.py": CALL}, PATTERN,
         {"check app/alpha.py --base HEAD": "found", "check app/ALPHA.py --base HEAD": "not checked, nothing",
          "check APP/alpha.py --base HEAD": "not checked, nothing", "check app --base HEAD": "found",
          "check APP --base HEAD": "not checked, nothing", "check app/ALPHA.py": "found"}),
    Case("typed, a project below", _spelt(APP, "", "sub/"), ("sub/app/", "sub/app/"), NO_CALL, {"sub/app/alpha.py": CALL},
         PATTERN, {"check SUB --base HEAD": "found", "check SUB/app/alpha.py --base HEAD": "found",
                   "check sub/app/ALPHA.py --base HEAD": "not checked, nothing"}, below="sub"),
    Case("typed, no comparison", {**APP, ".gitignore": "*.log\n", "app/other.py": "Y = 1\n"}, SAME, PLAIN,
         {"app/alpha.py": "X = 2\n", ".gitignore": "*.bak\n"}, NOT_RUN,
         {"check app/alpha.py --base HEAD": "found, not run", "check app/ALPHA.py --base HEAD": "not checked, nothing, not run"}, lost="app/other.py"),
    Case("typed, a link", {**LIB, ".gitignore": "*.log\n", "lib/one.py": "Y = 1\n"}, ("lib/", "lib/"),
         Rules(PLAIN.text + "exemptions:\n  - pattern: 'lib/**'\n    reason: why\n    checks: [dependency_cycle]\n",
               "exemption `lib/**` from `dependency_cycle`"),
         {"lib/two.py": "X = 3\n", ".gitignore": "*.bak\n"}, NOT_RUN,
         {"check app/x.py --base HEAD": "found, not run, exempt", "check app/X.py --base HEAD": "pass, not run, exempt"},
         links=(("app/x.py", "../lib/two.py"),), lost="lib/one.py"),
    # git's name and the volume's
    Case("a file in case", APP, ("app/alpha.py", "app/Alpha.py"), NO_CALL, {"app/Alpha.py": CALL}, PATTERN,
         {BASE: "not checked, nothing", "check app --base HEAD": "not checked, nothing",
          "check app/Alpha.py --base HEAD": "not checked, nothing", "check app/alpha.py --base HEAD": "found, named",
          PLAINLY: "found, named", COMMIT: "found", STAGED: "found, double"}),
    Case("a directory in case", APP, CASED, NO_CALL, {"App/alpha.py": CALL}, PATTERN,
         {BASE: "not checked, nothing", PLAINLY: "found", COMMIT: "found", STAGED: "found, double"}),
    Case("a file in another form", ACCENT, (f"app/{NFC}.py", f"app/{NFD}.py"), NO_CALL,
         {f"app/{NFD}.py": CALL}, PATTERN, {BASE: "not checked, nothing", PLAINLY: "found, named", COMMIT: "found", STAGED: "found, double"}),
    Case("no fault", APP, SAME, PLAIN, {"app/alpha.py": GOOD}, NO_FAULT, {BASE: "pass", COMMIT: "pass", STAGED: "pass"}),
    Case("no fault, a directory in case", APP, CASED, PLAIN, {"App/alpha.py": GOOD}, NO_FAULT,
         {BASE: "not checked, nothing", COMMIT: "pass", STAGED: "pass, double"}),
    Case("no fault, strict", APP, SAME, STRICT, {"app/alpha.py": GOOD}, NO_FAULT, {BASE: "pass", COMMIT: "pass", STAGED: "pass"}),
    Case("no fault, strict, a directory in case", APP, CASED, STRICT, {"App/alpha.py": GOOD}, NO_FAULT,
         {BASE: "not checked, nothing", COMMIT: "pass", STAGED: "refused, double"}),
    Case("no fault, strict, an accent", ACCENT, (f"app/{NFC}.py", f"app/{NFC}.py"), STRICT, {f"app/{NFC}.py": GOOD}, NO_FAULT,
         {BASE: "pass", PLAINLY: "pass", COMMIT: "pass", STAGED: "pass"}),
    Case("no fault, strict, a file in another form", ACCENT, (f"app/{NFC}.py", f"app/{NFD}.py"), STRICT, {f"app/{NFD}.py": GOOD},
         NO_FAULT, {BASE: "not checked, nothing", PLAINLY: "pass, named", COMMIT: "pass", STAGED: "refused, double"}),
    Case("a link, spelt alike", {"lib/two.py": CLEAN}, ("lib/", "lib/"), NO_CALL, {"lib/two.py": CALL}, PATTERN,
         {"check app/x.py --base HEAD": "found, linked", BASE: "found, linked"}, links=(("app/x.py", "../lib/two.py"),)),
    Case("a link's text", {"lib/two.py": CLEAN}, ("lib/", "lib/"), NO_CALL, {"lib/two.py": CALL}, PATTERN,
         {"check app/x.py --base HEAD": "not checked, nothing", BASE: "found, linked"}, links=(("app/x.py", "../LIB/two.py"),)),
    Case("a cycle", ROUND, SAME, PLAIN, {"app/a.py": CYCLE}, CLOSED, {BASE: "found", COMMIT: "found", STAGED: "found"}),
    Case("a cycle, a directory in case", ROUND, CASED, PLAIN, {"App/a.py": CYCLE}, CLOSED,
         {BASE: "not checked, nothing", COMMIT: "pass", STAGED: "pass"}),
    Case("a cycle, a file in case", {**ROUND, "app/b.py": "from . import A\n"}, ("app/a.py", "app/A.py"), PLAIN,
         {"app/A.py": CYCLE}, CLOSED, {BASE: "not checked, nothing", COMMIT: "pass", STAGED: "pass"}),
    Case("a cycle, a file in case, both changed", ROUND, ("app/a.py", "app/A.py"), PLAIN,
         {"app/A.py": CYCLE, "app/b.py": "from . import A\n"}, CLOSED, {BASE: "pass", COMMIT: "pass", STAGED: "pass"}),
    Case("a cycle, a suffix", _spelt(ROUND, "app/a.py", "app/a.PY"), ("app/a.PY", "app/a.py"), PLAIN, {"app/a.py": CYCLE}, CLOSED,
         {BASE: "not checked, nothing", COMMIT: "pass", STAGED: "pass"}),
    Case("a cycle, an accent", _spelt(ROUND, "app/", NFC + "/"), (NFC + "/", NFC + "/"), PLAIN, {NFC + "/a.py": CYCLE}, CLOSED,
         {BASE: "found", COMMIT: "found", STAGED: "found"}),
    Case("a cycle, a directory in another form", _spelt(ROUND, "app/", NFC + "/"), (NFC + "/", NFD + "/"), PLAIN,
         {NFD + "/a.py": CYCLE}, CLOSED, {BASE: "not checked, nothing", COMMIT: "pass", STAGED: "pass"}),
    *(Case(f"a cycle, a new file, {name}{where}", {"app/__init__.py": "", "app/a.py": "X = 1\n"}, stored, PLAIN,
           {f"{stored[1]}a.py": f"from {name} import c\n", f"{stored[1]}c.py": f"from {name} import a\n"}, CLOSED,
           {command: answer for command in (BASE, COMMIT, STAGED)})
      for name in (".", "app") for where, stored, answer in ((", spelt alike", SAME, "found"), ("", CASED, "pass"))),
    # the rules' name, git's and the volume's
    _layers("layer, all alike", SAME, layer("app/**"), {PLAINLY: "found", COMMIT: "found", STAGED: "found"}),
    _layers("layer as git", CASED, layer("app/**"),
            {PLAINLY: "pass, unlayered, unmatched", COMMIT: "pass, unlayered, unmatched", STAGED: "found, unmatched"}),
    _layers("layer as the volume", CASED, layer("App/**"), {PLAINLY: "found", COMMIT: "found", STAGED: "pass, unlayered"}),
    _layers("layer alone", SAME, layer("App/**"),
            {PLAINLY: "pass, unlayered, unmatched", COMMIT: "pass, unlayered, unmatched", STAGED: "pass, unlayered, unmatched"}),
    _layers("layer in another form", (NFC + "/", NFD + "/"), layer(NFC + "/**"),
            {PLAINLY: "pass, unlayered, unmatched", COMMIT: "pass, unlayered, unmatched", STAGED: "found, unmatched"}),
    _layers("layer, two patterns, all alike", SAME, layer("app/**", "web/**"), {PLAINLY: "found"}, **{"web/x.py": "X = 1\n"}),
    _layers("layer, two patterns", CASED, layer("app/**", "web/**"), {PLAINLY: "pass, unlayered"}, **{"web/x.py": "X = 1\n"}),
    _layers("layer, a last layer, all alike", SAME, layer("app/**", last="**"), {PLAINLY: "found, last"}),
    _layers("layer, a last layer", CASED, layer("app/**", last="**"), {PLAINLY: "pass, unmatched"}),
    _layers("layer, two patterns and a last layer, all alike", SAME, layer("app/**", "web/**", last="**"), {PLAINLY: "found, last"},
            **{"web/x.py": "X = 1\n"}),
    _layers("layer, two patterns and a last layer", CASED, layer("app/**", "web/**", last="**"), {PLAINLY: "pass"},
            **{"web/x.py": "X = 1\n"}),
    Case("scope", APP, CASED, scope("app/**"), {"App/alpha.py": CALL}, PATTERN,
         {PLAINLY: "not checked, scope", COMMIT: "not checked, scope", STAGED: "found, scope"}),
    Case("override", APP, CASED, override("app/**"), {"App/alpha.py": LONG}, SIZE, {PLAINLY: "pass", COMMIT: "pass", STAGED: "found, double"}),
    Case("exemption", APP, CASED, exemption("app/**"), {"App/alpha.py": CALL}, EXEMPT, {PLAINLY: "found", COMMIT: "found", STAGED: "pass, exempt, double"}),
]


def _alike(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def twin(item: Case) -> List[Case]:
    """The cases of the same project, before and after the change, whose names git and the volume spell alike"""
    def project(case: Case):
        held = {_alike(rel): _alike(text) for rel, text in case.held.items()}
        return held, {**held, **{_alike(rel): _alike(text) for rel, text in case.change.items()}}, _alike(case.rules.text)
    return [other for other in CASES if other is not item and other.stored[0] == other.stored[1] and project(other) == project(item)]


# ---------- the measure ----------

def _git(root: Path, env: Dict[str, str], *words: str) -> str:
    done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.quotepath=false", *words],
                          cwd=root, env=env, capture_output=True, encoding="utf-8", check=True, timeout=60)
    return done.stdout


def _put(root: Path, files: Dict[str, str]) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


def _names(root: Path) -> List[str]:
    """The files as the volume stores them, read from the directories themselves"""
    return sorted(os.path.relpath(os.path.join(at, name), root) for at, folders, names in os.walk(root)
                  for name in names if ".git" not in Path(at).parts and ".headrace" not in Path(at).parts)


def answers(item: Case, place: Path):
    """The project of a case made under place, and for each command (its exit status, standard output, standard error)"""
    env = {**{key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "HEADRACE", "PYTHON"))},
           "PYTHONPATH": str(SRC), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8",
           "HEADRACE_KEY_DIR": str(place / "keys"), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    root = place / "p"
    root.mkdir()
    (place / "keys").mkdir()
    rules = f"{item.below}/{RULES}" if item.below else RULES
    _put(root, {**item.held, rules: item.rules.text})
    if item.below:
        _put(root, {f"{item.below}/pyproject.toml": ""})
    for rel, text in item.links:
        (root / rel).parent.mkdir(exist_ok=True)
        os.symlink(text, root / rel)
    _git(root, env, "init", "-q", "-b", "main")
    _git(root, env, "add", "-A")
    _git(root, env, "commit", "-q", "-m", "base")
    old, new = (name.rstrip("/") for name in item.stored)
    if old != new:
        os.rename(root / old, root / "between")
        os.rename(root / "between", root / new)
    _put(root, item.change)
    disk = _names(root)
    held = [rel for rel in item.held if rel.startswith(item.stored[0])]

    def git_holds_its_own_names():
        git = _git(root, env, "ls-files").split("\n")
        assert held and set(held) <= set(git), (held, git)
        assert item.stored[0] == item.stored[1] or not {item.stored[1] + rel[len(item.stored[0]):] for rel in held} & set(git), git
    git_holds_its_own_names()
    assert {item.stored[1] + rel[len(item.stored[0]):] for rel in held} <= set(disk), (item.stored, disk)
    assert item.stored[0] == item.stored[1] or not set(held) & set(disk), "the volume did not store the new name"
    if item.lost:
        name = _git(root, env, "rev-parse", f"HEAD:{item.lost}").strip()
        (root / ".git/objects" / name[:2] / name[2:]).rename(place / name)
    found = []
    for command in item.answers:
        if command == STAGED:
            _git(root, env, "add", "-A")
            git_holds_its_own_names()
        done = subprocess.run([sys.executable, "-m", "headrace", *command.split()], cwd=root, env=env, capture_output=True,
                              encoding="utf-8", timeout=120)
        found.append((done.returncode, done.stdout, done.stderr))
    return found


# The verdicts, by a text of standard output, and what a reader can see beside one: a line on standard error, one that stands
# after "Skipped:", or a finding other than the one the change is for
VERDICTS = {"not checked": ("not checked:", "no changed file was checked"), "pass": ("Verdict: \u2705 pass", "\u2705 check passed"),
            "refused": ("Verdict: \u274c does not pass", "\u274c check did not pass")}
SIGNS = {
    "nothing": (r"note: .*; nothing was checked", "a note that nothing was checked"),
    "not run": (r"(\[headrace\] WARNING: )?the dependency cycle check of the changes since HEAD did not run: .*",
                "a warning that the comparison did not run"),
    "unlayered": (r"layer dependencies: \d+ files? match(es)? no layer \(.*\)", "the files are listed as matching no layer"),
    "unmatched": (r"\[headrace\] WARNING: the pattern of layer 'views' matches none of the scanned files; .*",
                  "a warning that the layer's pattern matches no file"),
    "last": (r"\[headrace\] WARNING: the pattern of layer 'base' matches none of the scanned files; .*",
             "a warning that the last layer's pattern matches no file"),
    "scope": (r"file outside scope|\[headrace\] WARNING: no python source files in the scope of the rules file: .*"
              r"|warning: every code file under \. is outside the scope of the rules file, nothing was checked .*",
              "a warning that the scope leaves every file out"),
    "exempt": (r"(lib/two\.py: )?(pattern|dependency_cycle) \(file exempt from this check: why\)", "the exemption is listed"),
    "double": (r"function name 'alpha' is already defined in other files: app/.*(?<!x)\.py|function name 'alpha' is already defined in other files: App/.*",
               "a false finding: the function is already defined in another file, which is this file under its other spelling"),
    "linked": (r"function name 'alpha' is already defined in other files: (app/x|lib/two)\.py",
               "a finding that the function is defined twice, in the link and in the file it leads to"),
    "named": (r"file name '.*' does not follow the naming convention", "a finding on the file's name as the volume stores it"),
}
# Lines that say nothing of the change: no layers in the rules file, the note every custom pattern gets, and that a file has
# no test file
BESIDE = re.compile(r"layer dependencies \(no layers configured\)|(\[headrace\] INFO: )?forbidden_patterns\.custom: 1 custom pattern passed .*"
                    r"|no test file named after this file was found.*")
FOUND = (re.compile(r"\S+ \[\w+\] (?:\([^()]*\) )?(.*)"), re.compile(r"- (.*) \[rule: .*\]"))  # a finding of check, of pre-commit


def seen(item: Case, out: str, err: str) -> List[str]:
    """The lines a reader sees beside the verdict and the finding the change is for"""
    lines = [line.strip() for line in err.split("\n")]
    for line in map(str.strip, out.split("\n")):
        if line.startswith("Skipped: "):
            lines.append(line[len("Skipped: "):])
        elif not any(mark in line for mark in item.finding.marks):
            lines += [found.group(1) for found in (pattern.fullmatch(line) for pattern in FOUND) if found]
    return [line for line in lines if line and not BESIDE.fullmatch(line)]


def outcome(item: Case, code: int, out: str, err: str) -> str:
    """An answer in the words of Case.answers; every line beside the verdict must be one of SIGNS, so that a row that names
    none had none"""
    found = any(mark in out for mark in item.finding.marks)
    verdicts = ["found"] if found else [name for name, marks in VERDICTS.items() if any(mark in out for mark in marks)]
    lines = seen(item, out, err)
    signs = [name for name, (pattern, _) in SIGNS.items() if any(re.fullmatch(pattern, line) for line in lines)]
    strange = [line for line in lines if not any(re.fullmatch(pattern, line) for pattern, _ in SIGNS.values())]
    right = len(verdicts) == 1 and code == (verdicts[0] in ("found", "refused"))
    return ", ".join(verdicts + signs) if right and not strange else f"exit {code}, {verdicts}, {strange}: {out}{err}"


# ---------- the document ----------

HEAD = "| Git holds | The volume stores | The rules | The change | Command | Answer | Exit | Beside the answer |"


def facts(item: Case) -> List[str]:
    """The first four columns, from the fields that make the project"""
    old, new = item.stored
    file = next(rel for rel in item.change if rel.endswith(".py"))
    added = [rel for rel in item.change if rel.endswith(".py") and old + rel[len(new):] not in item.held and rel not in item.held]
    held = [f"{_code(rel)}, a link to {_code(text)}" for rel, text in item.links]
    held += [_code(old + file[len(new):])] + [_code(rel) for rel in item.held if rel.startswith("web/")]
    below = f" (the project is {_code(item.below + '/')})" if item.below else ""
    change = item.finding.shown + "".join(f", through the new file {_code(rel)}" for rel in added)
    change += "".join(f", {_code(rel)} changed too" for rel in item.change if rel in item.held and rel.endswith(".py") and rel != file)
    if item.finding is CLOSED:  # how the imports spell the files, which is one more spelling
        imports = dict.fromkeys(line for text in {**item.held, **item.change}.values() for line in text.split("\n") if "import" in line)
        change += f" ({', '.join(map(_code, imports))})"
    return ["; ".join(held) + below, _code(file), item.rules.shown or "-", change]


def table() -> str:
    """The table as CONFIG.md holds it: a row for each case and answer, with the commands that gave it"""
    lines = [HEAD, "|" + "---|" * 8]
    for item in CASES:
        for given in dict.fromkeys(item.answers.values()):
            commands = "; ".join(f"`headrace {command}`" for command, answer in item.answers.items() if answer == given)
            verdict, *signs = given.split(", ")
            answer = {"found": item.finding.answer, "refused": "does not pass"}.get(verdict, verdict)
            code = 1 if verdict in ("found", "refused") else 0
            sign = "; ".join(SIGNS[name][1] for name in signs) or "nothing"
            lines.append(f"| {' | '.join(facts(item))} | {commands} | {answer} | {code} | {sign} |")
    return "\n".join(lines)
