"""Well-formed probes, one small file each (name -> (language, rel, text)): the review of AZL-31 (tools/corpus2.py), and
the shapes its findings 1 to 3 name; no note of code that does not close may appear on them"""
P = {}


def add(name, lang, rel, text):
    P[name] = (lang, rel, text)


# JavaScript / TypeScript
add("js_regex_after_brace", "javascript", "a.js", "function f(x) {\n  if (x) { g(); }\n  /\\(/.test(x);\n}\n")
add("js_regex_quote", "javascript", "a.js", "const a = s.split(/'/);\nconst b = s.replace(/\"/g, '');\nconst c = /`/;\nfunction f() { return 1; }\n")
add("js_regex_keywords", "javascript", "a.js",
    "function* g(x) {\n  yield /\\(/;\n  return typeof /\\[/ === 'object' && x in /\\{/ ? /\\)/ : !/\\]/;\n}\nswitch (y) { case /\\(/.source: break; }\n")
add("js_regex_arrow", "javascript", "a.js", "const t = x => /\\(/.test(x);\nconst u = (a, b) => a && /\\[/.test(b) || /\\{/.test(b);\n")
add("js_hole_regex", "javascript", "a.js", "const t = `${ s.replace(/}/g, '') } and ${ '}' } and ${ \"`\" }`;\nfunction f() { return t; }\n")
add("js_await_regex", "javascript", "a.js", "async function f(s) {\n  await /\\(/.exec(s);\n}\n")
add("jsx_double_quote_text", "javascript", "a.jsx", "export const A = () => <p>He said \"hi</p>;\nexport function f() { return 1; }\n")
add("jsx_smiley", "javascript", "a.jsx", "export const A = () => <p>Thanks :)</p>;\nexport function f() { return 1; }\n")
add("jsx_clean", "javascript", "a.jsx", "export const A = () => <p>{\"it's\"} fine</p>;\nexport function f() { return 1; }\n")
add("ts_generic_cast", "typescript", "a.ts", "const x = <string>y;\nconst m: Map<string, Array<number>> = new Map();\nconst d = a / b;\nfunction f<T>(x: T) { return x; }\n")
add("ts_division_after_paren", "typescript", "a.ts", "const r = (a + b) / (c - d) / 2;\nconst s = arr[0] / arr[1];\n")
# Rust
add("rust_raw_ident", "rust", "a.rs", "pub fn r#match(r#type: i32) -> i32 { r#type }\npub fn g() -> i32 { r#match(1) }\n")
add("rust_char_range", "rust", "a.rs", "pub fn k(c: char) -> i32 {\n    match c { 'a'..='z' => 1, '(' | ')' => 2, _ => 0 }\n}\npub fn h<'a>(x: &'a str) -> Option<char> { x.chars().find(|c| *c == '\\'') }\n")
add("rust_impl_lifetimes", "rust", "a.rs", "impl<'a, T: 'static + Send> Foo<'a> for Bar<'a, T> where T: Clone {\n    fn f(&self) -> &'a str { \"(\" }\n}\n")
add("rust_unicode_char", "rust", "a.rs", "pub fn u() -> [char; 3] { ['\u00e9', '\U0001F600', b'\\'' as char] }\n")
add("rust_shebang", "rust", "a.rs", "#!/usr/bin/env rust-script\nfn main() { println!(\"(\"); }\n")
add("rust_macro_rep", "rust", "a.rs", "macro_rules! m {\n    ($($x:expr),* $(,)?) => { vec![$($x),*] };\n}\n")
add("rust_byte_escape", "rust", "a.rs", "pub fn b() -> (&'static [u8], &'static str) { (b\"\\\"(\", \"\\\\\") }\n")
add("rust_doc_apostrophe", "rust", "a.rs", "/// it's a doc ( comment\n//! don't\npub fn f() {}\n")
# Go
add("go_raw_url", "go", "a.go", "package a\n\nvar u = `http://x/(`\nvar c = \"/*\"\n\nfunc F() {}\n")
add("go_rune_escapes", "go", "a.go", "package a\n\nvar r = []rune{'\\'', '\\\\', '\\n', '\\u00e9', '\u00e9'}\n\nfunc F() {}\n")
# Java
add("java_textblock_cont", "java", "A.java", "class A {\n    String s = \"\"\"\n        line \\\n        continued ( \"q\" \\\"\"\" end\n        \"\"\";\n    char c = '\\\\';\n    void f() {}\n}\n")
add("java_annotation_tb", "java", "A.java", "@Q(\"\"\"\n    select ( from x\n    \"\"\")\nclass A { void f() { String s = \"*/\"; } }\n")
# Kotlin
add("kotlin_backtick_apostrophe", "kotlin", "A.kt", "class ATest {\n    fun `should return user's name (when set`() {}\n    fun `it's fine`() = 1\n}\n")
add("kotlin_raw_in_template", "kotlin", "A.kt", "val s = \"\"\"outer ${\"\"\"inner (\"\"\"} end\"\"\"\nval d = \"$\" + \"\\$\" + \"${'$'}\"\nfun f() = 1\n")
add("kotlin_annotations", "kotlin", "A.kt", "@file:Suppress(\"UNUSED\")\npackage a\ninline fun <reified T> g(): T? = null\nval c = '\\u0000'\n")
# PHP
add("php_heredoc_call", "php", "a.php", "<?php\nfoo(<<<EOT\n    text ( [\n    EOT);\n$a = [<<<EOT\n  x {\n  EOT, 2];\nfunction g() { return 1; }\n")
add("php_heredoc_quoted", "php", "a.php", "<?php\n$x = <<<\"EOT\"\nquoted heredoc ( {$a['k']}\nEOT;\nfunction g() { return 1; }\n")
add("php_short_echo", "php", "a.php", "<div><?= $x ?> it's ( text</div>\n<?php if ($a): ?>\n<p>{ brace</p>\n<?php endif; ?>\n<?php function g() { return 1; }\n")
add("php_string_close_tag", "php", "a.php", "<?php\n$s = \"?> (\";\n$t = '?>';\nfunction g() { return 1; }\n")
add("php_attr_args", "php", "a.php", "<?php\n#[Route('/x(', methods: ['GET'])]\nfunction g() { return 1; }\n")
# C#
add("cs_ifdef_header", "csharp", "A.cs", "namespace A\n{\n#if NET6_0_OR_GREATER\n    public partial class B : IFoo {\n#else\n    public partial class B {\n#endif\n        public void M() { }\n    }\n}\n")
add("cs_verbatim_backslash", "csharp", "A.cs", "class A {\n    string p = @\"dir\\sub\\\";\n    string q = $@\"{x}\\\";\n    void M() { }\n}\n")
add("cs_verbatim_multiline", "csharp", "A.cs", "class A {\n    string p = @\"line one (\nline two \"\" {\";\n    void M() { }\n}\n")
add("cs_raw_quad", "csharp", "A.cs", "class A {\n    string r = \"\"\"\"\n        has \"\"\" inside (\n        \"\"\"\";\n    void M() { }\n}\n")
add("cs_interp_format", "csharp", "A.cs", "class A {\n    string d(System.DateTime x) => $\"{x:yyyy-MM-dd} ({x:HH})\";\n    char c = '\\\\';\n}\n")
add("cs_interp_newline_hole", "csharp", "A.cs", "class A {\n    string d(int x) => $\"{x switch\n    {\n        1 => \"(\",\n        _ => \")\"\n    }}\";\n}\n")
# Swift
add("swift_regex_paren", "swift", "a.swift", "let r = /\\(/\nlet s = /[)]+/\nfunc f() {}\n")
add("swift_raw_interp", "swift", "a.swift", "let a = #\"value \\#(x) ( \"q\"\"#\nlet b = #\"\"\"\n  raw multi ( \"\"\" not end\n  \"\"\"#\nfunc f() {}\n")
add("swift_keypath", "swift", "a.swift", "let kp = \\Person.name\nlet c = xs.map(\\.count)\nlet sel = #selector(foo(_:))\nif #available(iOS 15, *) { }\nfunc f() {}\n")
add("swift_multiline_interp", "swift", "a.swift", "let m = \"\"\"\n  a \\(f(\"(\")) b\n  \"\"\"\nfunc f(_ s: String) -> String { s }\n")
# C++
add("cpp_error_apostrophe", "cpp", "a.cpp", "#ifndef X\n#error don't build this (\n#endif\n#warning it's old\nint f() { return 1; }\n")
add("cpp_extern_c", "cpp", "a.h", "#ifdef __cplusplus\nextern \"C\" {\n#endif\nint f(void);\n#ifdef __cplusplus\n}\n#endif\n")
add("cpp_raw_multiline", "cpp", "a.cpp", "const char* s = R\"sql(\nselect ( from \" x\n)sql\";\nint f() { return 1; }\n")
add("cpp_char_prefixes", "cpp", "a.cpp", "auto a = u'(';\nauto b = U'{';\nauto c = u8'[';\nauto d = '\\x7B';\nint f() { return 1; }\n")
add("cpp_string_continuation", "cpp", "a.cpp", "const char* s = \"abc\\\ndef (\";\nint f() { return 1; }\n")
add("cpp_if0", "cpp", "a.cpp", "#if 0\nthis isn't compiled (\n#endif\nint f() { return 1; }\n")
add("cpp_ns_macros", "cpp", "a.cpp", "#define BEGIN_NS namespace x {\n#define END_NS }\nBEGIN_NS\nint f() { return 1; }\nEND_NS\n")
add("cpp_ifdef_func", "cpp", "a.cpp", "#ifdef _WIN32\nint g(int a) {\n#else\nint g(long a) {\n#endif\n  return 1;\n}\nint Bad_Name() { return 2; }\n")
# R
add("r_roxygen", "r", "a.R", "#' Title it's ( here\n#' @param x don't\nf <- function(x) x\n")
add("r_sprintf_pct", "r", "a.R", "s <- sprintf(\"%d (%s\", a, b) %>% paste0(\"%\")\nm <- a %% b + (c %/% d)\nf <- function() 1\n")
add("r_escapes", "r", "a.R", "a <- \"\\\\\"\nb <- '\\''\nc <- \"#notcomment (\"\nf <- function() 1\n")
add("r_rmd_chunk_header", "r", "a.Rmd", "---\ntitle: x\n---\n\n```{r, fig.cap=\"A (b\"}\nx <- 1\n```\n\n```{bash}\necho it's (\n```\n\n```{r}\nf <- function() { 1 }\n```\n")
add("r_rmd_inline", "r", "a.Rmd", "Inline `r f(` text and `r x`.\n\n```{r}\ny <- 2\n```\n")
add("r_percent_in_backtick", "r", "a.R", "`%||%` <- function(a, b) if (is.null(a)) b else a\nx <- y %||% z\n")
add("r_rmd_tilde_fence", "r", "a.Rmd", "~~~{r}\nx <- c(1, 2)\n~~~\n\n```{r}\ny <- 1\n```\n")
add("r_rmd_four_backticks", "r", "a.Rmd", "````{r}\nx <- \"```\"\ny <- c(1)\n````\n")
add("r_qmd_echo_fenced", "r", "a.qmd", "```{{r}}\nnot evaluated (\n```\n\n```{r}\nz <- 3\n```\n")
# The shapes of the review's findings 1 to 3, as the lead asked for them
add("tsx_apostrophe", "typescript", "a.tsx", "export const A = () => <p>Don't worry, it's {x}</p>;\nexport function f() { return 1; }\n")
add("tsx_double_quote", "typescript", "a.tsx", "export const A = () => <p>He said \"hi</p>;\nexport function f() { return 1; }\n")
add("tsx_paren", "typescript", "a.tsx", "export const A = () => <p>Step 1) open the box</p>;\nexport function f() { return 1; }\n")
add("tsx_smiley", "typescript", "a.tsx", "export const A = () => <p>Thanks :)</p>;\nexport function f() { return 1; }\n")
add("jsx_apostrophe", "javascript", "a.jsx", "export const A = () => <p>Don't worry</p>;\nexport function f() { return 1; }\n")
add("jsx_paren", "javascript", "a.jsx", "export const A = () => <p>Step 1) open the box</p>;\nexport function f() { return 1; }\n")
add("cs_ifdef_method", "csharp", "A.cs", "namespace A\n{\n    public class B\n    {\n#if NET6_0_OR_GREATER\n        public void M(System.Span<int> s) {\n#else\n        public void M(int[] s) {\n#endif\n            var x = 1;\n        }\n    }\n}\n")
add("cs_ifdef_elif_class", "csharp", "A.cs", "namespace A\n{\n#if NET8_0\n    public partial class B : IA, IB {\n#elif NET6_0\n    public partial class B : IA {\n#else\n    public partial class B {\n#endif\n        public void M() { }\n    }\n}\n")
add("js_regex_after_if", "javascript", "a.js", "function f(s, ok) {\n  if (ok) /\\(/.test(s);\n  return 1;\n}\n")
# A .js file with Flow annotations (the JavaScript grammar reads them as errors, the TSX grammar does not) and JSX text
add("js_flow_jsx_apostrophe", "javascript", "src/views/Flow.js",
    "// @flow\nexport function Card(props: {title: string}) {\n  return <p>Don't wait for {props.title}</p>;\n}\n"
    "export function helper(items: Array<number>): number {\n  let total = 0;\n  for (const item of items) {\n"
    "    total = total + item * 2;\n  }\n  return total;\n}\n")
