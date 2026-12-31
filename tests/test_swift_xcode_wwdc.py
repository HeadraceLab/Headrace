"""The Xcode project file reader on the Xcode 16 shape (test A-7): the WWDC excerpt and the synchronized
folders that follow its shape (split out of tests/test_swift_xcode.py, whose docstring describes the reader)."""
from headrace.swift_xcode import read_pbxproj

from _swift_xcode import APP, FRAMEWORK, XPC, _object, _file, _project, _target, _group
from _xcode_wwdc import WWDC


# ---------- A-7: the Xcode 16 shape, cut from insidegui/WWDC 6726675 (WWDC.xcodeproj/project.pbxproj) ----------

def test_the_wwdc_excerpt_reads_as_its_targets():
    found = read_pbxproj(WWDC)
    assert found["targets"] == {
        "WWDC": {"product_type": APP, "test": False, "module_name": "WWDC",
                 "files": [],
                 "additions": {"WWDC/Helpers": ["Arguments.swift", "DTFolderMonitor.m", "NSImage+Thumbnail.swift"],
                               "WWDC/Resources": ["Localized/Main.storyboard", "Localized/Strings.swift",
                                                  "Assets.xcassets"]},
                 "folders": {"WWDC/MediaDownload": []}, "dependencies": ["PlayerUI"]},
        "PlayerUI": {"product_type": FRAMEWORK, "test": False, "module_name": "PlayerUI", "files": [],
                     "additions": {}, "folders": {"PlayerUI": [".swiftlint.yml", "Info.plist"]},
                     "dependencies": []},
        "TranscriptIndexingService": {"product_type": XPC, "test": False, "module_name": "TranscriptIndexingService",
                                      "files": [],
                                      "additions": {"TranscriptIndexingService": ["Source/main.swift"]}, "folders": {},
                                      "dependencies": []}}


def test_synchronized_folders_follow_the_wwdc_shape():
    """Owned folders with their exclusions (a directory among them, explicitFolders for every owner, a leading /
    stripped), additions to a target that does not own the folder (also from a folder another target owns), a
    synchronized group below a nested group, and a target owning several folders"""
    objects = [
        _project(["A", "B", "C"]),
        _target("A", "Alpha", FRAMEWORK, groups=["OWNED", "COMMON"]),
        _target("B", "Beta", APP, groups=["LIBS2", "COMMON"]),
        _target("C", "Gamma", XPC),
        _group("MAIN", ["OWNED", "COMMON", "LIBS", "LOOSE"]), _group("LIBS", ["LIBS2"], path="Libs"),
        _group("OWNED", [], path="Alpha", isa="PBXFileSystemSynchronizedRootGroup") .replace(
            "children = (); ", "exceptions = (XA, XB, ); explicitFolders = (); "),
        _group("COMMON", [], path="Common", isa="PBXFileSystemSynchronizedRootGroup").replace(
            "children = (); ", "exceptions = (XCOMMON, ); explicitFolders = (Fixtures, ); "),
        _group("LIBS2", [], path="Player2", isa="PBXFileSystemSynchronizedRootGroup").replace(
            "children = (); ", "explicitFolders = (Assets.bundle, ); "),
        _group("LOOSE", [], path="Loose", isa="PBXFileSystemSynchronizedRootGroup").replace(
            "children = (); ", "exceptions = (XC, ); "),
        _object("XA", "PBXFileSystemSynchronizedBuildFileExceptionSet",
                membershipExceptions=["Legacy", "/Old.swift", "Info.plist"], target="A"),
        _object("XB", "PBXFileSystemSynchronizedBuildFileExceptionSet",
                membershipExceptions=["Shared.swift", "Shared.h"], target="B"),
        _object("XCOMMON", "PBXFileSystemSynchronizedBuildFileExceptionSet",
                membershipExceptions=["Old.swift"], target="B"),
        _object("XC", "PBXFileSystemSynchronizedBuildFileExceptionSet",
                membershipExceptions=["Source/main.swift", "Tools/Run.swift"], target="C")]
    found = read_pbxproj(_file(*objects))["targets"]
    assert found["Alpha"]["folders"] == {"Alpha": ["Legacy", "Old.swift", "Info.plist"], "Common": ["Fixtures"]}
    assert found["Alpha"]["files"] == []
    assert found["Beta"]["folders"] == {"Common": ["Old.swift", "Fixtures"], "Libs/Player2": ["Assets.bundle"]}
    assert found["Beta"]["files"] == [] and found["Beta"]["additions"] == {"Alpha": ["Shared.swift", "Shared.h"]}
    assert found["Gamma"] == {"product_type": XPC, "test": False, "module_name": "Gamma",
                              "files": [], "additions": {"Loose": ["Source/main.swift", "Tools/Run.swift"]},
                              "folders": {},
                              "dependencies": []}
