"""The Xcode project file reader (design 2026-11-06, section 2; tests A-1 to A-15): read_pbxproj on strings, no file
system. The targets of a project.pbxproj, their product types, the Swift files of their Sources phases, the
synchronized folders they own with their exclusions, the files exception sets add to them, their module names from the
build settings, and the targets they depend on; anything incomplete, oversize or nested too deeply reads as no
targets. Timing tests take the fastest of five runs and compare four times the input at a ratio of at most 8 (with
the baseline counted as at least 100 milliseconds); memory tests compare the tracemalloc peak of four times the input
at a ratio of at most 8."""
import tracemalloc

from headrace.swift_xcode import (XCODE_TEST_PRODUCT_TYPES, _MAX_GROUP_CHAIN, _MAX_PATH_LENGTH, _MAX_PBXPROJ_BYTES,
                                read_pbxproj)
from _timing import fastest_and_result as _best
from _swift_xcode import (APP, FRAMEWORK, UNIT, UI, EXTENSION, XPC, NOTHING, OVER, _object, _file, _project, _target,
                          _group, _ref, _build, _sources, _configs, _config, _listed, _app, _files)


# ---------- A-1 ----------

def test_an_empty_or_incomplete_project_file_gives_no_targets():
    complete = _app(("R", "App.swift"))
    assert _files(read_pbxproj(complete)) == ["App.swift"]
    objects_open = complete[:complete.index("\t};\n\trootObject")]
    for text in ("", "{}", "{}\n", "// !$*UTF8*$!\n{\n}\n", "This is no project file; it is prose = {.\n",
                 "{ objects = {", "{ objects = ( ); }", None, b"{ objects = { }; }", 42, objects_open,
                 _file(_group("MAIN", []), _ref("R", "App.swift"))):
        assert read_pbxproj(text) == NOTHING, repr(text)[:80]


# ---------- A-2 ----------

def test_targets_product_types_and_test_bundles_in_project_order():
    order = ["T1", "T2", "T3", "T4", "T5", "T6", "AGG", "NONAME", "DUP", "T7", "GONE"]
    found = read_pbxproj(_file(
        _project(order),
        _target("T6", "Service", XPC), _target("T5", "Widget", EXTENSION), _target("T4", "AppUITests", UI),
        _target("T3", "KitTests", UNIT), _target("T2", "Kit", FRAMEWORK), _target("T1", "App", APP),
        _target("AGG", "Lint", None, isa="PBXAggregateTarget"), _target("NONAME", None, APP),
        _target("DUP", "App", FRAMEWORK), _target("T7", "Tool", None), _target("UNLISTED", "Hidden", APP),
        _group("MAIN", [])))
    assert list(found["targets"]) == ["App", "Kit", "KitTests", "AppUITests", "Widget", "Service", "Tool"]
    assert found["targets"]["App"] == {"product_type": APP, "test": False, "module_name": "App", "files": [],
                                       "additions": {}, "folders": {}, "dependencies": []}
    assert {name: (record["product_type"], record["test"]) for name, record in found["targets"].items()} == {
        "App": (APP, False), "Kit": (FRAMEWORK, False), "KitTests": (UNIT, True), "AppUITests": (UI, True),
        "Widget": (EXTENSION, False), "Service": (XPC, False), "Tool": ("", False)}
    assert XCODE_TEST_PRODUCT_TYPES == {UNIT, UI}


# ---------- A-3, A-4 ----------

