"""The samples of the twelve kinds of JavaScript/TypeScript function that function length does not measure (queue row
AZ14-1, the stream js-kinds; the designer's answer 1 of 2026-12-04, "Consequence"), read from the tree of the parse that
measures the file (headrace.ts_kinds): for each row positive, broken-line and negative samples (the negatives try to make
a false note: a class field holding an arrow function, getters and setters, overload signatures, declare forms,
decorators, object-literal methods, generators, async arrows, IIFEs, JSX), JavaScript's and TypeScript's (the same
samples, with TypeScript's own forms added), and the matrix's sample."""
from typing import Dict, List, Tuple

Rows = Dict[Tuple[str, str], Tuple[dict, str, Dict[str, List[Tuple[str, str]]]]]

_MARKERS = {"package.json": "{}"}
_IN_A_FUNCTION = "function outer() {{\n  {}\n}}\nouter();\n"


def _in_a_function(code: str) -> str:
    """The form inside a function the rules declare: its lines count toward that function"""
    return _IN_A_FUNCTION.format(code.strip().replace("\n", "\n  "))


_OBJECT_METHOD = {
    "positive": [("one line", "const o = { m() { return 1; } };\n"),
                 ("a getter and a setter", "const o = {\n  get v() { return 1; },\n  set v(x) { },\n};\n"),
                 ("async generator", "const o = { async *g() { yield 1; } };\n"),
                 ("export default", "export default {\n  data() {\n    return {};\n  },\n};\n"),
                 ("in a call", "app.use({ handle(req) { return req; } });\n"),
                 ("in a class field", "class A {\n  o = { m() { return 1; } };\n}\n")],
    "broken": [("next line", "const o = {\n  m()\n  {\n    return 1;\n  },\n};\n"),
               ("comment between", "const o = { m() /* c */ { return 1; } };\n")],
    "negative": [("string", "const s = \"const o = { m() { return 1; } };\";\n"),
                 ("comment", "// const o = { m() { return 1; } };\nconst o = {};\n"),
                 ("identifier", "const objectMethod = 1;\n"),
                 ("call", _in_a_function("return { m() { return 1; } };")),
                 ("a class method", "class A {\n  m() { return 1; }\n}\n"),
                 ("a getter of a class", "class A {\n  get v() { return 1; }\n}\n"),
                 ("a shorthand property", "const m = 1;\nconst o = { m };\n"),
                 ("in a measured arrow function", "const f = () => ({ m() { return 1; } });\n")],
}
_ARROW_FIELD = {
    "positive": [("one line", "class A {\n  f = () => 1;\n}\n"),
                 ("static async", "class A {\n  static f = async (x) => x;\n}\n"),
                 ("private", "class A {\n  #f = () => { return 1; };\n}\n"),
                 ("in a call in the field", "class A {\n  f = debounce(() => { run(); }, 10);\n}\n"),
                 ("in a class expression", "const A = class {\n  f = () => 1;\n};\n")],
    "broken": [("next line", "class A {\n  f =\n    () => {\n      return 1;\n    };\n}\n"),
               ("comment between", "class A {\n  f = /* handler */ () => 1;\n}\n")],
    "negative": [("string", "class A {\n  s = \"f = () => 1\";\n}\n"),
                 ("comment", "class A {\n  // f = () => 1;\n  x = 1;\n}\n"),
                 ("identifier", "class A {\n  arrowFunction = 1;\n}\n"),
                 ("call", _in_a_function("const f = () => 1;\nreturn f();")),
                 ("in a class method", "class A {\n  m() {\n    const f = () => 1;\n    return f();\n  }\n}\n"),
                 ("a field holding a function expression", "class A {\n  f = function () { return 1; };\n}\n"),
                 ("a getter", "class A {\n  get f() { return () => 1; }\n}\n"),
                 ("an arrow function in a module-level constant", "const f = () => 1;\nclass A {\n  g = f;\n}\n")],
}
_FUNCTION_FIELD = {
    "positive": [("one line", "class A {\n  f = function () { return 1; };\n}\n"),
                 ("static generator", "class A {\n  static g = function* () { yield 1; };\n}\n"),
                 ("async", "class A {\n  f = async function (x) { return x; };\n}\n")],
    "broken": [("next line", "class A {\n  f =\n    function () {\n      return 1;\n    };\n}\n"),
               ("comment between", "class A {\n  f = /* handler */ function () { return 1; };\n}\n")],
    "negative": [("string", "class A {\n  s = \"f = function () {}\";\n}\n"),
                 ("comment", "class A {\n  // f = function () {};\n  x = 1;\n}\n"),
                 ("identifier", "class A {\n  functionExpression = 1;\n}\n"),
                 ("call", _in_a_function("const f = function () { return 1; };\nreturn f();")),
                 ("a named function expression (measured)", "class A {\n  f = function named() {\n    return 1;\n  };\n}\n"),
                 ("a field holding an arrow function", "class A {\n  f = () => 1;\n}\n"),
                 ("a method", "class A {\n  f() { return 1; }\n}\n")],
}
_STATIC_BLOCK = {
    "positive": [("one line", "class A {\n  static { init(); }\n}\n"),
                 ("beside a static field", "class A {\n  static x = 0;\n  static {\n    A.x = 1;\n  }\n}\n"),
                 ("in a class expression", "const A = class {\n  static { init(); }\n};\n")],
    "broken": [("next line", "class A {\n  static\n  {\n    init();\n  }\n}\n"),
               ("comment between", "class A {\n  static /* init */ {\n    init();\n  }\n}\n")],
    "negative": [("string", "const s = \"class A { static { init(); } }\";\n"),
                 ("comment", "// class A { static { init(); } }\nclass A {}\n"),
                 ("identifier", "const staticBlock = 1;\n"),
                 ("call", _in_a_function("class A {\n  static m() { return 1; }\n}\nreturn A.m();")),
                 ("a static method", "class A {\n  static m() { return 1; }\n}\n"),
                 ("a static field holding an object", "class A {\n  static x = {};\n}\n"),
                 ("a static getter", "class A {\n  static get v() { return 1; }\n}\n")],
}
_CALLBACK = {
    "positive": [("a route", "app.get('/', (req, res) => {\n  res.send(1);\n});\n"),
                 ("a test suite", "describe('a', function () {\n  it('b', () => {});\n});\n"),
                 ("a constructor's argument", "new Promise((resolve) => resolve(1));\n"),
                 ("in a constant's value", "const x = wrap(() => 1);\n"),
                 ("in a module-level block", "if (ready) {\n  run(async () => 1);\n}\n"),
                 ("a generator", "co(function* () { yield 1; });\n")],
    "broken": [("next line", "run(\n  () => 1,\n);\n"),
               ("comment between", "run(/* cb */ () => 1);\n")],
    "negative": [("string", "const s = \"run(() => 1);\";\n"),
                 ("comment", "// run(() => 1);\nconst x = 1;\n"),
                 ("identifier", "const callback = 1;\n"),
                 ("call", _in_a_function("return run(() => 1);")),
                 ("in a class method", "class A {\n  m() {\n    run(() => 1);\n  }\n}\n"),
                 ("a function passed by name", "function handler() {}\nrun(handler);\n"),
                 ("an immediately invoked function", "(() => { init(); })();\n"),
                 ("a named function expression (measured)", "run(function handler() {\n  return 1;\n});\n"),
                 ("a decorator's argument in a class body", "class A {\n  @on(() => 1) x = 1;\n}\n")],
}
_MEMBER = {
    "positive": [("exports", "exports.f = function (a) {\n  return a;\n};\n"),
                 ("an arrow function", "proto.f = () => 1;\n"),
                 ("a subscript", "handlers['a'] = function () { return 1; };\n"),
                 ("module.exports' member", "module.exports.f = () => 1;\n"),
                 ("a prototype", "A.prototype.m = function () { return 1; };\n")],
    "broken": [("next line", "exports.f =\n  function () {\n    return 1;\n  };\n"),
               ("comment between", "exports.f = /* f */ function () { return 1; };\n")],
    "negative": [("string", "const s = \"exports.f = function () {};\";\n"),
                 ("comment", "// exports.f = function () {};\nconst x = 1;\n"),
                 ("identifier", "const memberFunction = 1;\n"),
                 ("call", _in_a_function("exports.f = function () { return 1; };")),
                 ("a named function expression (measured)", "exports.f = function f() {\n  return 1;\n};\n"),
                 ("module.exports itself", "module.exports = function () { return 1; };\n"),
                 ("a value that is not a function", "exports.f = run(1);\n")],
}


