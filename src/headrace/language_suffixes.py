"""
Language suffixes - the source file extensions of each language (part of the language table)

The extension constants of the table of languages (languages, language_table): moved here from languages.py, which
re-exports every name, so the table of the rows and the registry can both read them. It depends on nothing.
"""

# Python and JS/TS extensions; Cython (.pyx) is not a code file and is not scanned
PYTHON_SUFFIXES = (".py", ".pyi", ".pyw")
JAVASCRIPT_SUFFIXES = (".js", ".jsx", ".mjs", ".cjs")
TYPESCRIPT_SUFFIXES = (".ts", ".tsx", ".mts", ".cts")
JS_TS_SUFFIXES = JAVASCRIPT_SUFFIXES + TYPESCRIPT_SUFFIXES
# Minified JavaScript (jquery.min.js, bundle.min.mjs) is generated code: it is not scanned and gets no checks
MINIFIED_JS_SUFFIXES = (".min.js", ".min.mjs", ".min.cjs")
# Go is a family of its own: its files are compared and resolved only with other Go files
GO_SUFFIXES = (".go",)
# Rust is a family of its own as well
RUST_SUFFIXES = (".rs",)
# And so is PHP (.phtml, .inc and .php8 are no PHP source files here; a .blade.php template ends in .php)
PHP_SUFFIXES = (".php",)
# And so is C# (.csx scripts and the .cshtml and .razor views are no C# source files here). A C# project file is
# named by its suffix (App.csproj); the scan scope (source_walk) and the project index share the constant
CSHARP_SUFFIXES = (".cs",)
CSPROJ_SUFFIX = ".csproj"
# And so is Swift. .swiftinterface (generated module interfaces), .swiftmodule and .swiftdoc files are no Swift
# sources here; the manifests Package.swift and Package@swift-*.swift end in .swift but are no sources either
# (is_swift_manifest)
SWIFT_SUFFIXES = (".swift",)
SWIFT_MANIFEST = "Package.swift"
SWIFT_MANIFEST_VARIANTS = "Package@swift-*.swift"
# The project file of an .xcodeproj directory, read for its targets by the Swift module model (swift_xcode)
XCODE_PROJECT_FILE = "project.pbxproj"
# And so is C++. Its sources (CPP_SOURCE_SUFFIXES), headers (CPP_HEADER_SUFFIXES), parts (CPP_PART_SUFFIXES: files a
# header includes, never compiled alone) and C++20 module units (CPP_MODULE_SUFFIXES: scanned as sources whose
# export module line names the unit) are all scanned and parsed as C++. No C++ source here: .c (never C++, also
# beside C++ sources), .cu and .cuh (CUDA), .m and .mm (Objective-C and Objective-C++), .mpp. A .C file cannot be
# told from a .c file because extensions are compared in lower case, so it is not scanned (.H is .h)
CPP_SOURCE_SUFFIXES = (".cpp", ".cc", ".cxx", ".c++", ".cp")
CPP_HEADER_SUFFIXES = (".hpp", ".hh", ".hxx", ".h++", ".h")
CPP_PART_SUFFIXES = (".ipp", ".inl", ".tpp", ".tcc")
CPP_MODULE_SUFFIXES = (".cppm", ".ixx")
CPP_SUFFIXES = CPP_SOURCE_SUFFIXES + CPP_HEADER_SUFFIXES + CPP_PART_SUFFIXES + CPP_MODULE_SUFFIXES
# What counts as a C++ source for the detection markers: every C++ suffix but .h (a .h may be C or Objective-C)
CPP_MARKER_SUFFIXES = tuple(suffix for suffix in CPP_SUFFIXES if suffix != ".h")
# The C++ suffixes whose files get no outside-project note in a project of another language (note_suffixes): a .h
# is a C header in a Python C extension or a Go cgo package and an Objective-C header in a Swift application, and a
# part is never compiled alone
CPP_SHARED_SUFFIXES = (".h",) + CPP_PART_SUFFIXES
# Java and Kotlin are one family (jvm), as JavaScript and TypeScript are (js): real JVM projects mix them, so a Java
# or Kotlin project scans and checks both, each file in the language its own extension names. Kotlin scripts (.kts,
# such as build.gradle.kts) are build scripts and configuration, not source files
JVM_SUFFIXES = (".java", ".kt")
# The language each extension names within its family, where a family holds more than one language (JS/TS files are
# labelled by their own suffix tuples)
JVM_LANGUAGE_OF_SUFFIX = {".java": "java", ".kt": "kotlin"}
# And so is R, scripts (R_SOURCE_SUFFIXES) and documents (R_DOCUMENT_SUFFIXES: R Markdown and Quarto, where only the
# R chunks are code; masking_r.r_chunks finds them), compared as written as every suffix is (.RMD is not scanned, like
# .CPP). Only a script confirms or counts the family for detection (family_marker_suffixes); .Rprofile is no source
R_SOURCE_SUFFIXES = (".R", ".r")
R_DOCUMENT_SUFFIXES = (".Rmd", ".rmd", ".qmd")
R_SUFFIXES = R_SOURCE_SUFFIXES + R_DOCUMENT_SUFFIXES