def test_sources_resolve_through_build_files_and_groups():
    refs = ["APPR", "NEST", "FREE", "TESTX", "GHOST", "DOT", "ROOTED", "ABS", "BUILT", "SDK", "DEV", "UP", "OBJC"]
    objects = [
        _project(["APP", "KIT"]),
        _target("APP", "App", phases=["FRAMEWORKS", "PHASE"]), _target("KIT", "Kit", FRAMEWORK, phases=["KITPHASE"]),
        _group("MAIN", ["SRC", "NAMED", "TESTS", "GHOST", "DOTG", "OTHER", "ABS", "BUILT", "SDK", "DEV", "UP", "OBJC"]),
        _group("SRC", ["APPR", "INNER"], path="Sources"), _group("INNER", ["NEST"], path="Inner"),
        _group("NAMED", ["FREE"], name="Group"), _group("TESTS", ["TESTX"], path="Tests"),
        _group("DOTG", ["DOT"], path="."), _group("OTHER", ["ROOTED"], path="Other"),
        _ref("APPR", "App.swift"), _ref("NEST", "Nested.swift"), _ref("FREE", "Free.swift"),
        _ref("TESTX", "../SwiftJSONTests/X.swift", name="X.swift"), _ref("GHOST", name="Ghost.swift"),
        _ref("DOT", "Dot.swift"), _ref("ROOTED", "Root/Rooted.swift", tree="SOURCE_ROOT"),
        _ref("ABS", "/opt/src/A.swift", tree="<absolute>"), _ref("BUILT", "Gen.swift", tree="BUILT_PRODUCTS_DIR"),
        _ref("SDK", "S.swift", tree="SDKROOT"), _ref("DEV", "D.swift", tree="DEVELOPER_DIR"),
        _ref("UP", "../Shared/Up.swift"), _ref("OBJC", "Legacy.m"),
        _object("PRODREF", "PBXBuildFile", productRef="PKG"), _object("FRAMEWORKS", "PBXFrameworksBuildPhase",
                                                                       files=["BF0"]),
        _build("KITBF", "APPR"), _sources("KITPHASE", ["KITBF"])]
    phase = _listed(refs)
    phase[-1] = _sources("PHASE", ["PRODREF"] + [f"BF{number}" for number in range(len(refs))] + ["BF0"])
    found = read_pbxproj(_file(*objects, *phase))
    assert _files(found) == ["Sources/App.swift", "Sources/Inner/Nested.swift", "Free.swift", "SwiftJSONTests/X.swift",
                             "Dot.swift", "Root/Rooted.swift", "../Shared/Up.swift"]
    assert _files(found, "Kit") == ["Sources/App.swift"]


def test_references_not_reached_from_the_main_group():
    objects = [_project(["APP"]), _target("APP", "App", phases=["PHASE"]), _group("MAIN", []),
               _group("LOOSEG", ["INLOOSE"], path="Loose", tree="SOURCE_ROOT"),
               _ref("ROOTED", "Loose/A.swift", tree="SOURCE_ROOT"), _ref("GROUPED", "B.swift"),
               _ref("INLOOSE", "C.swift")]
    found = read_pbxproj(_file(*objects, *_listed(["ROOTED", "GROUPED", "INLOOSE"])))
    assert _files(found) == ["Loose/A.swift"]


# ---------- A-5 ----------

def test_a_group_referenced_twice_or_in_a_cycle_is_walked_once():
    objects = [_project(["APP"]), _target("APP", "App", phases=["PHASE"]),
               _group("MAIN", ["G1", "G2", "MAIN"]), _group("G1", ["SHARED", "G1", "MAIN"], path="a"),
               _group("G2", ["SHARED", "G3"], path="b"), _group("SHARED", ["F", "G2"], path="s"),
               _group("G3", ["G3", "H"], path="c"), _ref("F", "F.swift"), _ref("H", "H.swift")]
    found = read_pbxproj(_file(*objects, *_listed(["F", "H"])))
    # SHARED is reached first through a/, and G2 first through a/s/ (depth first, in the order of the children)
    assert _files(found) == ["a/s/F.swift", "a/s/b/c/H.swift"]


def test_a_deep_chain_of_groups_and_a_long_path_resolve_to_nothing():
    assert _MAX_GROUP_CHAIN == 256 and _MAX_PATH_LENGTH == 4096
    # The main group is the first group of the chain; groups 2 to 257 follow, each one directory deeper
    chain = [_group("MAIN", ["G2"])]
    for depth in range(2, 258):
        chain.append(_group(f"G{depth}", [f"G{depth + 1}" if depth < 257 else "LAST", f"F{depth}"], path="d"))
    chain += [_ref("F256", "Deep.swift"), _ref("F257", "Deeper.swift"), _ref("LAST", "Last.swift")]
    found = read_pbxproj(_file(_project(["APP"]), _target("APP", "App", phases=["PHASE"]), *chain,
                               *_listed(["F256", "F257", "LAST"])))
    assert _files(found) == ["d/" * 255 + "Deep.swift"]
    # A path of exactly 4,096 characters resolves; one more character does not
    stem = "x" * (4096 - len("/A.swift"))
    for directory, expected in ((stem, [stem + "/A.swift"]), (stem + "y", [])):
        found = read_pbxproj(_file(_project(["APP"]), _target("APP", "App", phases=["PHASE"]),
                                   _group("MAIN", ["LONG"]), _group("LONG", ["A"], path=directory),
                                   _ref("A", "A.swift"), *_listed(["A"])))
        assert _files(found) == expected


