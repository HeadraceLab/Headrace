"""The cells of the table of tests/test_written_paths_one_rule.py whose answer differs from main 60129f6f, with main's
answer (K2 line 3), by kind: {"site|directory": {the text: the places it named on main}}. The answer now is that of the
oracle (tests/_written_paths.expected).

This is the written list of what the line moves, from which docs/CHANGELOG.md is written. A cell of the table that is
red on main and is not here is a move nobody listed."""
from typing import Dict, Tuple

Rows = Dict[str, Dict[str, Tuple[str, ...]]]

# A text absolute as written named a place, and names nothing now. What stood on it goes, and a finding that rested on
# that with it. A finding can appear too: an import left without its file can count as one of an outside package, which
# forbidden_packages judges, and a file can lose the module or the mark as test code that such a path gave it
NOTHING_NOW: Rows = {
    "Package.swift sources|P": {
        "/etc": ("etc",), "//etc": ("etc",), "/": ("",), "\\etc": ("P/etc",), "\\\\srv\\x": ("P/srv/x",),
        "\\": ("P",), "C:/x": ("P/C:/x",), "C:\\x": ("P/C:/x",), "C:x": ("P/C:x",), "c:/x": ("P/c:/x",),
        "/C:/x": ("C:/x",), "/\\x": ("x",)},
    "Package.swift sources|D/P": {
        "/etc": ("etc",), "//etc": ("etc",), "/": ("",), "\\etc": ("D/P/etc",), "\\\\srv\\x": ("D/P/srv/x",),
        "\\": ("D/P",), "C:/x": ("D/P/C:/x",), "C:\\x": ("D/P/C:/x",), "C:x": ("D/P/C:x",), "c:/x": ("D/P/c:/x",),
        "/C:/x": ("C:/x",), "/\\x": ("x",)},
    "Package.swift .package(path:)|root": {
        "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "Package.swift .package(path:)|D": {
        "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "Xcode file|root": {
        "\\etc": ("\\etc.swift",), "\\\\srv\\x": ("\\\\srv\\x.swift",), "C:/x": ("C:/x.swift",),
        "C:\\x": ("C:\\x.swift",), "C:x": ("C:x.swift",), "c:/x": ("c:/x.swift",)},
    "Xcode file|D": {
        "\\etc": ("D/\\etc.swift",), "\\\\srv\\x": ("D/\\\\srv\\x.swift",), "C:/x": ("D/C:/x.swift",),
        "C:\\x": ("D/C:\\x.swift",), "C:x": ("D/C:x.swift",), "c:/x": ("D/c:/x.swift",)},
    "Xcode file|G": {
        "\\etc": ("G/\\etc.swift",), "\\\\srv\\x": ("G/\\\\srv\\x.swift",), "C:/x": ("G/C:/x.swift",),
        "C:\\x": ("G/C:\\x.swift",), "C:x": ("G/C:x.swift",), "c:/x": ("G/c:/x.swift",)},
    "Xcode file|D/G": {
        "\\etc": ("D/G/\\etc.swift",), "\\\\srv\\x": ("D/G/\\\\srv\\x.swift",), "C:/x": ("D/G/C:/x.swift",),
        "C:\\x": ("D/G/C:\\x.swift",), "C:x": ("D/G/C:x.swift",), "c:/x": ("D/G/c:/x.swift",)},
    "Xcode group|root": {
        "\\etc": ("\\etc",), "\\\\srv\\x": ("\\\\srv\\x",), "\\": ("\\",), "C:/x": ("C:/x",), "C:\\x": ("C:\\x",),
        "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "Xcode group|D": {
        "\\etc": ("D/\\etc",), "\\\\srv\\x": ("D/\\\\srv\\x",), "\\": ("D/\\",), "C:/x": ("D/C:/x",),
        "C:\\x": ("D/C:\\x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "Xcode group|G": {
        "\\etc": ("G/\\etc",), "\\\\srv\\x": ("G/\\\\srv\\x",), "\\": ("G/\\",), "C:/x": ("G/C:/x",),
        "C:\\x": ("G/C:\\x",), "C:x": ("G/C:x",), "c:/x": ("G/c:/x",)},
    "Xcode group|D/G": {
        "\\etc": ("D/G/\\etc",), "\\\\srv\\x": ("D/G/\\\\srv\\x",), "\\": ("D/G/\\",), "C:/x": ("D/G/C:/x",),
        "C:\\x": ("D/G/C:\\x",), "C:x": ("D/G/C:x",), "c:/x": ("D/G/c:/x",)},
    "Xcode synchronized folder|root": {
        "\\etc": ("\\etc",), "\\\\srv\\x": ("\\\\srv\\x",), "\\": ("\\",), "C:/x": ("C:/x",), "C:\\x": ("C:\\x",),
        "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "Xcode synchronized folder|D": {
        "\\etc": ("D/\\etc",), "\\\\srv\\x": ("D/\\\\srv\\x",), "\\": ("D/\\",), "C:/x": ("D/C:/x",),
        "C:\\x": ("D/C:\\x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "Xcode synchronized folder|G": {
        "\\etc": ("G/\\etc",), "\\\\srv\\x": ("G/\\\\srv\\x",), "\\": ("G/\\",), "C:/x": ("G/C:/x",),
        "C:\\x": ("G/C:\\x",), "C:x": ("G/C:x",), "c:/x": ("G/c:/x",)},
    "Xcode synchronized folder|D/G": {
        "\\etc": ("D/G/\\etc",), "\\\\srv\\x": ("D/G/\\\\srv\\x",), "\\": ("D/G/\\",), "C:/x": ("D/G/C:/x",),
        "C:\\x": ("D/G/C:\\x",), "C:x": ("D/G/C:x",), "c:/x": ("D/G/c:/x",)},
    "Xcode projectDirPath|root": {
        "\\etc": ("\\etc",), "\\\\srv\\x": ("\\\\srv\\x",), "\\": ("\\",), "C:/x": ("C:/x",), "C:\\x": ("C:\\x",),
        "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "Xcode projectDirPath|D": {
        "\\etc": ("D/\\etc",), "\\\\srv\\x": ("D/\\\\srv\\x",), "\\": ("D/\\",), "C:/x": ("D/C:/x",),
        "C:\\x": ("D/C:\\x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "tsconfig references|root": {
        "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "tsconfig references|D": {
        "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "tsconfig baseUrl|root": {
        "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "tsconfig baseUrl|D": {
        "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "tsconfig paths|root": {
        "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "tsconfig paths|D": {
        "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "JavaScript import below baseUrl|D": {
        "\\etc": ("D/etc",), "\\\\srv\\x": ("D/srv/x",), "\\": ("D",)},
    "JavaScript import through paths|D": {
        "\\etc": ("D/etc",), "\\\\srv\\x": ("D/srv/x",), "\\": ("D",)},
    "JavaScript import of a workspace package|root": {
        "\\etc": ("\\etc",), "\\\\srv\\x": ("\\\\srv\\x",), "\\": ("\\",)},
    "workspace glob|root": {
        "\\etc": ("\\etc",), "\\\\srv\\x": ("\\\\srv\\x",), "\\": ("\\",), "C:/x": ("C:/x",), "C:\\x": ("C:\\x",),
        "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "csproj ProjectReference|root": {
        "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "csproj ProjectReference|D": {
        "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "csproj Compile Include|root": {
        "/": ("",), "\\": ("",), "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "csproj Compile Include|D": {
        "/": ("D",), "\\": ("D",), "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "csproj Compile Include with a tail|root": {
        "/": ("",), "\\": ("",), "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "csproj Compile Include with a tail|D": {
        "/": ("D",), "\\": ("D",), "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "composer.json psr-4|root": {
        "/": ("",), "\\": ("",), "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "composer.json psr-4|D": {
        "/": ("",), "\\": ("",), "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "composer.json classmap|root": {
        "/": ("",), "\\": ("",), "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "composer.json classmap|D": {
        "/": ("",), "\\": ("",), "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "composer.json path repository|root": {
        "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "composer.json path repository|D": {
        "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "PHP include|root": {
        "/etc": ("etc.php",), "//etc": ("etc.php",), "/": ("",), "\\etc": ("etc.php",), "\\\\srv\\x": ("srv/x.php",),
        "\\": ("",), "C:/x": ("C:/x.php",), "C:\\x": ("C:/x.php",), "C:x": ("C:x.php",), "c:/x": ("c:/x.php",),
        "/C:/x": ("C:/x.php",), "/\\x": ("x.php",)},
    "PHP include|D": {
        "/etc": ("etc.php",), "//etc": ("etc.php",), "/": ("",), "\\etc": ("D/etc.php",),
        "\\\\srv\\x": ("D/srv/x.php",), "\\": ("D",), "C:/x": ("D/C:/x.php",), "C:\\x": ("D/C:/x.php",),
        "C:x": ("D/C:x.php",), "c:/x": ("D/c:/x.php",), "/C:/x": ("C:/x.php",), "/\\x": ("x.php",)},
    "C++ include beside the includer|root": {
        "/etc": ("etc.h",), "//etc": ("etc.h",), "\\etc": ("etc.h",), "\\\\srv\\x": ("srv/x.h",), "C:/x": ("C:/x.h",),
        "C:\\x": ("C:/x.h",), "C:x": ("C:x.h",), "c:/x": ("c:/x.h",), "/C:/x": ("C:/x.h",), "/\\x": ("x.h",)},
    "C++ include beside the includer|D": {
        "/etc": ("etc.h",), "//etc": ("etc.h",), "\\etc": ("D/etc.h",), "\\\\srv\\x": ("D/srv/x.h",),
        "C:/x": ("D/C:/x.h",), "C:\\x": ("D/C:/x.h",), "C:x": ("D/C:x.h",), "c:/x": ("D/c:/x.h",),
        "/C:/x": ("C:/x.h",), "/\\x": ("x.h",)},
    "C++ include through the roots|inc": {
        "C:/x": ("inc/C:/x.h",), "C:x": ("inc/C:x.h",), "c:/x": ("inc/c:/x.h",), "/C:/x": ("C:/x.h",),
        "/\\x": ("x.h",)},
    "C++ include through the roots|D/inc": {
        "C:/x": ("D/inc/C:/x.h",), "C:x": ("D/inc/C:x.h",), "c:/x": ("D/inc/c:/x.h",), "/C:/x": ("C:/x.h",),
        "/\\x": ("x.h",)},
    "C++ include by the end of a path|v": {
        "C:/x": ("v/C:/x.h",), "C:x": ("v/C:x.h",), "c:/x": ("v/c:/x.h",)},
    "R source()|root": {
        "C:/x": ("C:/x.R",), "C:\\x": ("C:/x.R",), "C:x": ("C:x.R",), "c:/x": ("c:/x.R",)},
    "R source()|D": {
        "C:/x": ("D/C:/x.R",), "C:\\x": ("D/C:/x.R",), "C:x": ("D/C:x.R",), "c:/x": ("D/c:/x.R",)},
    "Cargo.toml lib path|root": {
        "/etc": ("etc.rs",), "//etc": ("etc.rs",), "\\etc": ("etc.rs",), "\\\\srv\\x": ("srv/x.rs",),
        "C:/x": ("C:/x.rs",), "C:\\x": ("C:/x.rs",), "C:x": ("C:x.rs",), "c:/x": ("c:/x.rs",), "/C:/x": ("C:/x.rs",),
        "/\\x": ("x.rs",)},
    "Cargo.toml lib path|D": {
        "/etc": ("etc.rs",), "//etc": ("etc.rs",), "\\etc": ("D/etc.rs",), "\\\\srv\\x": ("D/srv/x.rs",),
        "\\": ("D",), "C:/x": ("D/C:/x.rs",), "C:\\x": ("D/C:/x.rs",), "C:x": ("D/C:x.rs",), "c:/x": ("D/c:/x.rs",),
        "/C:/x": ("C:/x.rs",), "/\\x": ("x.rs",)},
    "Cargo.toml path dependency|root": {
        "/etc": ("etc",), "//etc": ("etc",), "/": ("",), "\\etc": ("etc",), "\\\\srv\\x": ("srv/x",), "\\": ("",),
        "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",), "/C:/x": ("C:/x",), "/\\x": ("x",)},
    "Cargo.toml path dependency|D": {
        "/etc": ("etc",), "//etc": ("etc",), "/": ("",), "\\etc": ("D/etc",), "\\\\srv\\x": ("D/srv/x",),
        "\\": ("D",), "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",),
        "/C:/x": ("C:/x",), "/\\x": ("x",)},
    "Cargo.toml target path of the module index|root": {
        "/etc": ("etc.rs",), "//etc": ("etc.rs",), "/": ("",), "\\etc": ("etc.rs",), "\\\\srv\\x": ("srv/x.rs",),
        "\\": ("",), "C:/x": ("C:/x.rs",), "C:\\x": ("C:/x.rs",), "C:x": ("C:x.rs",), "c:/x": ("c:/x.rs",),
        "/C:/x": ("C:/x.rs",), "/\\x": ("x.rs",)},
    "Cargo.toml target path of the module index|D": {
        "/etc": ("etc.rs",), "//etc": ("etc.rs",), "/": ("",), "\\etc": ("D/etc.rs",), "\\\\srv\\x": ("D/srv/x.rs",),
        "\\": ("D",), "C:/x": ("D/C:/x.rs",), "C:\\x": ("D/C:/x.rs",), "C:x": ("D/C:x.rs",), "c:/x": ("D/c:/x.rs",),
        "/C:/x": ("C:/x.rs",), "/\\x": ("x.rs",)},
    "Cargo.toml members|root": {
        "/etc": ("etc",), "//etc": ("etc",), "\\etc": ("etc",), "\\\\srv\\x": ("srv/x",), "C:/x": ("C:/x",),
        "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",), "/C:/x": ("C:/x",), "/\\x": ("x",)},
    "Cargo.toml members|D": {
        "/etc": ("D/etc",), "//etc": ("D/etc",), "\\etc": ("D/etc",), "\\\\srv\\x": ("D/srv/x",), "C:/x": ("D/C:/x",),
        "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",), "/C:/x": ("D/C:/x",), "/\\x": ("D/x",)},
    "#[path] of the crate model|root": {
        "/etc": ("etc.rs",), "//etc": ("etc.rs",), "/": ("",), "\\etc": ("etc.rs",), "\\\\srv\\x": ("srv/x.rs",),
        "\\": ("",), "C:/x": ("C:/x.rs",), "C:\\x": ("C:/x.rs",), "C:x": ("C:x.rs",), "c:/x": ("c:/x.rs",),
        "/C:/x": ("C:/x.rs",), "/\\x": ("x.rs",)},
    "#[path] of the crate model|D": {
        "/etc": ("etc.rs",), "//etc": ("etc.rs",), "/": ("",), "\\etc": ("etc.rs",), "\\\\srv\\x": ("srv/x.rs",),
        "\\": ("",), "C:/x": ("D/C:/x.rs",), "C:\\x": ("D/C:/x.rs",), "C:x": ("D/C:x.rs",), "c:/x": ("D/c:/x.rs",),
        "/C:/x": ("C:/x.rs",), "/\\x": ("x.rs",)},
    "#[path] of the module map|root": {
        "C:/x": ("C:/x.rs",), "C:\\x": ("C:/x.rs",), "C:x": ("C:x.rs",), "c:/x": ("c:/x.rs",)},
    "#[path] of the module map|D": {
        "C:/x": ("D/C:/x.rs",), "C:\\x": ("D/C:/x.rs",), "C:x": ("D/C:x.rs",), "c:/x": ("D/c:/x.rs",)},
    "r.entry_points of the globals|root": {
        "C:/x": ("C:/x.R",), "C:\\x": ("C:/x.R",), "C:x": ("C:x.R",), "c:/x": ("c:/x.R",)},
}