def _module_exports(arrow: bool) -> Dict[str, List[Tuple[str, str]]]:
    value = "(a) => a" if arrow else "function (a) { return a; }"
    other = "function (a) { return a; }" if arrow else "(a) => a"
    return {
        "positive": [("one line", f"module.exports = {value};\n"),
                     ("async", f"module.exports = async {value};\n"),
                     ("chained", f"exports = module.exports = {value};\n"),
                     ("chained the other way", f"module.exports = exports = {value};\n"),
                     ("in parentheses", f"module.exports = ({value});\n")],
        "broken": [("next line", f"module.exports =\n  {value};\n"),
                   ("comment between", f"module.exports = /* main */ {value};\n")],
        "negative": [("string", f"const s = \"module.exports = {value};\";\n"),
                     ("comment", f"// module.exports = {value};\nconst x = 1;\n"),
                     ("identifier", "const moduleExports = 1;\n"),
                     ("call", _in_a_function(f"module.exports = {value};")),
                     ("the other function", f"module.exports = {other};\n"),
                     ("an object of functions", f"module.exports = {{ f: {value} }};\n"),
                     ("a call's result", f"module.exports = wrap({value});\n"),
                     ("a member of another object", f"module.other = {value};\n"),
                     ("a named function expression (measured)",
                      "module.exports = function main(a) {\n  return a;\n};\n")],
    }


