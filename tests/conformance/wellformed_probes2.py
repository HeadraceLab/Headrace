"""Well-formed probes of the second look of the review of AZL-31 (tools/corpus3.py and corpus4.py): JSX/TSX text with a
lone backtick or /*, #if branches that leave different bracket depths, C# #if false and C++ #if 0 or #if defined(X)
around unbalanced text, #if inside strings and comments, #region, nested #if, #elif chains, TS and Flow casts, PHP ?>
in comments; no note of code that does not close may appear on them (tests/test_unclosed_wellformed.py)"""
P = {}


def add(name, lang, rel, text):
    P[name] = (lang, rel, text)


CS_TAIL = "        public void bad_name() { }\n        public int Total(int[] xs) {\n            int t = 0;\n            foreach (var x in xs) { t += x * 2; }\n            return t;\n        }\n    }\n}\n"
# C# frame rule
add("cs_if_in_verbatim", "csharp", "src/Views/A.cs",
    "namespace App.Views\n{\n    public class A\n    {\n        string s = @\"\n#if X\n{\n#endif\n\";\n" + CS_TAIL)
add("cs_if_in_raw", "csharp", "src/Views/A.cs",
    "namespace App.Views\n{\n    public class A\n    {\n        string s = \"\"\"\n            #if X\n            {\n            #else\n            \"\"\";\n" + CS_TAIL)
add("cs_if_in_comment", "csharp", "src/Views/A.cs",
    "namespace App.Views\n{\n    public class A\n    {\n        /*\n#if X\n        void F() {\n#else\n        */\n" + CS_TAIL)
add("cs_region", "csharp", "src/Views/A.cs",
    "namespace App.Views\n{\n    public class A\n    {\n#region Helpers (part\n        void F() { }\n#endregion\n" + CS_TAIL)
# (cs_nested_if of corpus3.py left out: its text ends one brace short, not well-formed; corpus4's cs_nested_if_fixed
# is the well-formed one)
add("cs_elif_chain", "csharp", "src/Views/A.cs",
    "namespace App.Views\n{\n    public class A\n    {\n#if NET8_0\n        public void M(Span<int> s) {\n#elif NET6_0\n        public void M(int[] s) {\n#elif NETSTANDARD2_0\n        public void M(IList<int> s) {\n#else\n        public void M(object s) {\n#endif\n        }\n" + CS_TAIL)
add("cs_branch_closes_other", "csharp", "src/Views/A.cs",
    "namespace App.Views\n{\n    public class A\n    {\n        void F() {\n#if A\n        }\n        void G() {\n#endif\n        }\n" + CS_TAIL)
add("cs_extern_like", "csharp", "src/Views/A.cs",
    "namespace App.Views\n{\n#if WRAP\n    public static class Outer {\n#endif\n    public class A\n    {\n" + CS_TAIL[:-2] + "#if WRAP\n    }\n#endif\n}\n")
add("cs_first_branch_fewer", "csharp", "src/Views/A.cs",
    "namespace App.Views\n{\n#if A\n    public class A {\n#else\n    public static class Outer { public class A {\n#endif\n" + CS_TAIL[:-2] + "#if !A\n    }\n#endif\n}\n")
add("cs_if_true_false", "csharp", "src/Views/A.cs",
    "namespace App.Views\n{\n    public class A\n    {\n#if false\n        void Old( {\n#endif\n" + CS_TAIL)
add("cs_pragma_define", "csharp", "src/Views/A.cs",
    "#define TRACE\n#nullable enable\nnamespace App.Views\n{\n#pragma warning disable CS0168\n    public class A\n    {\n#line 200 \"x(.cs\"\n#warning don't ship (\n#error it's\n" + CS_TAIL)
# C++ the same, a few
add("cpp_first_branch_fewer", "cpp", "src/views/a.cpp",
    "#if A\nnamespace x {\n#else\nnamespace x { namespace y {\n#endif\nint f() { return 1; }\n}\n#if !A\n}\n#endif\nint Bad_Name() { return 2; }\n")
# extra closer rule on valid code: braces in conditional text that rebalance later
add("cpp_ifdef_extra_close", "cpp", "src/views/a.cpp",
    "namespace a {\nint f() { return 1; }\n#ifdef X\n}\nnamespace b {\n#endif\nint g() { return 2; }\n}\nint Bad_Name() { return 3; }\n")
# comment masking of "code follows": a broken line then only comments / strings that look like comments
add("go_code_after_url", "go", "src/views/a.go",
    "package views\n\nvar s = \"http://x\"\n\nfunc F() {}\n")
# JSX / TSX
add("jsx_backtick_text", "javascript", "src/views/a.jsx",
    "export function Bad_Name() { return 1; }\nexport const A = () => <p>Use a backtick (`) to quote</p>;\nexport function other() { return 2; }\n")
add("jsx_comment_text", "javascript", "src/views/a.jsx",
    "export function Bad_Name() { return 1; }\nexport const A = () => <p>Write /* to start a comment</p>;\nexport function other() { return 2; }\n")
add("jsx_url_text", "javascript", "src/views/a.jsx",
    "export function Bad_Name() { return 1; }\nexport const A = ({ items }) => <ul>{items.map(i => <li>http://{i}</li>)}</ul>;\nexport function other() { return 2; }\n")
add("jsx_in_js_apostrophe", "javascript", "src/views/a.js",
    "import React from 'react';\nexport function Bad_Name() { return 1; }\nexport const A = () => <p>Don't ( worry</p>;\nexport function other() { return 2; }\n")
