"""Well-formed files that stress each language's lexing (JavaScript to Kotlin; from the review of AZL-31, tools/corpus.py): no
note of code that does not close may appear on them (tests/test_unclosed_wellformed.py). Key: "<language>/<path in
the language's sample project>"."""
F = {}

F["javascript/src/services/lexing.js"] = r'''#!/usr/bin/env node
// brackets in a line comment: ( [ { ` ' "
/* a block comment with ( [ { ` ' " */
const re1 = /[(\[{]/g;
const re2 = /\/\*[{(]/;
const re3 = /[/]/;
const re4 = /\)\]\}/;
const div = a / b / c;
const q = (a) / 2 / (b);
const r = a++ / 2;
const t1 = `outer ${ `inner ${ x + `deep ${y}` } end` } done`;
const t2 = `brace } in template ${ {a: 1}.a } and ) ]`;
const t3 = `escaped \` backtick and \${ not a hole ( [`;
const s1 = "quote ( [ { \" ' `";
const s2 = 'single ) ] } \' " `';
const s3 = "line \
continued (";
const html = `<div class="${cls}">${items.map(i => `<li>${i}</li>`).join("")}</div>`;
function withDefault(a = /=\{/) { return a; }
const obj = { "k(": 1, 'k[': 2, [`k${1}`]: 3 };
if (/^\d+$/.test(v)) { x = v / 2; }
if (ok) /\(/.test(s);
function g(s) { return /[{]/.test(s) && typeof /x/ === "object"; }
const n = 1_000_000 / 3;
const opt = a?.[0]?.(1);
class K { #priv = "("; get p() { return this.#priv; } }
label: for (;;) { break label; }
const arrow = (x) => ({ x: `${x}` });
const nested = `a ${ `b ${ `c ${ `d` }` }` }`;
const regexAfterComma = [/\[/, /\]/];
const regexAfterParen = s.match(/\(/);
const regexAfterBang = !/\{/.test(s);
const tag = String.raw`\(${x}\)`;
export default { re1, re2, re3, re4, div, q, r, t1, t2, t3, s1, s2, s3, html, obj, n, opt, nested };
'''

F["javascript/src/views/view.jsx"] = r'''import React from "react";
// JSX text with apostrophes and brackets
export function Hello({ name }) {
  return (
    <div className="x">
      <p>Don't ( worry, it's fine</p>
      <p>{name} [ and { "{" } ]</p>
      <a title='x(y'>link</a>
    </div>
  );
}
'''

F["typescript/src/services/types.ts"] = r'''// TypeScript lexing
type Tpl = `prefix-${string}-(${number})`;
type Obj = Array<{ a: string; b: [number, string] }>;
interface I { m<T,>(x: T): T; "k(": number; }
const ident = <T,>(x: T): T => x;
@Component({ selector: 'app-x', template: `<p>{{ v }} ( </p>` })
class C {
  private readonly re = /[)\]}]/u;
  constructor(public v: string = "(") {}
  get w(): string { return this.v!.trim() as string; }
}
const conf = { a: 1, b: [2, 3] } as const;
const ratio = total / count / 2;
function f(this: Window, ...rest: Array<[string, number]>): void {}
enum E { A = "(", B = '[', C = `{` }
const nestedT = `x ${ y ? `a ${z}` : "}" } w`;
declare module "m(" { export const q: number; }
export { C, conf, ratio, f, E, nestedT };
'''

F["typescript/src/views/comp.tsx"] = r'''import * as React from "react";
export const List = <T,>({ items }: { items: T[] }) => (
  <ul>
    {items.map((i, k) => <li key={k}>it's {String(i)} ( </li>)}
  </ul>
);
'''