# ---------- A-6 ----------

def test_the_project_dir_path_prefixes_every_path():
    for directory, prefix in (("Sub/Dir", "Sub/Dir/"), ("", ""), (".", ""), ("../Up", "../Up/")):
        objects = [_object("PROJECT", "PBXProject", mainGroup="MAIN", projectDirPath=directory, targets=["APP"]),
                   _target("APP", "App", phases=["PHASE"]), _group("MAIN", ["SRC", "ROOTED"]),
                   _group("SRC", ["A"], path="Sources"), _ref("A", "A.swift"),
                   _ref("ROOTED", "R.swift", tree="SOURCE_ROOT")]
        found = read_pbxproj(_file(*objects, *_listed(["A", "ROOTED"])))
        assert _files(found) == [prefix + "Sources/A.swift", prefix + "R.swift"], directory


def test_the_project_without_a_root_object():
    body = [_target("APP", "App", phases=["PHASE"]), _group("MAIN", ["A"]), _ref("A", "A.swift"), *_listed(["A"])]
    without_root = _file(_project(["APP"]), *body).replace("\trootObject = PROJECT /* Project object */;\n", "")
    assert "rootObject" not in without_root
    assert _files(read_pbxproj(without_root)) == ["A.swift"]
    two = _file(_project(["APP"]), _project(["APP"], ident="OTHER"), *body)
    assert read_pbxproj(two.replace("\trootObject = PROJECT /* Project object */;\n", "")) == NOTHING
    assert _files(read_pbxproj(two)) == ["A.swift"]
    assert read_pbxproj(_file(_project(["APP"]), *body, root="MAIN")) == NOTHING
    assert read_pbxproj(_file(_project(["APP"]), *body, root="MISSING")) == NOTHING


# ---------- A-13: timing ----------


def _linear(make, check, what: str, base: int) -> None:
    small_text, large_text = make(base), make(4 * base)
    small, found = _best(lambda: read_pbxproj(small_text))
    check(found, base)
    large, found = _best(lambda: read_pbxproj(large_text))
    check(found, 4 * base)
    assert large < 8 * max(small, 0.1), f"{what}: {large:.3f}s for four times the input, {small:.3f}s"


def _large_project(count: int) -> str:
    """count Swift files in groups of ten, each in a build file of one Sources phase, and two configurations"""
    objects = [_project(["APP"], configs="PCL"), _target("APP", "App", phases=["PHASE"], configs="TCL"),
               _group("MAIN", [f"G{number}" for number in range(0, count, 10)]),
               _configs("PCL", "PD", "PR"), _configs("TCL", "TD", "TR"), _config("PD", SWIFT_VERSION="5.0"),
               _config("PR", SWIFT_VERSION="5.0"), _config("TD", PRODUCT_NAME="$(TARGET_NAME)"),
               _config("TR", PRODUCT_NAME="$(TARGET_NAME)")]
    for start in range(0, count, 10):
        objects.append(_group(f"G{start}", [f"R{number}" for number in range(start, min(start + 10, count))],
                              path=f"Group{start}"))
    objects += [_ref(f"R{number}", f"File{number}.swift") for number in range(count)]
    return _file(*objects, *_listed([f"R{number}" for number in range(count)]))


def test_reading_a_large_project_file_takes_linear_time():
    """Mutant: look up each build file's reference by scanning the records (quadratic in the files)"""
    def check(found, count):
        assert len(_files(found)) == count

    _linear(_large_project, check, "large project file", 2000)