add("jsx_in_js_backtick", "javascript", "src/views/a.js",
    "import React from 'react';\nexport function Bad_Name() { return 1; }\nexport const A = () => <p>a ` b</p>;\nexport function other() { return 2; }\n")
add("tsx_backtick_text", "typescript", "src/views/a.tsx",
    "export function Bad_Name(): number { return 1; }\nexport const A = () => <p>press ` key</p>;\nexport function other(): number { return 2; }\n")
add("ts_typecast_angle", "typescript", "src/views/a.ts",
    "export function Bad_Name(): number { return 1; }\nconst v = <string>(<unknown>x);\nconst w = <Array<{a: string}>>y;\nexport function other(): number { return 2; }\n")
add("ts_generic_arrow_regex", "typescript", "src/views/a.ts",
    "export const id = <T,>(x: T): T => x;\nexport const r = <RegExp>/\\(/;\nexport function Bad_Name(): number { return 1; }\n")
add("flow_cast_js", "javascript", "src/views/a.js",
    "// @flow\nexport function Bad_Name(x: any): number { return ((x: any): number); }\nconst y = (z: Array<{ a: string }>);\nexport function other(): number { return 2; }\n")
add("flow_jsx_text", "javascript", "src/views/a.js",
    "// @flow\nimport * as React from 'react';\ntype Props = {| name: string |};\nexport function Bad_Name(p: Props): React.Node { return <p>it's {p.name} ` </p>; }\nexport function other(): number { return 2; }\n")
# PHP: ?> inside a line comment ends PHP mode
add("php_close_in_line_comment", "php", "src/Views/a.php",
    "<?php\nfunction bad_name() { return 1; } // the end ?>\n<p>Price (USD it's</p>\n<?php\nfunction other() { return 2; }\n")
add("php_close_in_hash_comment", "php", "src/Views/a.php",
    "<?php echo 1; # done ?>\n<p>it's ( text</p>\n<?php function bad_name() { return 1; }\n")
add("php_template_echo", "php", "src/Views/a.php",
    "<?php $x = 1; // set x ?>\n<div class=\"a\">{ <?= $x ?> }</div>\n<p>Don't (</p>\n<?php function bad_name() { return 1; }\n")
# Swift: the reviewer's original file (invalid Swift) is separate; a valid #if with complete branches
add("swift_if_complete", "swift", "Sources/Views/A.swift",
    "struct A {\n#if os(iOS)\n    func platform() -> String { \"ios\" }\n#else\n    func platform() -> String { \"other\" }\n#endif\n    func bad_name() {}\n}\n")
add("swift_regex_comment_like", "swift", "Sources/Views/A.swift",
    "let r = /\\/\\*/\nlet s = /[)(]/\nfunc bad_name() {}\n")
# Kotlin line cell
add("kotlin_char_dollar", "kotlin", "src/main/kotlin/a/A.kt",
    "package a\nval c = '\"'\nval d = \"'\"\nval e = \"\\\"\"\nfun bad_name() = 1\n")
# Rust
add("rust_lifetime_brace", "rust", "src/views/a.rs",
    "pub fn f<'a>(x: &'a str) -> &'a str { x }\npub fn g() -> char { '}' }\npub fn h() -> char { '{' }\npub fn Bad_Name() {}\n")
# R
add("r_backtick_bracket_fn", "r", "R/views/a.R",
    "`[.myclass` <- function(x, i) { structure(unclass(x)[i], class = 'myclass') }\n`%+(%` <- function(a, b) a + b\nBad_Name <- function() 1 %+(% 2\n")

# corpus4.py
TAIL = "        public void bad_name() { }\n        public int Total(int[] xs) {\n            int t = 0;\n            foreach (var x in xs) { t += x * 2; }\n            return t;\n        }\n"
add("cs_nested_if_fixed", "csharp", "src/Views/A.cs",
    "namespace App.Views\n{\n#if A\n#if B\n    public class A : I1 {\n#else\n    public class A : I2 {\n#endif\n#else\n    public class A {\n#endif\n" + TAIL + "    }\n}\n")
add("cs_if_false_open", "csharp", "src/Views/A.cs",
    "namespace App.Views\n{\n    public class A\n    {\n#if false\n        void Old() {\n#endif\n" + TAIL + "    }\n}\n")
add("cpp_if0_open", "cpp", "src/views/a.cpp", "#if 0\nvoid old() {\n#endif\nint f() { return 1; }\nint Bad_Name() { return 2; }\n")
add("cpp_if_false_macro_open", "cpp", "src/views/a.cpp", "#if defined(NEVER)\nvoid old() {\n#endif\nint f() { return 1; }\nint Bad_Name() { return 2; }\n")
add("cs_if_debug_open_only", "csharp", "src/Views/A.cs",
    "namespace App.Views\n{\n    public class A\n    {\n        void F()\n        {\n#if DEBUG\n            if (verbose) {\n                Log();\n            }\n#endif\n        }\n" + TAIL + "    }\n}\n")
add("jsx_backtick_attr_ok", "javascript", "src/views/a.jsx",
    "export function Bad_Name() { return 1; }\nexport const A = () => <p title={`x`}>code</p>;\n")
add("jsx_text_slashslash", "javascript", "src/views/a.jsx",
    "export function Bad_Name() { return 1; }\nexport const A = ({ items }) => <ul>{items.map(i => <li>{i} // note</li>)}</ul>;\nexport function other() { return 2; }\n")
add("md_like_jsx_doc", "typescript", "src/views/a.tsx",
    "export function Bad_Name(): number { return 1; }\nexport const Doc = () => (\n  <p>\n    Wrap code in backticks, like `this.\n  </p>\n);\nexport function other(): number { return 2; }\n")