def _export_default(arrow: bool) -> Dict[str, List[Tuple[str, str]]]:
    value = "(a) => a" if arrow else "function (a) { return a; }"
    return {
        "positive": [("one line", f"export default {value};\n" if arrow else f"export default {value}\n"),
                     ("async", f"export default async {value};\n" if arrow else f"export default async {value}\n"),
                     ("a block body" if arrow else "a generator",
                      "export default () => {\n  return 1;\n};\n" if arrow else "export default function* () {\n  yield 1;\n}\n")],
        "broken": [("next line", "export default\n  () => 1;\n" if arrow else "export default\nfunction () {\n  return 1;\n}\n"),
                   ("comment between", f"export default /* main */ {value};\n")],
        "negative": [("string", f"const s = \"export default {value}\";\n"),
                     ("comment", f"// export default {value}\nexport const x = 1;\n"),
                     ("identifier", "export const exportDefault = 1;\n"),
                     ("call", _in_a_function(f"return {value};")),
                     ("a named function (measured)", "export default function main(a) {\n  return a;\n}\n"),
                     ("an exported constant (measured)", f"export const main = {value};\n"),
                     ("an object", "export default { a: 1 };\n"),
                     ("the other function", "export default function (a) {\n  return a;\n}\n" if arrow
                      else "export default (a) => a;\n")],
    }