def test_an_unterminated_string_or_comment_is_read_in_linear_time():
    """Mutant: count the backslashes before each quote over the string's text from its opening quote"""
    head = _app(("R", "App.swift"))

    def nothing(found, count):
        assert found == NOTHING

    _linear(lambda count: head[:200] + '"' + 'ab\\"' * count, nothing, "an open string of escaped quotes", 50_000)
    _linear(lambda count: head[:200] + "/*" + "a*b/" * count, nothing, "an open comment", 50_000)
    _linear(lambda count: head[:200] + "x" * (count * 4), nothing, "one long scalar", 250_000)
    _linear(lambda count: head[:200] + "a = (" + "(" * count, nothing, "nested lists", 4000)
    _linear(lambda count: head[:200] + '"' + "\\" * count + '\\""', nothing, "a run of backslashes", 200_000)


def _chain(count: int) -> str:
    """the main group and count groups below it, each one directory deeper, the last one holding a Swift file (one
    line per group, so 80,000 groups stay under the size cap)"""
    groups = [_group("MAIN", ["G1"])]
    groups += [f"G{number} = {{isa = PBXGroup; children = (G{number + 1}); path = d; sourceTree = \"<group>\";}};\n"
               for number in range(1, count)]
    groups.append(f"G{count} = {{isa = PBXGroup; children = (LAST); path = d; sourceTree = \"<group>\";}};\n")
    text = _file(_project(["APP"]), _target("APP", "App", phases=["PHASE"]), *groups, _ref("LAST", "Last.swift"),
                 *_listed(["LAST"]))
    assert len(text) <= _MAX_PBXPROJ_BYTES
    return text


def test_a_deep_chain_of_groups_is_linear():
    """Mutant: no chain cap, each group's path joined from its parent's (quadratic in the chain)"""
    def check(found, count):
        assert _files(found) == []

    _linear(_chain, check, "a chain of groups", 20_000)


def _shared(count: int, shape: str) -> str:
    """count targets sharing one Sources phase of count files, one synchronized folder with count explicit folders,
    or one configuration list of count configurations"""
    ids = [f"T{number}" for number in range(count)]
    objects = [_project(ids), _group("MAIN", ["SYNC"] + [f"R{number}" for number in range(count)])]
    objects += [_ref(f"R{number}", f"F{number}.swift") for number in range(count)]
    objects.append(_group("SYNC", [], path="Shared", isa="PBXFileSystemSynchronizedRootGroup").replace(
        "children = (); ", "explicitFolders = (" + "".join(f"E{number}, " for number in range(count)) + "); "
        if shape == "folder" else ""))
    objects += _listed([f"R{number}" for number in range(count)] if shape == "phase" else [])
    objects += [_configs("CL", *[f"C{number}" for number in range(count)])]
    objects += [_config(f"C{number}", OTHER="x") for number in range(count)]
    for ident in ids:
        objects.append(_target(ident, ident, phases=["PHASE"], configs="CL",
                               groups=["SYNC"] if shape == "folder" else None))
    return _file(*objects)


def test_a_phase_folder_or_configuration_list_shared_by_thousands_of_targets_reads_in_linear_time():
    """Mutants: no bound on the entries listed in all (each of n targets lists the n files of a shared phase, or the
    n exclusions of a shared folder); the settings of a configuration list read again for each target. A project file
    listing more entries than it has characters reads as no targets; a shared configuration list is read once."""
    def nothing(found, count):
        assert found == OVER

    _linear(lambda count: _shared(count, "phase"), nothing, "a shared Sources phase", 1000)
    _linear(lambda count: _shared(count, "folder"), nothing, "a shared synchronized folder", 1000)

    def named(found, count):
        assert len(found["targets"]) == count and found["targets"]["T1"]["module_name"] == "T1"

    _linear(lambda count: _shared(count, "settings"), named, "a shared configuration list", 1000)
    # A few targets sharing a phase, as Alamofire's frameworks and test bundles share theirs, are read
    found = read_pbxproj(_shared(10, "phase"))
    assert [len(record["files"]) for record in found["targets"].values()] == [10] * 10


# ---------- A-14: memory ----------

