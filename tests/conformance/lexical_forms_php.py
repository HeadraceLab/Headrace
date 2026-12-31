"""The lexical forms of PHP: the family php of the conformance table of the maskers
(tests/conformance/lexical_forms.py holds the kinds, the form of a row and the guard's helpers, and gathers the
rows of every family; this file is read through it). A line that mends this family's lexer flips its rows here."""
from typing import Dict, List

from conformance.lexical_forms import _HOLE, _TEXT, Row, _absent

ROWS: List[Row] = [
    # ---------- line_end ----------
    Row("php", "line_end", "u2028 does not end //", "<?php // c\u2028use A\\B;\n", "use A", "hidden",
        "PHP manual, Comments: a one-line comment ends at the newline or ?>"),
    # ---------- translation ----------
    _absent("php", "translation", "PHP manual: escapes are of double-quoted strings only"),
    # ---------- hole ----------
    Row("php", "hole", "a quote in an interpolation", '<?php $s = "{$a["\\""]}";\nsystem($c);\n', "system",
        "code", "PHP manual, Complex (curly) syntax"),
    Row("php", "hole", "the code of an interpolation", '<?php $s = "{$a[run()]}";\n', "run", "code",
        "PHP manual, Complex (curly) syntax; " + _HOLE),
    Row("php", "hole", "the code of a ${ interpolation", '<?php $s = "${run()}";\n', "run", "code",
        "PHP manual, ${expr} interpolation; " + _HOLE),
    Row("php", "hole", "a simple interpolation", '<?php $s = "$runner->go";\n', "$runner->go", "code",
        "PHP manual, Simple syntax; the lead's ruling Q4 (a); " + _HOLE),
    Row("php", "hole", "the code of a heredoc's interpolation", '<?php $s = <<<E\n{$a->run()}\nE;\n', "run", "code",
        "PHP manual, Heredoc; " + _HOLE),
    Row("php", "hole", "the code of a backtick string's interpolation", '<?php $s = `ls {$a->run()}`;\n', "run",
        "code", "PHP manual, Execution operators (interpolated as a double-quoted string); the lead's ruling Q4 (b)"),
    Row("php", "hole", "a nowdoc has no interpolation", "<?php $s = <<<'E'\n{$a->run()}\nE;\n", "run", "hidden",
        "PHP manual, Nowdoc"),
    Row("php", "hole", "the text around an interpolation", '<?php $s = "run( {$a} run(";\n', "run", "hidden",
        "PHP manual, Double quoted; " + _TEXT),
    Row("php", "hole", "a string nested in an interpolation", "<?php $s = \"{$a['run(']}\";\n", "run", "hidden",
        "PHP manual, Complex (curly) syntax; " + _TEXT),
    # A comment in the code of a hole is a comment (the look at repair/rf3, H1 and H2), in PHP as in the other three
    Row("php", "hole", "a /* comment in an interpolation", '<?php $s = "{$a->b(1 /* run() */)}";\n', "run",
        "hidden", "PHP manual, Complex (curly) syntax: the expression is lexed as code, comments included"),
    Row("php", "hole", "a # comment in an interpolation", '<?php $s = "{$a->b(1 # run()\n)}";\n', "run", "hidden",
        "PHP manual, Comments: # to the end of the line, in the code of an interpolation too"),
    Row("php", "hole", "a // comment in an interpolation", '<?php $s = "{$a->b(1 // run()\n)}";\n', "run",
        "hidden", "PHP manual, Comments: // to the end of the line, in the code of an interpolation too"),
    Row("php", "hole", "the code after a comment of an interpolation", '<?php $s = "{$a->b(1 /* c */, run())}";\n',
        "run", "code", "PHP manual, Comments: a block comment ends at its */; " + _HOLE),
    Row("php", "hole", "a backtick in an interpolation's comment",
        '<?php $s = "{$a /* a ` b */ }";\nsystem($c);\n', "system", "code",
        "PHP manual, Execution operators: a backtick inside a comment opens no shell command"),
    Row("php", "hole", "an attribute in an interpolation", '<?php $s = "{$a->b(#[A] fn() => run())}";\n', "run",
        "code", "PHP manual, Attributes: #[ opens an attribute, not a comment"),
    # ---------- dead_region ----------
    _absent("php", "dead_region", "PHP: no conditional compilation"),
    # ---------- nested_comment ----------
    Row("php", "nested_comment", "does not nest", "<?php /* a /* b */ $x = 1; */\n", "$x", "code",
        "PHP manual, Comments: block comments do not nest"),
    # ---------- reader_offsets ----------
    Row("php", "reader_offsets", "the source is the readers' text", "<?php $x = 1;\n", "$x", "code",
        "no translation: the readers slice the source itself"),
    # ---------- literal_end ----------
    Row("php", "literal_end", "the closing quote ends a string", '<?php $s = "a" . run($c);\n', "run", "code",
        "PHP manual, Strings, Double quoted"),
    Row("php", "literal_end", "an escaped quote does not end a string", '<?php $s = "a\\" run($c)";\n', "run",
        "hidden", "PHP manual, Strings, Double quoted: \\\" is an escape"),
    # A heredoc or nowdoc in the code of an interpolation is a literal there as in any code (ledger N-58, line LH of
    # design K13: the rows recorded the interpolation's lexer reading its body as code until the line turned them)
    Row("php", "literal_end", "a heredoc in an interpolation", '<?php $s = "{$a->f(<<<E\nrun(\nE\n)}";\n', "run(",
        "hidden", "PHP manual, Strings, Heredoc: the code of an interpolation is lexed as code, so a heredoc there is "
        "a literal whose body is text up to its closing identifier; ledger N-58; " + _TEXT),
    Row("php", "literal_end", "a heredoc with a quoted name in an interpolation",
        '<?php $s = "{$a->f(<<<"E"\nrun(\nE\n)}";\n', "run(", "hidden",
        "PHP manual, Strings, Heredoc: the opening identifier may be enclosed in double quotes; ledger N-58; " + _TEXT),
    Row("php", "literal_end", "a nowdoc in an interpolation", "<?php $s = \"{$a->f(<<<'E'\nrun(\nE\n)}\";\n", "run(",
        "hidden", "PHP manual, Strings, Nowdoc: the code of an interpolation is lexed as code, so a nowdoc there is a "
        "literal whose body is text; ledger N-58; " + _TEXT),
    Row("php", "literal_end", "the code after a heredoc in an interpolation",
        "<?php $s = \"{$a->f(<<<E\nit's\nE)}\";\nsystem($c);\n", "system", "code",
        "PHP manual, Strings, Heredoc: the heredoc ends at its closing identifier (which may be followed by code on "
        "its line), so a quote in its body ends neither the interpolation nor the string; ledger N-58"),
    Row("php", "literal_end", "the interpolation of a heredoc in an interpolation",
        '<?php $s = "{$a->f(<<<E\n{$b->run()}\nE)}";\n', "run", "code",
        "PHP manual, Strings, Heredoc: heredoc text behaves just like a double-quoted string, its interpolations "
        "included; ledger N-58; " + _HOLE),
    # ---------- name ----------
    Row("php", "name", "a $name of letters beyond ASCII", '<?php $s = "$\u00e4rende";\n', "\u00e4rende", "code",
        "PHP manual, Variables, Basics: a name is [a-zA-Z_\\x80-\\xff][a-zA-Z0-9_\\x80-\\xff]*; " + _HOLE),
    Row("php", "name", "a property of ASCII letters", '<?php $s = "$a->run";\n', "run", "code",
        "PHP manual, Strings, Simple syntax: $a->name reads the property; " + _HOLE),
    # Every name of a simple interpolation is a PHP name (ledger N-197, line LH of design K13: the rows recorded the
    # masker reading the names after -> and in [] as ASCII only until the line turned them)
    Row("php", "name", "a property of letters beyond ASCII", '<?php $s = "$a->\u00e4rende";\n', "\u00e4rende", "code",
        "PHP manual, Strings, Simple syntax: the property's name is a PHP name, which takes bytes 0x80 to 0xff; "
        "ledger N-197; " + _HOLE),
    Row("php", "name", "a nullsafe property of letters beyond ASCII", '<?php $s = "$a?->\u00e4rende";\n',
        "\u00e4rende", "code", "PHP manual, Strings, Simple syntax: ?->name reads the property as ->name does, its "
        "name a PHP name; ledger N-197; " + _HOLE),
    Row("php", "name", "a key of letters beyond ASCII", '<?php $s = "$a[\u00e4rende]";\n', "\u00e4rende", "code",
        "PHP manual, Strings, Simple syntax: an unquoted key is a PHP name; ledger N-197; " + _HOLE),
    # The sentinel is the key with its brackets: the base read $ärende after the [ as an interpolation of its own, so
    # the name alone was code there too, and the brackets were text (the look k13lh-5)
    Row("php", "name", "a variable key of letters beyond ASCII", '<?php $s = "$a[$\u00e4rende]";\n',
        "[$\u00e4rende]", "code", "PHP manual, Strings, Simple syntax: a key may be a variable, whose name is a PHP "
        "name, read with its brackets as the key; ledger N-197; " + _HOLE),
    Row("php", "name", "the text after a property of letters beyond ASCII", '<?php $s = "$a->\u00e4rende run(";\n',
        "run(", "hidden", "PHP manual, Strings, Simple syntax: the property's name ends the simple interpolation; "
        "ledger N-197; " + _TEXT),
]

# The places of src/headrace (module -> lines) that decide a name of this family's languages by a literal of their own
# instead of asking masking_lexicon.NAMES (design K13, the frame L0; tests/test_names_ask_the_lexicon.py reads it):
# a list that only shrinks, a place struck out by the line that makes it ask the table. masking_jvm_php's one place is
# the heredoc's name (_PHP_HEREDOC), line L4's (design K13); line LH made the simple interpolation ask the table
NAME_SITES: Dict[str, int] = {"php_walk.py": 8, "checkers/dangerous_calls/php.py": 1, "masking_jvm_php.py": 1}
