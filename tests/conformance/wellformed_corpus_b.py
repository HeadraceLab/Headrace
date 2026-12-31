"""Well-formed files that stress each language's lexing (PHP to Python; from the review of AZL-31, tools/corpus.py): no
note of code that does not close may appear on them (tests/test_unclosed_wellformed.py). Key: "<language>/<path in
the language's sample project>". The Swift file's #if
branches are complete declarations here (in the review's copy they were not, which is invalid Swift, as the review
says)."""
F = {}

F["php/src/Lexing.php"] = r'''<?php
// comment ( [ {
# hash comment ) ] }
/* block ( [ { */

namespace App;

#[Attribute(Attribute::TARGET_CLASS)]
class Lexing
{
    private string $s1 = "escaped \" quote ( [ {";
    private string $s2 = 'single \' quote ) ] }';

    public function heredoc(array $a, object $obj): string
    {
        $h = <<<EOT
        heredoc ( [ { "quotes" 'single'
        interpolated {$a['k(']} and ${name} and {$obj->m(')')}
        EOT;
        $n = <<<'EOT'
        nowdoc ( [ { $notvar {$no}
        EOT;
        $old = <<<OLD
heredoc old style (
OLD;
        $i = "interp {$a['x']} and $a[y] and {$obj->p} (";
        $shell = `ls -la (`;
        return $h . $n . $old . $i . $shell;
    }

    public function div(int $a, int $b): int
    {
        return intdiv($a, $b) / 2;
    }
}
?>
<div class="html">( [ { it's text</div>
<?php
function after_close(): string { return "x"; }
'''

F["php/resources/views/page.blade.php"] = r'''{{-- Blade comment with ( [ { --}}
@extends('layouts.app')

@section('content')
    <h1>{{ $title }} ( [</h1>
    @if (count($items) > 0)
        @foreach ($items as $item)
            <p>{{ $item->name }} it's {!! $item->html !!}</p>
        @endforeach
    @endif
    <script>if (a) { b(); }</script>
    @php
        $x = ['a' => '('];
    @endphp
@endsection
'''

F["csharp/src/Lexing.cs"] = r'''using System;
using System.Collections.Generic;

namespace App
{
    // comment ( [ {
    /* block ( [ { */
    [Obsolete("old (")]
    public class Lexing
    {
        private const char Open = '{';
        private const char Q = '\'';
        private const char Dq = '"';
        private string verbatim = @"a ""b"" ( [ {";
        private string interp(int x) => $"{x} {{ ( [ {(x > 0 ? "(" : ")")} {x:N2}";
        private string both(int x) => $@"{x} ""c"" ( {{";
        private string raw = """
            raw ( [ { "quotes"
            """;
        private string rawInterp(int x) => $$"""{{x}} { ( "q" """;
        private string @class = "verbatim identifier";

#if DEBUG
        public void Mode() {
            Console.WriteLine("debug");
#else
        public void Mode() {
            Console.WriteLine("release");
#endif
        }

#region Helpers
        public int? Div(int a, int b) => a / b / 2;
        public List<Dictionary<string, int[]>> Gen<T>() where T : class => new();
        public int First(int[]? xs) => xs?[0] ?? 0;
#endregion
    }
}
'''

F["swift/Sources/App/Lexing.swift"] = r'''import Foundation

/* outer /* nested ( [ { */ still ) ] } */
// line ( [ {

struct Lexing {
    let multi = """
        multi-line ( [ { "quotes"
        and \(1 + 2) interpolation
        """
    let raw = #"raw "quotes" ( \(not interpolated)"#
    let raw2 = ##"raw with "# inside ("##
    let interp = "value \(dict["k("] ?? 0) and \( "nested (" )"
    let `default` = 3
    let ch: Character = "("
    let n = 1_000_000 / 3

#if os(iOS)
    func platform() -> String {
        return "ios"
    }
#else
    func platform() -> String {
        return "other"
    }
#endif

    func gen<T: Comparable>(_ xs: [T]) -> T? where T: Hashable { xs.max() }
    var dict: [String: Int] = [:]
}
'''

F["swift/Sources/App/Regex.swift"] = r'''import Foundation

struct Patterns {
    let digits = /\d+/
    let paren = /[(]/
    let ratio = 10 / 2 / 5
    let extended = #/[{]+/#
}
'''

F["cpp/src/lexing.cpp"] = r'''#include <vector>
#include <string>
#include "local(name).h"

// comment ( [ {
/* block ( [ { */
#define OPEN_BRACE {
#define CLOSE_BRACE }
#define CALL(x) f((x)

namespace app {

constexpr long big = 1'000'000;
constexpr int hex = 0x1'FF;
constexpr int bin = 0b1010'1010;
const char open = '(';
const char quote = '\'';
const char dq = '"';
const char* raw = R"x(raw ) " ( [ { )x";
const char* raw2 = u8R"(another ( raw)";
const char* esc = "escaped \" ( [ {";
const wchar_t wc = L'{';

[[nodiscard]] int div(int a, int b) { return a / b / 2; }

template <typename T>
std::vector<std::pair<T, T>> pairs(const std::vector<T>& in) {
    auto lam = [&](int x) { return x; };
    (void)lam;
    return {};
}

#if defined(A)
int mode() {
    return 1;
#elif defined(B)
int mode() {
    return 2;
#else
int mode() {
    return 3;
#endif
}

}  // namespace app
'''

F["r/R/lexing.R"] = r'''# comment ( [ {
`my(var` <- 1
`%+(%` <- function(a, b) a + b
x <- c(1, 2) %in% c(2, 3)
y <- x %>% sum()
z <- 7 %% 3
s1 <- "string ( [ { \" quote"
s2 <- 'single ) ] } \' quote'
r1 <- r"(raw ( [ { "quoted" )"
r2 <- R"---[raw ] ( ]---"
r3 <- r"{raw { ( }"
f <- function(df) {
  df[["a("]] + df[1, ] + df$`b[c`
}
lam <- \(x) x + 1
model <- lm(y ~ x + I(x^2), data = d)
multi <- "multi
line ( string"
'''

F["r/analysis.Rmd"] = r'''---
title: "Report ( [ {"
output: html_document
---

Text outside chunks ( [ { it's not code.

```{r setup, echo=FALSE}
x <- c(1, 2, 3)
f <- function(a) { a[[1]] }
```

More text with `r 1 + 1` inline and a { brace.

```{python}
y = "("
```

```{r}
z <- "string ( [ {"
```
'''

F["r/notes.qmd"] = r'''---
title: "Quarto"
---

Some ( text.

```{r}
#| echo: false
g <- function(x) { x %in% c(1, 2) }
```
'''

F["python/pkg/lexing.py"] = r'''"""Docstring with ( [ {"""
x = 1
w = 4
s = f"{x!r:>{w}} ( [ {{"
t = f"{'('}" + f'{")"}'
u = """triple ( [ {
"""
v = r"raw \( ["
def g(a=(1, [2, {3: 4}])):
    return a
'''
