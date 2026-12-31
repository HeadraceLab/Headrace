"""The shared header of the Xcode project file reader tests: the product types, the expected empty reads, and
the builders of project.pbxproj text (split out of tests/test_swift_xcode.py, whose docstring describes the
reader; tests/test_swift_xcode_wwdc.py and tests/test_swift_xcode_phases.py use them too)."""
import re

APP = "com.apple.product-type.application"
FRAMEWORK = "com.apple.product-type.framework"
UNIT = "com.apple.product-type.bundle.unit-test"
UI = "com.apple.product-type.bundle.ui-testing"
EXTENSION = "com.apple.product-type.app-extension"
XPC = "com.apple.product-type.xpc-service"
NOTHING = {"targets": {}}
# A read stopped by a budget: no targets, and a mark the module model logs a warning for
OVER = {"targets": {}, "over_budget": True}


# ---------- building project files ----------

def _value(value) -> str:
    if isinstance(value, (list, tuple)):
        return "(" + "".join(_value(item) + ", " for item in value) + ")"
    if isinstance(value, dict):
        return "{" + "".join(f"{key} = {_value(item)}; " for key, item in value.items()) + "}"
    text = str(value)
    if re.fullmatch(r"[A-Za-z0-9_.]+(?:/[A-Za-z0-9_.]+)*", text):
        return text
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _object(ident: str, isa: str, **fields) -> str:
    return f"\t\t{ident} /* {isa} */ = {_value({'isa': isa, **fields})};\n"


def _file(*objects: str, root: str = "PROJECT") -> str:
    return ("// !$*UTF8*$!\n{\n\tarchiveVersion = 1;\n\tclasses = {\n\t};\n\tobjectVersion = 56;\n\tobjects = {\n\n"
            + "".join(objects) + "\t};\n\trootObject = " + root + " /* Project object */;\n}\n")


def _project(targets, main="MAIN", ident="PROJECT", configs=None, **fields) -> str:
    if configs is not None:
        fields["buildConfigurationList"] = configs
    return _object(ident, "PBXProject", attributes={"LastUpgradeCheck": 1500}, mainGroup=main, projectDirPath="",
                   projectRoot="", targets=list(targets), **fields)


def _target(ident, name=None, product_type=APP, phases=(), dependencies=(), groups=None, configs=None, isa=None):
    fields = {"buildPhases": list(phases), "buildRules": [], "dependencies": list(dependencies)}
    if configs is not None:
        fields["buildConfigurationList"] = configs
    if groups is not None:
        fields["fileSystemSynchronizedGroups"] = list(groups)
    if name is not None:
        fields["name"] = name
        fields["productName"] = name
    if product_type is not None:
        fields["productType"] = product_type
    return _object(ident, isa or "PBXNativeTarget", **fields)


def _group(ident, children, path=None, name=None, tree="<group>", isa="PBXGroup") -> str:
    fields = {"children": list(children)}
    if name is not None:
        fields["name"] = name
    if path is not None:
        fields["path"] = path
    fields["sourceTree"] = tree
    return _object(ident, isa, **fields)


def _ref(ident, path=None, name=None, tree="<group>") -> str:
    fields = {"lastKnownFileType": "sourcecode.swift"}
    if name is not None:
        fields["name"] = name
    if path is not None:
        fields["path"] = path
    fields["sourceTree"] = tree
    return _object(ident, "PBXFileReference", **fields)


def _build(ident, ref) -> str:
    return _object(ident, "PBXBuildFile", fileRef=ref)


def _sources(ident, build_files) -> str:
    return _object(ident, "PBXSourcesBuildPhase", buildActionMask=2147483647, files=list(build_files),
                   runOnlyForDeploymentPostprocessing=0)


def _configs(ident, *configurations) -> str:
    return _object(ident, "XCConfigurationList", buildConfigurations=list(configurations),
                   defaultConfigurationIsVisible=0, defaultConfigurationName="Release")


def _config(ident, name="Debug", **settings) -> str:
    return _object(ident, "XCBuildConfiguration", buildSettings=settings, name=name)


def _listed(ref_ids, phase="PHASE", prefix="BF") -> list:
    """the build files of a Sources phase listing each reference once"""
    builds = [_build(f"{prefix}{number}", ref) for number, ref in enumerate(ref_ids)]
    return builds + [_sources(phase, [f"{prefix}{number}" for number in range(len(ref_ids))])]


def _app(*refs, path=None) -> str:
    """one app target compiling the given (ident, path) references from the main group"""
    objects = [_project(["APP"]), _target("APP", "App", phases=["PHASE"]),
               _group("MAIN", [ident for ident, _ in refs], path=path)]
    objects += [_ref(ident, file) for ident, file in refs]
    return _file(*objects, *_listed([ident for ident, _ in refs]))


def _files(found, target="App"):
    return found["targets"][target]["files"]