_PROPERTY = {
    "positive": [("a function expression", "const o = { f: function () { return 1; } };\n"),
                 ("an arrow function", "const o = { f: () => 1 };\n"),
                 ("module.exports", "module.exports = {\n  f: function (a) {\n    return a;\n  },\n};\n"),
                 ("a string key", "const o = { 'a-b': async () => 1 };\n"),
                 ("a computed key", "const o = { [key]: () => 1 };\n"),
                 ("a call's argument", "run({ done: () => 1 });\n")],
    "broken": [("next line", "const o = {\n  f:\n    function () {\n      return 1;\n    },\n};\n"),
               ("comment between", "const o = { f: /* f */ () => 1 };\n")],
    "negative": [("string", "const s = \"{ f: () => 1 }\";\n"),
                 ("comment", "// const o = { f: () => 1 };\nconst o = {};\n"),
                 ("identifier", "const propertyFunction = 1;\n"),
                 ("call", _in_a_function("return { f: () => 1 };")),
                 ("a method", "const o = { f() { return 1; } };\n"),
                 ("a named function expression (measured)", "const o = { f: function f() {\n  return 1;\n} };\n"),
                 ("a call's result", "const o = { f: run(1) };\n"),
                 ("a shorthand property", "const f = () => 1;\nconst o = { f };\n")],
}
_IIFE = {
    "positive": [("a function expression", "(function () {\n  init();\n})();\n"),
                 ("an arrow function", "(() => {\n  init();\n})();\n"),
                 ("the call inside the parentheses", "(function () {\n  init();\n}());\n"),
                 ("a unary operator", "!function () { init(); }();\n"),
                 ("async", "(async () => {\n  await init();\n})();\n"),
                 ("call", "(function () { init(); }).call(this);\n"),
                 ("apply", "(function () { init(); }).apply(this, []);\n")],
    "broken": [("next line", "(function () {\n  init();\n})\n();\n"),
               ("comment between", "(function () { init(); }) /* now */ ();\n")],
    "negative": [("string", "const s = \"(function () {})();\";\n"),
                 ("comment", "// (function () {})();\nconst x = 1;\n"),
                 ("identifier", "const immediatelyInvoked = 1;\n"),
                 ("call", _in_a_function("(function () { init(); })();")),
                 ("a named function expression (measured)", "(function init() {\n  run();\n})();\n"),
                 ("a function called by name", "function init() {}\ninit();\n"),
                 ("a function bound, not called", "const f = (function () { return 1; }).bind(this);\n"),
                 ("a function in parentheses, not called", "const f = (function () { return 1; });\n")],
}

# Forms of TypeScript (and of TSX-free TypeScript files) the negatives of every row hold: none of them holds a kind
_TS_NEGATIVE = [("an overload signature", "function f(a: string): void;\nfunction f(a: any) {\n  return a;\n}\n"),
                ("declare forms", "declare const o: { m(): void; f: () => void };\ndeclare function g(): void;\n"
                                  "declare class C {\n  f: () => void;\n  m(): void;\n}\n"),
                ("an abstract class", "abstract class A {\n  abstract f(): void;\n  g!: () => void;\n}\n"),
                ("a type and an interface", "type F = () => void;\ninterface I {\n  m(): void;\n  f: () => void;\n}\n"),
                ("a decorated class", "@Component({ selector: 'a' })\nclass A {\n  @Input() set v(x: number) { }\n}\n"),
                ("a declared module", "declare module 'm' {\n  export default function main(): void;\n}\n")]
_TS_POSITIVE = {
    "arrow function assigned to module.exports": [("export =", "export = (a: number) => a;\n")],
    "anonymous function assigned to module.exports": [("export =", "export = function (a: number) { return a; };\n")],
    "arrow function in a class field": [("typed", "class A {\n  private readonly f: () => number = () => 1;\n}\n")],
    "callback at module level": [("typed", "app.get('/', (req: Request): void => { run(req); });\n")],
    "function in an object property": [("a decorator's argument", "@Component({ init: () => 1 })\nclass A {}\n")],
    "export default arrow": [("generic", "export default <T,>(a: T): T => a;\n")],
}