# The same at the sites where the path held findings back: a lint allowed on the way to a file, a file name that is not
# checked, a file declared for the rule of ancestor modules, an entry point of the r section that is there or that may
# call source(). A finding can appear (a naming finding, a file cycle, an entry point that does not exist)
HOLDS_NOTHING_BACK: Rows = {
    "Cargo.toml target path of the naming check|root": {
        "C:/x": ("C:/x.rs",), "C:\\x": ("C:/x.rs",), "C:x": ("C:x.rs",), "c:/x": ("c:/x.rs",)},
    "Cargo.toml lib path of the chain of lints|D": {
        "/etc": ("D/etc.rs",), "//etc": ("D/etc.rs",), "\\etc": ("D/etc.rs",), "\\\\srv\\x": ("D/srv/x.rs",),
        "C:/x": ("D/C:/x.rs",), "C:\\x": ("D/C:/x.rs",), "C:x": ("D/C:x.rs",), "c:/x": ("D/c:/x.rs",),
        "/C:/x": ("D/C:/x.rs",), "/\\x": ("D/x.rs",)},
    "#[path] of the chain of lints|D": {
        "C:/x": ("D/C:/x.rs",), "C:\\x": ("D/C:/x.rs",), "C:x": ("D/C:x.rs",), "c:/x": ("D/c:/x.rs",)},
    "#[path] of the ancestor rule|root": {
        "\\etc": ("\\etc.rs", "lib/\\etc.rs"), "\\\\srv\\x": ("\\\\srv\\x.rs", "lib/\\\\srv\\x.rs"),
        "\\": ("\\", "lib/\\"), "C:/x": ("C:/x.rs", "lib/C:/x.rs"), "C:\\x": ("C:\\x.rs", "lib/C:\\x.rs"),
        "C:x": ("C:x.rs", "lib/C:x.rs"), "c:/x": ("c:/x.rs", "lib/c:/x.rs")},
    "#[path] of the ancestor rule|D": {
        "\\etc": ("D/\\etc.rs", "D/lib/\\etc.rs"), "\\\\srv\\x": ("D/\\\\srv\\x.rs", "D/lib/\\\\srv\\x.rs"),
        "\\": ("D/\\", "D/lib/\\"), "C:/x": ("D/C:/x.rs", "D/lib/C:/x.rs"), "C:\\x": ("D/C:\\x.rs", "D/lib/C:\\x.rs"),
        "C:x": ("D/C:x.rs", "D/lib/C:x.rs"), "c:/x": ("D/c:/x.rs", "D/lib/c:/x.rs")},
    "r.entry_points|root": {
        "/etc": ("etc.R",), "//etc": ("etc.R",), "\\etc": ("\\etc.R",), "\\\\srv\\x": ("\\\\srv\\x.R",),
        "\\": ("\\",), "C:/x": ("C:/x.R",), "C:\\x": ("C:\\x.R",), "C:x": ("C:x.R",), "c:/x": ("c:/x.R",),
        "/C:/x": ("C:/x.R",), "/\\x": ("\\x.R",), "../C:/x": ("../C:/x.R",), "../x": ("../x.R",),
        "../../x": ("../../x.R",)},
    "r.entry_points of source()|root": {
        "\\etc": ("\\etc.R",), "\\\\srv\\x": ("\\\\srv\\x.R",), "\\": ("\\",), "C:/x": ("C:/x.R",),
        "C:\\x": ("C:\\x.R",), "C:x": ("C:x.R",), "c:/x": ("c:/x.R",)},
}

