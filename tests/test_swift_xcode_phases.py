"""The Xcode project file reader: target dependencies, module names from the build settings, quoting and
layout, nested values, the size and object caps, random cuts and edits, and the raw additions (tests A-8 to
A-12, A-15 and Addendum 3, split out of tests/test_swift_xcode.py, whose docstring describes the reader)."""
import random
import re

from headrace.swift_xcode import (_MAX_PBXPROJ_BYTES, _MAX_PBXPROJ_DEPTH, _MAX_PBXPROJ_OBJECTS, read_pbxproj,
                                xcode_module_name)

from _swift_xcode import (APP, FRAMEWORK, UNIT, NOTHING, _object, _file, _project, _target, _group, _ref, _build,
                          _sources, _configs, _config, _app, _files)
from _xcode_wwdc import WWDC


# ---------- A-8 ----------

def test_target_dependencies_name_the_targets_of_the_project():
    found = read_pbxproj(_file(
        _project(["APP", "KIT", "TESTS", "AGG"]),
        _target("APP", "App", dependencies=["DKIT", "DPROXY", "DAGG", "DMISSING", "DKIT2", "DOUTSIDE"]),
        _target("KIT", "Kit", FRAMEWORK), _target("TESTS", "AppTests", UNIT, dependencies=["DAPP"]),
        _target("AGG", "Lint", None, isa="PBXAggregateTarget"), _target("OUTSIDE", "Elsewhere", FRAMEWORK),
        _group("MAIN", []),
        _object("DKIT", "PBXTargetDependency", target="KIT", targetProxy="P1"),
        _object("DKIT2", "PBXTargetDependency", target="KIT", targetProxy="P5"),
        _object("DPROXY", "PBXTargetDependency", name="Remote", targetProxy="P2"),
        _object("DAGG", "PBXTargetDependency", target="AGG", targetProxy="P3"),
        _object("DOUTSIDE", "PBXTargetDependency", target="OUTSIDE", targetProxy="P6"),
        _object("DAPP", "PBXTargetDependency", target="APP", targetProxy="P4")))["targets"]
    assert found["App"]["dependencies"] == ["Kit"]
    assert found["AppTests"]["dependencies"] == ["App"]
    assert found["Kit"]["dependencies"] == []


# ---------- A-9 ----------

def _named(project_settings, *targets) -> dict:
    """{target: module name} of a project whose targets carry (name, [settings of each configuration])"""
    objects = [_project([f"T{number}" for number in range(len(targets))], configs="PCL"), _group("MAIN", []),
               _configs("PCL", "PC"), _config("PC", **project_settings)]
    for number, (name, configurations) in enumerate(targets):
        objects.append(_target(f"T{number}", name, configs=f"L{number}"))
        objects.append(_configs(f"L{number}", *[f"C{number}x{index}" for index in range(len(configurations))]))
        objects += [_config(f"C{number}x{index}", **settings) for index, settings in enumerate(configurations)]
    return {name: record["module_name"] for name, record in read_pbxproj(_file(*objects))["targets"].items()}


def test_the_module_name_comes_from_the_build_settings():
    assert _named({}, ("Alamofire iOS", [{"PRODUCT_NAME": "Alamofire"}]),
                  ("WithModule", [{"PRODUCT_MODULE_NAME": "Mod", "PRODUCT_NAME": "Prod"}]),
                  ("Plain", [{"PRODUCT_NAME": "$(TARGET_NAME)"}]),
                  ("Braced x", [{"PRODUCT_NAME": "${TARGET_NAME}"}]),
                  ("C99-y", [{"PRODUCT_NAME": "$(TARGET_NAME:c99extidentifier)"}]),
                  ("Projected", [{"PRODUCT_NAME": "$(PROJECT_NAME)"}]),
                  ("Suffixed", [{"PRODUCT_NAME": "Kit$(SUFFIX)"}]),
                  ("Disagree", [{"PRODUCT_NAME": "First"}, {"PRODUCT_NAME": "Second"}]),
                  ("Later", [{"OTHER": "x"}, {"PRODUCT_NAME": "Found"}]),
                  ("Listed", [{"PRODUCT_NAME": ["a", "b"]}]),
                  ("Backyard Birds (Watch)", [{}])) == {
        "Alamofire iOS": "Alamofire", "WithModule": "Mod", "Plain": "Plain", "Braced x": "Braced_x",
        "C99-y": "C99_y", "Projected": "Projected", "Suffixed": "Suffixed", "Disagree": "First", "Later": "Found",
        "Listed": "Listed", "Backyard Birds (Watch)": "Backyard_Birds__Watch_"}
    # The order: the target's PRODUCT_MODULE_NAME, the project's, the target's PRODUCT_NAME, the project's
    assert _named({"PRODUCT_MODULE_NAME": "ProjectModule"}, ("T", [{"PRODUCT_NAME": "TP"}]),
                  ("U", [{"PRODUCT_MODULE_NAME": "UM"}])) == {"T": "ProjectModule", "U": "UM"}
    assert _named({"PRODUCT_NAME": "ProjectProduct"}, ("V", [{}]), ("W", [{"PRODUCT_NAME": "WP"}])) == {
        "V": "ProjectProduct", "W": "WP"}
    assert xcode_module_name("Backyard Birds (Watch)") == "Backyard_Birds__Watch_"
    assert xcode_module_name("3DViewer") == "_3DViewer"
    assert xcode_module_name("Café") == "Café"
    assert xcode_module_name("iOS-Example") == "iOS_Example"


