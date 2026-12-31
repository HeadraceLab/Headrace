"""Source is read as its language reads it, end to end (repair line R-F, masking half; design
design-repair-rf-20261212.md, rulings 4, 6, 7 and 13): a forbidden layer dependency written after a lexical form that
the language ends or translates before the dependency is found by the layer check, as the same dependency written
plainly is. Each case pairs a plain file (the control, refused) with the file that uses the form.

- 17-1: a `/*` inside a string of a dead `#if 0` group opens no comment (C++ translation phase 3 forms the literals
  of a skipped group too), and a comment between the `#` and the name of a directive there is one space
  (`# /* c */ endif` ends the group, as the compiler's first phases read it);
- N-21: the same in a live directive: `#/**/include "x.h"` and `#include /* c */ "x.h"` are includes;
- the second look at rf3, H1: a line splice (a `\\` before a line break, joined in translation phase 2) inside or
  before the name of the directive that ends a dead group (`#el\\` newline `se`) ends it, as the compiler reads it;
  and the recognizer joins it too (N-27): `#incl\\` newline `ude "x.h"` is an include;
- 17-2 (i): a backtick inside a comment of a JavaScript template hole does not end the template;
- 17-3: a JavaScript `//` comment ends at U+2028 (ECMAScript, "Line Terminators");
- 17-4: a Java `//` comment ends at a Unicode-escaped line feed (JLS "Unicode Escapes", "Line Terminators").
The default layers are used (views must not depend on repositories)."""
from pathlib import Path

import pytest

from headrace import Headrace


def _dependencies(root: Path, language: str, files: dict, rel: str):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")
    guard = Headrace(str(root), language=language)
    return [v.message for v in guard.check_file(rel).violations if v.type == "dependency"]


CASES = {
    "cpp_dead_group_string": (
        "cpp", {"src/repositories/db.h": "int db();\n"},
        '#include "../repositories/db.h"\nint f() { return 0; }\n',
        '#if 0\n  glob("src/*.cpp");\n#endif\n#include "../repositories/db.h"\nint f() { return 0; }\n'),
    "cpp_dead_group_comment_before_endif": (
        "cpp", {"src/repositories/db.h": "int db();\n"},
        '#include "../repositories/db.h"\nint f() { return 0; }\n',
        '#if 0\nint old();\n/* c */ #endif\n#include "../repositories/db.h"\nint f() { return 0; }\n'),
    "cpp_dead_group_comment_after_hash": (
        "cpp", {"src/repositories/db.h": "int db();\n"},
        '#include "../repositories/db.h"\nint f() { return 0; }\n',
        '#if 1\n#if 0\nint old();\n# /* c */ endif\n#include "../repositories/db.h"\n#endif\nint f() { return 0; }\n'),
    "cpp_live_comment_after_hash": (
        "cpp", {"src/repositories/db.h": "int db();\n"},
        '#include "../repositories/db.h"\nint f() { return 0; }\n',
        '#/**/include "../repositories/db.h"\nint f() { return 0; }\n'),
    "cpp_live_comment_before_operand": (
        "cpp", {"src/repositories/db.h": "int db();\n"},
        '#include "../repositories/db.h"\nint f() { return 0; }\n',
        '# include /* the store */ "../repositories/db.h"\nint f() { return 0; }\n'),
    "cpp_dead_group_else_spliced": (
        "cpp", {"src/repositories/db.h": "int db();\n"},
        '#include "../repositories/db.h"\nint f() { return 0; }\n',
        '#if 0\nint dead;\n#el\\\nse\n#include "../repositories/db.h"\n#endif\nint f() { return 0; }\n'),
    "cpp_dead_group_endif_spliced": (
        "cpp", {"src/repositories/db.h": "int db();\n"},
        '#include "../repositories/db.h"\nint f() { return 0; }\n',
        '#if 0\nint dead;\n#endi\\\nf\n#include "../repositories/db.h"\nint f() { return 0; }\n'),
    "cpp_dead_group_splice_after_hash": (
        "cpp", {"src/repositories/db.h": "int db();\n"},
        '#include "../repositories/db.h"\nint f() { return 0; }\n',
        '#if 0\nint dead;\n# \\\r\nendif\r\n#include "../repositories/db.h"\nint f() { return 0; }\n'),
    "cpp_include_spliced_in_name": (
        "cpp", {"src/repositories/db.h": "int db();\n"},
        '#include "../repositories/db.h"\nint f() { return 0; }\n',
        '#incl\\\nude "../repositories/db.h"\nint f() { return 0; }\n'),
    "cpp_spliced_condition_not_zero": (
        "cpp", {"src/repositories/db.h": "int db();\n"},
        '#include "../repositories/db.h"\nint f() { return 0; }\n',
        '#if 0 \\\n|| 1\n#include "../repositories/db.h"\n#endif\nint f() { return 0; }\n'),
    "js_backtick_in_hole": (
        "javascript", {"src/repositories/db.js": "export const db = 1;\n"},
        'import { db } from "../repositories/db.js";\nexport const a = db;\n',
        'const s = `${ /* ` */ 1 }`;\nimport { db } from "../repositories/db.js";\nconst t = `x`;\n'
        'export const a = db + s + t;\n'),
    "js_line_comment_u2028": (
        "javascript", {"src/repositories/db.js": "export const db = 1;\n"},
        'import { db } from "../repositories/db.js";\nexport const a = db;\n',
        'export const a = 1; // see notes import { db } from "../repositories/db.js";\n'),
    "java_escaped_line_feed": (
        "java", {"src/repositories/Db.java": "package repositories;\npublic class Db {}\n"},
        "package views;\nimport repositories.Db;\npublic class Plain {}\n",
        "package views;\n// note \\u000a import repositories.Db;\npublic class Plain {}\n"),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_a_dependency_after_a_lexical_form_is_found_as_a_plain_one_is(tmp_path, name):
    language, others, plain, tricked = CASES[name]
    suffix = {"cpp": "cpp", "javascript": "js", "java": "java"}[language]
    rel = f"src/views/Plain.{suffix}"
    assert _dependencies(tmp_path / "plain", language, {**others, rel: plain}, rel), "the control must be refused"
    found = _dependencies(tmp_path / "tricked", language, {**others, rel: tricked}, rel)
    assert found, f"{name}: the dependency after the form was not found"


def test_a_dead_include_after_a_commented_if_zero_is_no_dependency(tmp_path):
    """N-21, the other direction: `# /* c */ if 0` is #if 0 (a comment is one space before directives are read), so
    the include of its group is dead, as under the plain #if 0"""
    others = {"src/repositories/db.h": "int db();\n"}
    rel = "src/views/Plain.cpp"
    for name, head in (("plain", "#if 0\n"), ("after_hash", "# /* c */ if 0\n"), ("before_zero", "#if /* c */ 0\n"),
                       ("spliced_name", "#i\\\nf 0\n"), ("spliced_after_hash", "#\\\nif 0\n"),
                       ("spliced_condition", "#if \\\n0\n"), ("spliced_end", "#if 0\\\n\n"),
                       ("spliced_comment", "#if 0 /* a \\\n b */\n")):
        code = head + '#include "../repositories/db.h"\n#endif\nint f() { return 0; }\n'
        assert _dependencies(tmp_path / name, "cpp", {**others, rel: code}, rel) == [], name