# The same at the sites that say what to leave out: the text left out what it named, and leaves nothing out now. Those
# files are read, so a finding can appear (an Xcode exception that ADDS a file to a target takes that file away instead)
LEAVES_NOTHING_OUT: Rows = {
    "Package.swift exclude|P": {
        "/etc": ("etc",), "//etc": ("etc",), "/": ("",), "\\etc": ("P/etc",), "\\\\srv\\x": ("P/srv/x",),
        "\\": ("P",), "C:/x": ("P/C:/x",), "C:\\x": ("P/C:/x",), "C:x": ("P/C:x",), "c:/x": ("P/c:/x",),
        "/C:/x": ("C:/x",), "/\\x": ("x",)},
    "Package.swift exclude|D/P": {
        "/etc": ("etc",), "//etc": ("etc",), "/": ("",), "\\etc": ("D/P/etc",), "\\\\srv\\x": ("D/P/srv/x",),
        "\\": ("D/P",), "C:/x": ("D/P/C:/x",), "C:\\x": ("D/P/C:/x",), "C:x": ("D/P/C:x",), "c:/x": ("D/P/c:/x",),
        "/C:/x": ("C:/x",), "/\\x": ("x",)},
    "Xcode membership exception|root": {
        "\\etc": ("\\etc",), "\\\\srv\\x": ("\\\\srv\\x",), "\\": ("\\",), "C:/x": ("C:/x",), "C:\\x": ("C:\\x",),
        "C:x": ("C:x",), "c:/x": ("c:/x",), "/C:/x": ("C:/x",), "/\\x": ("\\x",)},
    "workspace glob with !|root": {
        "\\etc": ("\\etc",), "\\\\srv\\x": ("\\\\srv\\x",), "\\": ("\\",), "C:/x": ("C:/x",), "C:\\x": ("C:\\x",),
        "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "csproj Compile Remove|root": {
        "/": ("",), "\\": ("",), "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "csproj Compile Remove|D": {
        "/": ("D",), "\\": ("D",), "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "csproj Compile Remove with a tail|root": {
        "/": ("",), "\\": ("",), "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "csproj Compile Remove with a tail|D": {
        "/": ("D",), "\\": ("D",), "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "composer.json exclude-from-classmap|root": {
        "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",), "/C:/x": ("C:/x",)},
    "composer.json exclude-from-classmap|D": {
        "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",), "/C:/x": ("D/C:/x",)},
    "Cargo.toml exclude|root": {
        "/etc": ("etc",), "//etc": ("etc",), "\\etc": ("etc",), "\\\\srv\\x": ("srv/x",), "C:/x": ("C:/x",),
        "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",), "/C:/x": ("C:/x",), "/\\x": ("x",)},
    "Cargo.toml exclude|D": {
        "/etc": ("D/etc",), "//etc": ("D/etc",), "\\etc": ("D/etc",), "\\\\srv\\x": ("D/srv/x",), "C:/x": ("D/C:/x",),
        "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",), "/C:/x": ("D/C:/x",), "/\\x": ("D/x",)},
}