# ---------- A-10 ----------

def test_quoting_comments_and_layout_do_not_matter():
    plain = _app(("R1", "App.swift"), ("R2", "Two.swift"))
    expected = ["App.swift", "Two.swift"]
    assert _files(read_pbxproj(plain)) == expected
    one_line = re.sub(r"\s*\n\s*", " ", plain.split("\n", 1)[1])
    assert "\n" not in one_line
    assert _files(read_pbxproj(one_line)) == expected
    assert _files(read_pbxproj(plain.replace("\n", "\r\n"))) == expected
    assert _files(read_pbxproj("﻿" + plain)) == expected
    quoted = re.sub(r"\b(isa|path|children|files|fileRef|targets|buildPhases|mainGroup|name|R1|R2|APP)\b",
                    r'"\1"', plain)
    assert '"isa" = PBXProject' in quoted and '"R1"' in quoted
    assert _files(read_pbxproj(quoted)) == expected
    commented = re.sub(r"([{}()=;,])", r"/* c */\1/*\"*/", plain)
    assert _files(read_pbxproj(commented)) == expected
    tight = plain.replace("isa = PBXGroup; ", "isa = PBXGroup/*c*/; name = A; /* x */path = Sub; ")
    assert _files(read_pbxproj(tight)) == ["Sub/App.swift", "Sub/Two.swift"]
    escaped = _app(("R1", "Quote\"d.swift"), ("R2", "Back\\slash.swift"), ("R3", "x"), ("R4", "y")) \
        .replace('path = x;', r'path = "Line\nBreak\tTab.swift";') \
        .replace('path = y;', r'path = "\U0041\012.swift";')
    assert _files(read_pbxproj(escaped)) == ['Quote"d.swift', "Back\\slash.swift", "Line\nBreak\tTab.swift",
                                             "A012.swift"]
    in_comment = plain.replace("objects = {", 'objects = { /* say "hi */ // and "there\n')
    assert _files(read_pbxproj(in_comment)) == expected


# ---------- A-11 ----------

def test_nested_dictionaries_and_lists_are_passed_over():
    assert _MAX_PBXPROJ_DEPTH == 64
    objects = [
        _project(["APP"], configs="PCL").replace(
            "attributes = {LastUpgradeCheck = 1500; }",
            "attributes = {TargetAttributes = {APP = {CreatedOnToolsVersion = 15.0; Caps = {a = {b = 1; }; }; }; }; }"),
        _target("APP", "App", phases=["PHASE"], configs="TCL"),
        _group("MAIN", ["R", "S"]).replace("children = (R, S, )", "children = (R, (X, Y, ), {k = v; }, S, )"),
        _ref("R", "A.swift").replace("isa = PBXFileReference; ", "isa = PBXFileReference; unknown = {nested = (1, 2, ); }; "),
        _ref("S", "B.swift"), _ref("X", "X.swift"), _ref("Y", "Y.swift"),
        _configs("PCL"), _configs("TCL", "TC"),
        _config("TC", OTHER_SETTING="x", LIST_SETTING=["a", "b"], PRODUCT_NAME="Good"),
        _object("BF0", "PBXBuildFile", fileRef="R", settings={"ATTRIBUTES": ["Public"]}),
        _build("BF1", "S"), _build("BF2", "X"), _build("BF3", "Y"), _sources("PHASE", ["BF0", "BF1", "BF2", "BF3"])]
    found = read_pbxproj(_file(*objects))["targets"]["App"]
    assert found["files"] == ["A.swift", "B.swift"]
    assert found["module_name"] == "Good"
    # Recovery: a } without an opener, a ) closing a {, and a stray = are passed over
    recovered = "} " + _file(*objects).replace("isa = PBXGroup; ", "isa = PBXGroup; ) = junk; ") + "}\n"
    found = read_pbxproj(recovered)["targets"]["App"]
    assert found["files"] == ["A.swift", "B.swift"]
    # Nesting: 64 brackets deep is read, 65 is not
    for extra, expected in ((61, ["A.swift", "B.swift"]), (62, None)):
        deep = _file(*objects).replace("isa = PBXGroup; ", "isa = PBXGroup; deep = " + "(" * extra + ")" * extra + "; ")
        found = read_pbxproj(deep)
        if expected is None:
            assert found == NOTHING
        else:
            assert found["targets"]["App"]["files"] == expected