_ROWS = {"object literal method": _OBJECT_METHOD, "arrow function in a class field": _ARROW_FIELD,
         "function expression in a class field": _FUNCTION_FIELD, "class static block": _STATIC_BLOCK,
         "callback at module level": _CALLBACK, "anonymous function assigned to a member": _MEMBER,
         "arrow function assigned to module.exports": _module_exports(True),
         "anonymous function assigned to module.exports": _module_exports(False),
         "export default arrow": _export_default(True), "export default anonymous function": _export_default(False),
         "function in an object property": _PROPERTY, "immediately invoked function": _IIFE}
# The rows' words in the file's note (language_checks.UNMEASURED_SHAPES)
WORDS = {"object literal method": "object literal methods",
         "arrow function in a class field": "arrow functions in class fields",
         "function expression in a class field": "function expressions in class fields",
         "class static block": "class static blocks", "callback at module level": "callbacks at module level",
         "anonymous function assigned to a member": "anonymous functions assigned to members",
         "arrow function assigned to module.exports": "arrow functions assigned to module.exports",
         "anonymous function assigned to module.exports": "anonymous functions assigned to module.exports",
         "export default arrow": "export default arrows",
         "export default anonymous function": "export default anonymous functions",
         "function in an object property": "functions in object properties",
         "immediately invoked function": "immediately invoked functions"}


def _typescript(kind: str, samples: Dict[str, List[Tuple[str, str]]]) -> Dict[str, List[Tuple[str, str]]]:
    return {"positive": samples["positive"] + _TS_POSITIVE.get(kind, []), "broken": samples["broken"],
            "negative": samples["negative"] + _TS_NEGATIVE}


JS_SAMPLES: Rows = {
    **{("javascript", kind): (_MARKERS, "src/a.js", samples) for kind, samples in _ROWS.items()},
    **{("typescript", kind): (_MARKERS, "src/a.ts", _typescript(kind, samples)) for kind, samples in _ROWS.items()},
}

# ---------- the matrix's samples: two of the kind with one body beside two plain functions with one body ----------

_BODY = "".join(f"  const a{index} = compute({index}, [1, 2, 3]);\n" for index in range(6)) + "  return a5;\n"
_PLAIN = "export function f1() {\n" + _BODY + "}\nexport function f2() {\n" + _BODY + "}\n"
_TWO = {"object literal method": "export const g = {\n  g1() { return run(1); },\n  g2() { return run(1); },\n};\n",
        "arrow function in a class field": "export class G {\n  g1 = () => run(1);\n  g2 = () => run(1);\n}\n",
        "function expression in a class field": "export class G {\n  g1 = function () { return run(1); };\n"
                                                "  g2 = function () { return run(1); };\n}\n",
        "class static block": "export class G {\n  static { run(1); }\n  static { run(1); }\n}\n",
        "callback at module level": "run(() => run(1));\nrun(() => run(1));\n",
        "anonymous function assigned to a member": "exports.g1 = function () { return run(1); };\n"
                                                   "exports.g2 = function () { return run(1); };\n",
        "arrow function assigned to module.exports": "module.exports = () => run(1);\nmodule.exports = () => run(1);\n",
        "anonymous function assigned to module.exports": "module.exports = function () { return run(1); };\n"
                                                         "module.exports = function () { return run(1); };\n",
        "export default arrow": "export default () => run(1);\n",
        "export default anonymous function": "export default function () { return run(1); }\n",
        "function in an object property": "export const g = { g1: () => run(1), g2: () => run(1) };\n",
        "immediately invoked function": "(() => run(1))();\n(() => run(1))();\n"}
JS_MATRIX = {(language, kind): (_MARKERS, f"src/shapes.{extension}", two + _PLAIN)
             for language, extension in (("javascript", "js"), ("typescript", "ts")) for kind, two in _TWO.items()}