# The reader turns to another directory: the targets of paths beside a baseUrl that names nothing to that of the
# tsconfig.json, a Swift target to its default one. Findings of the first place go, and can appear in the second
ELSEWHERE_NOW: Rows = {
    "Package.swift path|root": {
        "/etc": ("etc",), "//etc": ("etc",), "/": ("",), "\\etc": ("etc",), "\\\\srv\\x": ("srv/x",), "\\": ("",),
        "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",), "/C:/x": ("C:/x",), "/\\x": ("x",)},
    "Package.swift path|D": {
        "/etc": ("etc",), "//etc": ("etc",), "/": ("",), "\\etc": ("D/etc",), "\\\\srv\\x": ("D/srv/x",),
        "\\": ("D",), "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",),
        "/C:/x": ("C:/x",), "/\\x": ("x",)},
    "tsconfig paths beside a baseUrl|root": {
        "C:/x": ("C:/x",), "C:\\x": ("C:/x",), "C:x": ("C:x",), "c:/x": ("c:/x",)},
    "tsconfig paths beside a baseUrl|D": {
        "C:/x": ("D/C:/x",), "C:\\x": ("D/C:/x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
}

# The import names another file: past a main, module or exports target that names nothing it is tried as the package's
# src/index, then index (the first is the answer now). Findings go with the first edge, and can appear with the second
ANOTHER_FILE_NOW: Rows = {
    "package.json main|D": {
        "\\etc": ("D/\\etc",), "\\\\srv\\x": ("D/\\\\srv\\x",), "\\": ("D/\\",), "C:/x": ("D/C:/x",),
        "C:\\x": ("D/C:\\x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "package.json main|D/E": {
        "\\etc": ("D/E/\\etc",), "\\\\srv\\x": ("D/E/\\\\srv\\x",), "\\": ("D/E/\\",), "C:/x": ("D/E/C:/x",),
        "C:\\x": ("D/E/C:\\x",), "C:x": ("D/E/C:x",), "c:/x": ("D/E/c:/x",)},
    "package.json exports|D": {
        "\\etc": ("D/\\etc",), "\\\\srv\\x": ("D/\\\\srv\\x",), "\\": ("D/\\",), "C:/x": ("D/C:/x",),
        "C:\\x": ("D/C:\\x",), "C:x": ("D/C:x",), "c:/x": ("D/c:/x",)},
    "package.json exports|D/E": {
        "\\etc": ("D/E/\\etc",), "\\\\srv\\x": ("D/E/\\\\srv\\x",), "\\": ("D/E/\\",), "C:/x": ("D/E/C:/x",),
        "C:\\x": ("D/E/C:\\x",), "C:x": ("D/E/C:x",), "c:/x": ("D/E/c:/x",)},
}

# The chain of lints follows what main refused: a path that is not absolute as written and comes to a name like a drive.
# Main named nothing in these cells. A finding can go, by an allow the chain now reaches, and can appear. And an entry
# point of the r section is found where the way to it leads through a directory that is not there: its finding goes
READ_NOW: Rows = {
    "Cargo.toml lib path of the chain of lints|root": {
        "./C:/x": (), "a/../C:/x": (), "./a:b": (), "1:x": (), "1:/x": ()},
    "Cargo.toml lib path of the chain of lints|D": {
        "../C:/x": ()},
    "#[path] of the chain of lints|root": {
        "./C:/x": (), "a/../C:/x": (), "./a:b": (), "1:x": (), "1:/x": ()},
    "#[path] of the chain of lints|D": {
        "../C:/x": ()},
    "r.entry_points|root": {
        "a/../C:/x": ()},
}

MOVES: Rows = {}
for _kind in (NOTHING_NOW, HOLDS_NOTHING_BACK, LEAVES_NOTHING_OUT, ELSEWHERE_NOW, ANOTHER_FILE_NOW, READ_NOW):
    for _site, _rows in _kind.items():
        MOVES.setdefault(_site, {}).update(_rows)