# ---------- A-12 ----------

def test_the_size_and_object_caps():
    assert _MAX_PBXPROJ_BYTES == 8 << 20 and _MAX_PBXPROJ_OBJECTS == 100_000
    base = _app(("R", "App.swift"))
    padding = _MAX_PBXPROJ_BYTES - len(base) - len("/**/\n")
    exactly = base.replace("{\n", "{\n/*" + "x" * padding + "*/\n", 1)
    assert len(exactly) == _MAX_PBXPROJ_BYTES
    assert _files(read_pbxproj(exactly)) == ["App.swift"]
    assert read_pbxproj(exactly + " ") == NOTHING
    del exactly
    counted = base.count(" = {isa = ")
    filler = "".join(f"F{number} = {{isa = PBXFileReference; path = f; }};\n"
                     for number in range(_MAX_PBXPROJ_OBJECTS - counted))
    at_cap = base.replace("objects = {\n", "objects = {\n" + filler, 1)
    assert at_cap.count("= {isa = ") == _MAX_PBXPROJ_OBJECTS
    assert _files(read_pbxproj(at_cap)) == ["App.swift"]
    over = at_cap.replace("objects = {\n", "objects = {\nEXTRA = {isa = PBXGroup; };\n", 1)
    assert read_pbxproj(over) == NOTHING


# ---------- A-15 ----------

def test_random_cuts_and_edits_of_a_real_shaped_file_never_raise():
    assert 3000 < len(WWDC) < 12_000
    text = WWDC
    chooser = random.Random(7)
    punctuation = '{}()=;,"/*'
    for _ in range(2000):
        kind = chooser.randrange(4)
        if kind == 0:
            mutated = text[:chooser.randrange(len(text))]
        elif kind == 1:
            start = chooser.randrange(len(text))
            mutated = text[:start] + text[start + chooser.randrange(1, 200):]
        else:
            mutated = list(text)
            for _ in range(chooser.randrange(1, 6)):
                mutated[chooser.randrange(len(text))] = chooser.choice(punctuation)
            mutated = "".join(mutated)
        found = read_pbxproj(mutated)
        assert isinstance(found, dict) and list(found) == ["targets"] and isinstance(found["targets"], dict)
        for record in found["targets"].values():
            assert isinstance(record["files"], list) and isinstance(record["folders"], dict)


# ---------- Addendum 3: the raw additions ----------

def test_additions_keep_every_raw_entry_so_a_directory_adds_the_files_under_it():
    """Addendum 3: an exception set of a folder a target does not own adds files at or under each entry, a directory
    too; the reader keeps every entry relative to its folder (additions, per folder, in order, each once, a leading /
    stripped; H2) and the module model expands it against the scanned files (mutant: additions filtered to .swift
    names)"""
    objects = [
        _project(["A", "B"]),
        _target("A", "Alpha", FRAMEWORK, groups=["OWNED"]),
        _target("B", "Beta", APP),
        _group("MAIN", ["OWNED", "COMMON"]),
        _group("OWNED", [], path="Alpha", isa="PBXFileSystemSynchronizedRootGroup").replace(
            "children = (); ", "exceptions = (XB, ); explicitFolders = (); "),
        _group("COMMON", [], path="Common", isa="PBXFileSystemSynchronizedRootGroup").replace(
            "children = (); ", "exceptions = (XCOMMON, ); explicitFolders = (); "),
        _object("XB", "PBXFileSystemSynchronizedBuildFileExceptionSet",
                membershipExceptions=["Shared.swift", "Kit", "Shared.swift"], target="B"),
        _object("XCOMMON", "PBXFileSystemSynchronizedBuildFileExceptionSet",
                membershipExceptions=["/Sub/Deeper", "Info.plist"], target="B")]
    found = read_pbxproj(_file(*objects))["targets"]
    assert found["Beta"]["files"] == []
    assert found["Beta"]["additions"] == {"Alpha": ["Shared.swift", "Kit"], "Common": ["Sub/Deeper", "Info.plist"]}
    assert found["Alpha"]["additions"] == {}
    assert found["Alpha"]["folders"] == {"Alpha": []}