def _peak(text: str) -> int:
    tracemalloc.start()
    read_pbxproj(text)
    _, top = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return top


def test_reading_takes_memory_linear_in_the_input():
    """Mutant: materialise the token list before the walk"""
    small, large = _peak(";" * (1 << 20)), _peak(";" * (4 << 20))
    assert large < 8 * max(small, 1 << 16)
    assert large < 1 << 20, f"4 MiB of ; took {large} bytes at the peak"
    skipped = "{ objects = {" + "a = {isa = PBXContainerItemProxy; remoteInfo = c; };" * (1 << 16) + "}; }"
    top = _peak(skipped)
    assert top < 1 << 20, f"{len(skipped)} characters of objects not kept took {top} bytes at the peak"
    small, large = _peak(_large_project(2000)), _peak(_large_project(8000))
    assert large < 8 * small


def test_a_deep_chain_of_groups_takes_memory_linear_in_its_length():
    """Mutant: no chain cap (each of the groups keeps a path as long as its depth)"""
    small, large = _peak(_chain(20_000)), _peak(_chain(80_000))
    assert large < 8 * small


# ---------- Addendum 5, H2: exclusions and additions stay relative to their folder; a total-output budget ----------

def _amplified(count: int, shape: str, depth: int = 250) -> str:
    """The review's shapes: one synchronized folder whose path is 4,000 characters with an exception set of count
    short names, excluded from the target owning the folder ("exclusions") or added to a second target ("additions");
    or count references compiled by one target below a chain of depth groups of 16 characters each ("references")"""
    names = [format(number, "x") for number in range(count)]
    if shape == "references":
        chain = [_group(f"G{number}", [f"G{number + 1}"], path="b" * 15) for number in range(depth - 1)]
        chain.append(_group(f"G{depth - 1}", [f"R{number}" for number in range(count)], path="b" * 15))
        return _file(_project(["APP"], main="G0"), _target("APP", "App", phases=["PHASE"]), *chain,
                     *[_ref(f"R{number}", f"{number}.swift") for number in range(count)],
                     *_listed([f"R{number}" for number in range(count)]))
    other = "OTHER" if shape == "additions" else "APP"
    members = [name + ".swift" for name in names] if shape == "additions" else names
    return _file(
        _project(["APP", "OTHER"]), _target("APP", "App", groups=["SYNC"]), _target("OTHER", "Other", FRAMEWORK),
        _group("MAIN", ["SYNC"]),
        _group("SYNC", [], path="a" * 4000, isa="PBXFileSystemSynchronizedRootGroup").replace(
            "children = (); ", "exceptions = (X, ); explicitFolders = (); "),
        _object("X", "PBXFileSystemSynchronizedBuildFileExceptionSet", membershipExceptions=members, target=other))


def _sized(shape: str, size: int) -> str:
    """the shape at about size characters (the length grows linearly with the count)"""
    small, large = len(_amplified(100, shape)), len(_amplified(1100, shape))
    return _amplified(100 + int((size - small) * 1000 / (large - small)), shape)


def test_exclusions_and_additions_are_kept_relative_to_their_folder():
    """H2: the reader keeps each folder's exclusions and additions relative to the folder (a leading / stripped,
    normalised, . for the folder itself as "", one leaving the folder dropped); joining them is the model's job at
    claim time (mutant: entries joined to their folder)"""
    found = read_pbxproj(_amplified(3, "exclusions"))["targets"]
    assert found["App"]["folders"] == {"a" * 4000: ["0", "1", "2"]}
    found = read_pbxproj(_amplified(2, "additions"))["targets"]
    assert found["Other"]["additions"] == {"a" * 4000: ["0.swift", "1.swift"]} and found["Other"]["files"] == []
    assert found["App"]["additions"] == {}
    objects = [
        _project(["A", "B"]), _target("A", "Alpha", FRAMEWORK, groups=["OWNED"]), _target("B", "Beta", APP),
        _group("MAIN", ["OWNED"]),
        _group("OWNED", [], path="Alpha", isa="PBXFileSystemSynchronizedRootGroup").replace(
            "children = (); ", "exceptions = (XA, XB, ); explicitFolders = (., Res/, ); "),
        _object("XA", "PBXFileSystemSynchronizedBuildFileExceptionSet",
                membershipExceptions=["/Old.swift", "Sub/../Legacy", "../Outside.swift", "/"], target="A"),
        _object("XB", "PBXFileSystemSynchronizedBuildFileExceptionSet",
                membershipExceptions=["Shared.swift", "./Kit", "../../Up.swift", "Shared.swift"], target="B")]
    found = read_pbxproj(_file(*objects))["targets"]
    assert found["Alpha"]["folders"] == {"Alpha": ["Old.swift", "Legacy", "", "Res"]}
    assert found["Beta"]["additions"] == {"Alpha": ["Shared.swift", "Kit"]}


