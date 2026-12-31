"""Builds project.pbxproj texts for the tests of the Swift module model with Xcode targets (design 2026-11-06,
section 8, cluster B): every file reference and synchronized folder sits directly in the main group with its path
relative to the directory holding the .xcodeproj, as Xcode writes a flat project."""
import re
from typing import Dict, Iterable, List, Optional, Tuple

APP = "com.apple.product-type.application"
FRAMEWORK = "com.apple.product-type.framework"
UNIT = "com.apple.product-type.bundle.unit-test"
UI = "com.apple.product-type.bundle.ui-testing"


def _value(value) -> str:
    if isinstance(value, (list, tuple)):
        return "(" + "".join(_value(item) + ", " for item in value) + ")"
    if isinstance(value, dict):
        return "{" + "".join(f"{key} = {_value(item)}; " for key, item in value.items()) + "}"
    text = str(value)
    if re.fullmatch(r"[A-Za-z0-9_.]+(?:/[A-Za-z0-9_.]+)*", text):
        return text
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def target(name: str, files: Iterable[str] = (), product_type: str = APP, owns: Iterable[str] = (),
           dependencies: Iterable[str] = (), settings: Optional[Dict[str, str]] = None) -> Dict:
    """A native target: the Swift files of its Sources phase, the synchronized folders it owns, the targets of the
    project it depends on, its build settings"""
    return {"name": name, "files": list(files), "type": product_type, "owns": list(owns),
            "dependencies": list(dependencies), "settings": dict(settings or {})}


def folder(path: str, exceptions: Optional[Dict[str, List[str]]] = None, explicit: Iterable[str] = ()) -> Dict:
    """A synchronized folder (Xcode 16): its exception sets by target name (membership exceptions), its explicit
    folders"""
    return {"path": path, "exceptions": dict(exceptions or {}), "explicit": list(explicit)}


class _Objects:
    """The objects of a project.pbxproj in the order they are written; identifiers are numbered in the order
    they are asked for"""

    def __init__(self) -> None:
        self.objects: List[str] = []
        self.counter = 0

    def ident(self, prefix: str) -> str:
        self.counter += 1
        return f"{prefix}{self.counter:06d}"

    def obj(self, object_id: str, isa: str, **fields) -> None:
        self.objects.append(f"\t\t{object_id} /* {isa} */ = {_value({'isa': isa, **fields})};\n")


def _file_references(builder: _Objects, targets: List[Dict],
                     references: List[Dict]) -> Tuple[List[str], Dict[str, str], List[str]]:
    """The file references of the targets' files and the raw references, with the main group's children"""
    ident, obj = builder.ident, builder.obj
    main_children: List[str] = []
    file_refs: Dict[str, str] = {}
    for item in targets:
        for path in item["files"]:
            if path not in file_refs:
                file_refs[path] = ident("REF")
                main_children.append(file_refs[path])
                obj(file_refs[path], "PBXFileReference", lastKnownFileType="sourcecode.swift", path=path,
                    sourceTree="<group>")
    raw_refs = []
    for item in references:
        main_children.append(item["id"])
        raw_refs.append(item["id"])
        obj(item["id"], "PBXFileReference", lastKnownFileType="sourcecode.swift", path=item["path"],
            sourceTree=item.get("sourceTree", "<group>"))
    return main_children, file_refs, raw_refs


def _folders(builder: _Objects, folders: List[Dict], target_ids: Dict[str, str], folder_ids: Dict[str, str],
             main_children: List[str]) -> None:
    """The synchronized folders with their exception sets, added to the main group's children"""
    ident, obj = builder.ident, builder.obj
    for item in folders:
        set_ids = []
        for owner, members in item["exceptions"].items():
            set_id = ident("EXC")
            set_ids.append(set_id)
            obj(set_id, "PBXFileSystemSynchronizedBuildFileExceptionSet", membershipExceptions=list(members),
                target=target_ids[owner])
        obj(folder_ids[item["path"]], "PBXFileSystemSynchronizedRootGroup", exceptions=set_ids, explicitFileTypes={},
            explicitFolders=item["explicit"], path=item["path"], sourceTree="<group>")
        main_children.append(folder_ids[item["path"]])


def _native_target(builder: _Objects, position: int, item: Dict, target_ids: Dict[str, str],
                   folder_ids: Dict[str, str], file_refs: Dict[str, str], raw_refs: List[str]) -> None:
    """One native target: its build files, Sources phase, dependencies, configuration list and the target"""
    ident, obj = builder.ident, builder.obj
    tid = target_ids[item["name"]]
    compiled = [file_refs[path] for path in item["files"]] + (raw_refs if position == 0 else [])
    builds = []
    for ref in compiled:
        build = ident("BLD")
        builds.append(build)
        obj(build, "PBXBuildFile", fileRef=ref)
    phase = ident("PHS")
    obj(phase, "PBXSourcesBuildPhase", buildActionMask=2147483647, files=builds,
        runOnlyForDeploymentPostprocessing=0)
    dependencies = []
    for other in item["dependencies"]:
        dependency = ident("DEP")
        dependencies.append(dependency)
        obj(dependency, "PBXTargetDependency", target=target_ids[other])
    fields = {"buildPhases": [phase], "dependencies": dependencies, "name": item["name"],
              "productName": item["name"], "productType": item["type"]}
    if item["owns"]:
        fields["fileSystemSynchronizedGroups"] = [folder_ids[path] for path in item["owns"]]
    if item["settings"]:
        configs, config = ident("CFL"), ident("CFG")
        obj(config, "XCBuildConfiguration", buildSettings=item["settings"], name="Debug")
        obj(configs, "XCConfigurationList", buildConfigurations=[config], defaultConfigurationName="Debug")
        fields["buildConfigurationList"] = configs
    obj(tid, "PBXNativeTarget", **fields)


def xcode_project(targets: Iterable[Dict], folders: Iterable[Dict] = (), references: Iterable[Dict] = ()) -> str:
    """The project.pbxproj of the targets (target) and synchronized folders (folder); references adds raw
    PBXFileReference fields ({"id", "path", "sourceTree"}) that the first target compiles"""
    targets, folders, references = list(targets), list(folders), list(references)
    builder = _Objects()
    ident = builder.ident
    target_ids = {item["name"]: ident("TGT") for item in targets}
    folder_ids = {item["path"]: ident("SYN") for item in folders}
    main_children, file_refs, raw_refs = _file_references(builder, targets, references)
    _folders(builder, folders, target_ids, folder_ids, main_children)
    builder.obj("MAIN", "PBXGroup", children=main_children, sourceTree="<group>")
    for position, item in enumerate(targets):
        _native_target(builder, position, item, target_ids, folder_ids, file_refs, raw_refs)
    builder.obj("PROJECT", "PBXProject", mainGroup="MAIN", projectDirPath="", projectRoot="",
                targets=[target_ids[item["name"]] for item in targets])
    return ("// !$*UTF8*$!\n{\n\tarchiveVersion = 1;\n\tclasses = {\n\t};\n\tobjectVersion = 77;\n\tobjects = {\n\n"
            + "".join(builder.objects) + "\t};\n\trootObject = PROJECT /* Project object */;\n}\n")