F["rust/src/lexing.rs"] = r'''//! crate docs with ( [ {
/// item docs with ) ] }
#![allow(dead_code)]
#[derive(Debug, Clone)]
pub struct Holder<'a, T: 'a> {
    name: &'a str,
    value: T,
}

/* outer /* nested ( [ { */ still comment } ] ) */

pub fn chars() -> Vec<char> {
    vec!['(', '[', '{', '\'', '"', '\\', '\u{7FFF}', ')', ']', '}']
}

pub fn strings() -> Vec<&'static str> {
    vec![
        "plain ( [ {",
        r"raw ( no escape \",
        r#"raw with "quotes" ( "#,
        r##"raw with "# inside ( "##,
        "escaped \" quote (",
    ]
}

pub fn bytes() -> (&'static [u8], u8, &'static [u8]) {
    (b"bytes (", b'{', br#"raw bytes "( "#)
}

pub fn labels() -> i32 {
    let mut n = 0;
    'outer: loop {
        'inner: for i in 0..10 {
            if i == 3 { continue 'inner; }
            if i == 7 { break 'outer; }
            n += i;
        }
    }
    n
}

pub fn lifetimes<'a, 'b: 'a>(x: &'a str, _y: &'b str) -> &'a str {
    let closure = |s: &str| -> usize { s.len() };
    let _ = closure(x);
    println!("{{}} {} ( {:?}", x, '(');
    format!("{}{{", x);
    x
}

macro_rules! open_paren {
    () => { "(" };
}

pub fn generic<T: Into<String>>(t: T) -> String where T: Clone {
    let s: String = t.into();
    let _num = 1_000_000u64;
    let _f = 1e3_f64;
    s
}
'''

F["go/lexing.go"] = r'''package lexing

import (
	"fmt"
	"strings"
)

// comment with ( [ { ` ' "
/* block comment ( [ { ` */

type Tagged struct {
	Name string `json:"name,omitempty" xml:"n(ame"`
	Raw  string `raw with " and ( and { and [`
}

var runes = []rune{'(', '[', '{', '\'', '"', '`', '\\', '\x28', ')'}

func Generic[T any, K comparable](m map[K]T) []T {
	out := make([]T, 0, len(m))
	for _, v := range m {
		out = append(out, v)
	}
	return out
}

func Strings() string {
	s := "escaped \" quote ( [ {"
	r := `multi
line ( [ {
raw`
	return fmt.Sprintf("%s %s %c", s, strings.ToUpper(r), '}')
}

func Div(a, b int) int { return a / b / 2 }
'''

F["java/src/main/java/app/Lexing.java"] = r'''package app;

import java.util.List;
import java.util.Map;

/** Javadoc with ( [ { and a "quote" */
@SuppressWarnings({"unchecked", "rawtypes"})
public class Lexing {
    // comment ( [ {
    private static final char OPEN = '(';
    private static final char QUOTE = '\'';
    private static final char DQ = '"';
    private static final char UNI = '(';
    private static final String S = "escaped \" quote ( [ {";
    private static final String BLOCK = """
        text block with ( [ { and "quotes"
        and an escaped \""" triple
        and a line
        """;
    private static final String BLOCK2 = """
        ends with brace }""";

    public record Pair<A, B>(A a, B b) {}

    public int sw(Object o) {
        return switch (o) {
            case Integer i when i > 0 -> i / 2;
            case String s -> s.length();
            default -> 0;
        };
    }

    public <T extends Comparable<T>> List<Map<String, T>> gen(List<? super T> in) {
        Runnable r = () -> System.out.println("lambda (");
        r.run();
        int n = 1_000_000;
        return List.of();
    }
}
'''

F["kotlin/src/main/kotlin/app/Lexing.kt"] = r'''package app

/* outer /* nested ( [ { */ still ) ] } */
// line comment ( [ {

class Lexing(private val map: Map<String, Int>) {
    val raw = """raw ( [ { "quotes" ${map["k"]} and ${'$'}notATemplate"""
    val tpl = "value ${map["a("]} and ${ "nested ${map.size}" } and $simple"
    val ch = '('
    val q = '\''
    val dq = '"'
    val esc = "escaped \" ( [ {"
    fun `name with (parens) and [brackets]`(): Int = 1
    fun `default`() = 2
    val lambda = { x: Int -> x / 2 }
    val n = 1_000_000
    val multi = """
        line one (
        line two {
    """.trimIndent()

    fun <T : Comparable<T>> gen(xs: List<T>): T? = xs.maxOrNull()
}
'''