def test_the_output_of_a_hostile_project_file_stays_within_sixteen_times_its_size():
    """H2: every path, folder, exclusion and addition the reader produces is counted in characters; above sixteen
    times the size of the text the read gives no targets (the 250-group chain of 20,000 references: about 4,000
    characters each); below it, a shorter chain reads (mutant: no character budget)"""
    assert read_pbxproj(_amplified(20_000, "references")) == OVER
    small = read_pbxproj(_amplified(1000, "references", depth=25))
    assert len(_files(small)) == 1000 and all(len(path) > 400 for path in _files(small))


def test_hostile_folders_take_memory_linear_in_the_input_with_an_absolute_bound():
    """H2: the review's shapes (a folder path of 4,000 characters with 20,000 exclusions or additions, a 250-group
    chain of references) take at most 8 times the memory at four times the input, a project file of about 1 MB stays
    below 32 MB at the peak, and the 0.1 MB shape of 20,000 exclusions below 8 MB (the review measured 84.6 MB;
    mutant: entries joined to their folder)"""
    text = _amplified(20_000, "exclusions")
    assert len(text) < 200_000
    top = _peak(text)
    assert top < 8 << 20, f"{len(text)} characters took {top} bytes at the peak"
    for shape in ("exclusions", "additions", "references"):
        small, large = _peak(_sized(shape, 250_000)), _peak(_sized(shape, 1_000_000))
        assert large < 8 * max(small, 1 << 16), f"{shape}: {large} bytes for four times the input, {small}"
        assert large < 32 << 20, f"{shape}: {large} bytes at the peak for about 1 MB"


# ---------- Addendum 5, M3: an exception set listed by several groups ----------

def _one_set_in_groups(groups: int, names: int) -> str:
    """groups synchronized folders G0, G1, ... all listing one exception set of names entries for target Beta, which
    owns none of them; Alpha owns G0"""
    ids = [f"S{number}" for number in range(groups)]
    objects = [_project(["A", "B"]), _target("A", "Alpha", FRAMEWORK, groups=["S0"]), _target("B", "Beta", APP),
               _group("MAIN", ids),
               _object("X", "PBXFileSystemSynchronizedBuildFileExceptionSet",
                       membershipExceptions=[f"n{number}.swift" for number in range(names)], target="B")]
    objects += [_group(ident, [], path=f"G{number}", isa="PBXFileSystemSynchronizedRootGroup").replace(
        "children = (); ", "exceptions = (X, ); ") for number, ident in enumerate(ids)]
    return _file(*objects)


def test_an_exception_set_listed_by_several_groups_belongs_to_the_first():
    """Addendum 3, Addendum 5 (M3, R9): a set listed by several synchronized groups adds to its target in the first
    group's folder only (mutant: the used guard removed)"""
    found = read_pbxproj(_one_set_in_groups(3, 2))["targets"]
    assert found["Beta"]["additions"] == {"G0": ["n0.swift", "n1.swift"]}
    assert found["Alpha"]["folders"] == {"G0": []}


def test_thousands_of_groups_listing_one_large_set_read_in_linear_time():
    """Addendum 5 (M3, R9): n groups listing one set of n names cost n, not n x n (mutant: the used guard removed)"""
    def check(found, count):
        assert list(found["targets"]["Beta"]["additions"]) == ["G0"]
        assert len(found["targets"]["Beta"]["additions"]["G0"]) == count

    _linear(lambda count: _one_set_in_groups(count, count), check, "one set listed by thousands of groups", 2000)
