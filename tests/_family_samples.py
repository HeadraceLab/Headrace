"""One small source file per language family, for the conformance test of the model (test_config_family_model.py):
each holds what the checks of its family read (a file name, a class, a function long enough to measure with a nested
one where the family has them, a constant, a dangerous call, the marker zzmarker, and the family's own kinds of name),
named against every style; the copies give the duplicate-name checks a name declared twice."""
from cycle_projects import probe

# The language each family is represented by, and its sample file
SAMPLES = {
    "python": ("python", "src/py/sample_file.py",
               "import os\nfrom base import BaseThing\n\nbad_Constant = 1\nzzmarker = 2\n\n\n"
               "class sample_class(BaseThing):\n    def BadMethod(self):\n        return eval('1')\n\n"
               "    def other(self):\n        return 2\n\n\n"
               "def Bad_Function(a):\n    def Inner_fn():\n        return a\n    b = a + 1\n    return Inner_fn() + b\n\n\n"
               "def setup():\n    return 1\n"),
    "js": ("javascript", "web/sample_file.js",
           "const bad_Constant = 1;\nconst MAX_ITEMS = 3;\nconst zzmarker = 2;\nclass sample_class {}\n"
           "function Bad_Function(a) {\n  function Inner_fn() { return a; }\n  eval('1');\n  return Inner_fn() + a;\n}\n"
           "function setup() { return 1; }\nmodule.exports = { Bad_Function, sample_class, zzmarker, setup };\n"),
    "go": ("go", "svc/sample_file.go",
           "package svc\n\nimport \"os/exec\"\n\nconst bad_Constant = 1\n\ntype sample_type struct{}\n\n"
           "var zzmarker = 2\n\nfunc Bad_Function(a int) int {\n\texec.Command(\"sh\", \"-c\", \"ls\")\n\tb := a + 1\n\treturn b\n}\n\n"
           "func New() int {\n\treturn 1\n}\n"),
    "jvm": ("java", "jv/src/main/java/com/ex/sample_file.java",
            "package com.ex;\n\npublic class sample_class {\n    public static final int bad_Constant = 1;\n    int zzmarker = 2;\n"
            "    public int Bad_Function(int a) throws Exception {\n        Runtime.getRuntime().exec(\"zzmarker\");\n"
            "        int b = a + 1;\n        return b;\n    }\n}\n"),
    "rust": ("rust", "rs/src/sample_file.rs",
             "const bad_Constant: i32 = 1;\npub struct sample_type;\npub fn Bad_Function(a: i32) -> i32 {\n"
             "    let zzmarker = a + 1;\n    std::process::Command::new(\"sh\").arg(\"-c\").arg(\"ls\");\n    zzmarker\n}\n"),
    "php": ("php", "ph/sample_file.php",
            "<?php\nconst bad_Constant = 1;\nclass sample_class {\n    public function Bad_Function($a) {\n"
            "        $zzmarker = $a + 1;\n        eval('1');\n        return $zzmarker;\n    }\n}\nenum sample_enum {\n"
            "    case bad_case;\n}\n"),
    "csharp": ("csharp", "cs/sample_file.cs",
               "using System.Diagnostics;\nnamespace Ex {\n    public class sample_class {\n        public const int bad_Constant = 1;\n        int zzmarker = 2;\n"
               "        public int Bad_Function(int a) {\n            int b = a + 1;\n"
               "            Process.Start(\"cmd.exe\", \"/c dir\");\n            return b;\n        }\n    }\n}\n"),
    "swift": ("swift", "sw/sample_file.swift",
              "import Darwin\n\nlet bad_Constant = 1\nlet zzmarker = 2\nclass sample_class {\n    func Bad_Function(a: Int) -> Int {\n"
              "        let b = a + 1\n        system(\"ls\")\n        return b\n    }\n}\n"),
    "cpp": ("cpp", "cc/sample_file.cpp",
            "#define bad_macro 1\nnamespace BadNs {\nconst int bad_Constant = 1;\nclass sample_class {};\n"
            "int zzmarker = 2;\nint Bad_Function(int a) {\n    int b = a + 1;\n    system(\"ls\");\n    return b;\n}\n}\n"),
    "r": ("r", "rr/R/sample_file.R",
          "badVar <- list(a = 1)\nzzmarker <- 2\nsample_class <- setRefClass(\"sample_class\")\n"
          "Bad_Function <- function(a) {\n  b <- a + undefined_global\n  eval(parse(text = '1'))\n  b\n}\n"
          "make_counter <- function() {\n  count <- 0\n  function() {\n    count <<- count + 1\n  }\n}\n"),
}

# The manifest of the R sample's package
R_DESCRIPTION = ("rr/DESCRIPTION", "Package: rr\nVersion: 0.1\n")

# A second file of the same names in another directory, for the duplicate-name checks
COPIES = {
    "src/py2/sample_copy.py": "def Bad_Function(a):\n    return a\n\n\ndef setup():\n    return 2\n",
    "web2/sample_copy.js": "function Bad_Function(a) { return a; }\nfunction setup() { return 2; }\n"
                           "module.exports = { Bad_Function, setup };\n",
    "svc2/sample_copy.go": "package svc2\n\nfunc Bad_Function(a int) int {\n\treturn a\n}\n\nfunc New() int {\n\treturn 2\n}\n",
}

LANGUAGES = ",".join(language for language, _, _ in SAMPLES.values())

# A probe of the dependency_cycle finding per family, under cyc/<family>/ (cycle_projects.probe): its files, and the
# path and text of the write that closes a cycle; a check of files on disk never makes the finding, so the probe is a
# check of new code (brief cycle)
CYCLE_PROBES = {family: probe(family, f"cyc/{family}/") for family in SAMPLES}
PROBE_FILES = {rel: text for files, _, _ in CYCLE_PROBES.values() for rel, text in files.items()}


def probe_findings(guard) -> dict:
    """family -> the dependency_cycle findings of its probe's write, as the samples' findings are listed"""
    return {family: sorted((v.type, v.severity, v.message, v.suggestion or "", v.line or 0)
                           for v in guard.check_new_code(rel, text).violations if v.type == "dependency_cycle")
            for family, (_, rel, text) in CYCLE_PROBES.items()}
