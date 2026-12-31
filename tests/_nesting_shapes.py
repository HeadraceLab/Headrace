"""The shapes of the nesting measure (design-nesting-and-detection-20261128 section 1, tests 2 to 5), written once
per language: each language gives a template per construct, with @@ where the inner statements go, and the shapes
build one function f (and, for a named function inside it, inner) from them. A construct a language does not have
is None, and the shapes that use it are not asked of that language."""

CALL, IF, CHAIN, ELSE_IF, FOR, WHILE, DO, SWITCH, TRY, CATCH, RESOURCE, CLOSURE, CLOSURE_EXPR, LOCAL_CLASS, \
    TERNARY, NAMED = ("call", "if", "chain", "else_if", "for", "while", "do", "switch", "try", "catch", "resource",
                      "closure", "closure_expr", "local_class", "ternary", "named")

_C_LIKE = {
    IF: "if (a) {\n@@\n}",
    CHAIN: "if (a) {\ng();\n} else if (b) {\n@@\n} else if (c) {\ng();\n} else {\ng();\n}",
    ELSE_IF: "if (a) {\ng();\n} else {\nif (b) {\n@@\n}\n}",
    WHILE: "while (a) {\n@@\n}",
    DO: "do {\n@@\n} while (a);",
    TERNARY: "int v = a ? 1 : 2;",
}
_BRACELESS_IFS = {  # Go, Rust and Swift: no parentheses around the condition
    IF: "if a {\n@@\n}",
    CHAIN: "if a {\ng@\n} else if b {\n@@\n} else if c {\ng@\n} else {\ng@\n}",
    ELSE_IF: "if a {\ng@\n} else {\nif b {\n@@\n}\n}",
}


def _braceless(call: str) -> dict:
    return {key: value.replace("g@", call) for key, value in _BRACELESS_IFS.items()}


LANGUAGES = {
    "javascript": ("a.js", "function f() {\n@@\n}\n", dict(_C_LIKE, **{
        CALL: "g();", FOR: "for (const x of xs) {\n@@\n}", TERNARY: "const v = a ? 1 : 2;",
        SWITCH: "switch (a) {\ncase 1: {\n@@\nbreak;\n}\ndefault:\ng();\n}",
        TRY: "try {\n@@\n} catch (e) {\ng();\n} finally {\ng();\n}", CATCH: "try {\ng();\n} catch (e) {\n@@\n}",
        CLOSURE: "xs.forEach((x) => {\n@@\n});", CLOSURE_EXPR: "xs.map((x) => x + 1);",
        LOCAL_CLASS: "class L {\nm() {\n@@\n}\n}", NAMED: "function inner() {\n@@\n}"})),
    "go": ("a.go", "package p\n\nfunc f() {\n@@\n}\n", dict(_braceless("g()"), **{
        CALL: "g()", FOR: "for _, x := range xs {\n@@\n}", WHILE: "for a {\n@@\n}",
        SWITCH: "switch a {\ncase 1:\n@@\ndefault:\ng()\n}", CLOSURE: "go func() {\n@@\n}()"})),
    "java": ("A.java", "class A {\nvoid f() {\n@@\n}\n}\n", dict(_C_LIKE, **{
        CALL: "g();", FOR: "for (int x : xs) {\n@@\n}",
        SWITCH: "switch (a) {\ncase 1:\n@@\nbreak;\ndefault:\ng();\n}",
        TRY: "try {\n@@\n} catch (Exception e) {\ng();\n} finally {\ng();\n}",
        CATCH: "try {\ng();\n} catch (Exception e) {\n@@\n}", RESOURCE: "synchronized (this) {\n@@\n}",
        CLOSURE: "xs.forEach(x -> {\n@@\n});", CLOSURE_EXPR: "xs.forEach(x -> g(x));",
        LOCAL_CLASS: "Runnable r = new Runnable() {\npublic void run() {\n@@\n}\n};"})),
    "kotlin": ("a.kt", "fun f() {\n@@\n}\n", {
        CALL: "g()", IF: "if (a) {\n@@\n}",
        CHAIN: "if (a) {\ng()\n} else if (b) {\n@@\n} else if (c) {\ng()\n} else {\ng()\n}",
        ELSE_IF: "if (a) {\ng()\n} else {\nif (b) {\n@@\n}\n}", FOR: "for (x in xs) {\n@@\n}",
        WHILE: "while (a) {\n@@\n}", DO: "do {\n@@\n} while (a)", SWITCH: "when (a) {\n1 -> {\n@@\n}\nelse -> g()\n}",
        TRY: "try {\n@@\n} catch (e: Exception) {\ng()\n} finally {\ng()\n}",
        CATCH: "try {\ng()\n} catch (e: Exception) {\n@@\n}", CLOSURE: "xs.forEach {\n@@\n}",
        CLOSURE_EXPR: "val q = fun(x: Int) = x + 1", TERNARY: "val v = a ?: b", NAMED: "fun inner() {\n@@\n}"}),
    "rust": ("a.rs", "fn f() {\n@@\n}\n", dict(_braceless("g();"), **{
        CALL: "g();", FOR: "for x in xs {\n@@\n}", WHILE: "while a {\n@@\n}", DO: "loop {\n@@\nbreak;\n}",
        SWITCH: "match a {\n1 => {\n@@\n}\n_ => {}\n}", CLOSURE: "xs.iter().for_each(|x| {\n@@\n});",
        CLOSURE_EXPR: "let c = |x| x + 1;", NAMED: "fn inner() {\n@@\n}"})),
    "php": ("a.php", "<?php\nfunction f() {\n@@\n}\n", {
        CALL: "g();", IF: "if ($a) {\n@@\n}",
        CHAIN: "if ($a) {\ng();\n} elseif ($b) {\n@@\n} else if ($c) {\ng();\n} else {\ng();\n}",
        ELSE_IF: "if ($a) {\ng();\n} else {\nif ($b) {\n@@\n}\n}", FOR: "foreach ($xs as $x) {\n@@\n}",
        WHILE: "while ($a) {\n@@\n}", DO: "do {\n@@\n} while ($a);",
        SWITCH: "switch ($a) {\ncase 1:\n@@\nbreak;\ndefault:\ng();\n}",
        TRY: "try {\n@@\n} catch (Exception $e) {\ng();\n} finally {\ng();\n}",
        CATCH: "try {\ng();\n} catch (Exception $e) {\n@@\n}", CLOSURE: "array_map(function ($x) {\n@@\n}, $xs);",
        CLOSURE_EXPR: "$c = fn($x) => $x + 1;", TERNARY: "$v = $a ? 1 : 2;", NAMED: "function inner() {\n@@\n}"}),
    "csharp": ("A.cs", "class A {\nvoid f() {\n@@\n}\n}\n", dict(_C_LIKE, **{
        CALL: "g();", FOR: "foreach (var x in xs) {\n@@\n}",
        SWITCH: "switch (a) {\ncase 1:\n@@\nbreak;\ndefault:\ng();\nbreak;\n}",
        TRY: "try {\n@@\n} catch (Exception e) {\ng();\n} finally {\ng();\n}",
        CATCH: "try {\ng();\n} catch (Exception e) {\n@@\n}", RESOURCE: "using (var r = Open()) {\n@@\n}",
        CLOSURE: "xs.ForEach(x => {\n@@\n});", CLOSURE_EXPR: "xs.ForEach(x => g(x));",
        NAMED: "void inner() {\n@@\n}"})),
    "swift": ("a.swift", "func f() {\n@@\n}\n", dict(_braceless("g()"), **{
        CALL: "g()", FOR: "for x in xs {\n@@\n}", WHILE: "while a {\n@@\n}", DO: "repeat {\n@@\n} while a",
        SWITCH: "switch a {\ncase 1:\n@@\ndefault:\ng()\n}", TRY: "do {\n@@\n} catch {\ng()\n}",
        CATCH: "do {\ntry g()\n} catch {\n@@\n}", CLOSURE: "xs.forEach { x in\n@@\n}", TERNARY: "let v = a ? 1 : 2",
        NAMED: "func inner() {\n@@\n}"})),
    "cpp": ("a.cpp", "void f() {\n@@\n}\n", dict(_C_LIKE, **{
        CALL: "g();", FOR: "for (auto x : xs) {\n@@\n}",
        SWITCH: "switch (a) {\ncase 1:\n@@\nbreak;\ndefault:\ng();\n}",
        TRY: "try {\n@@\n} catch (...) {\ng();\n}", CATCH: "try {\ng();\n} catch (...) {\n@@\n}",
        CLOSURE: "auto c = [&]() {\n@@\n};", LOCAL_CLASS: "struct L {\nvoid m() {\n@@\n}\n};"})),
}
LANGUAGES["typescript"] = ("a.ts",) + LANGUAGES["javascript"][1:]

# The shapes: name -> (the constructs from the outside in, ending in the innermost statement; the depth of f, and
# of inner when the shape defines it). The same depths in every language that has the constructs
SHAPES = {
    "plain": ((CALL,), 0),
    "if": ((IF, CALL), 1),
    "else_if_chain": ((CHAIN, CALL), 1),
    "if_in_else_block": ((ELSE_IF, CALL), 2),
    "for": ((FOR, CALL), 1),
    "while": ((WHILE, CALL), 1),
    "do": ((DO, CALL), 1),
    "switch_arm_opens_none": ((SWITCH, IF, CALL), 2),
    "try": ((TRY, CALL), 1),
    "catch_stays_at_try": ((CATCH, IF, CALL), 2),
    "resource": ((RESOURCE, CALL), 1),
    "closure_with_block": ((CLOSURE, IF, CALL), 2),
    "closure_expression": ((CLOSURE_EXPR,), 0),
    "local_class_method": ((LOCAL_CLASS, IF, CALL), 2),
    "conditional_expression": ((TERNARY,), 0),
    "named_inner_alone": ((NAMED, IF, IF, CALL), (0, 2)),
    "deep": ((IF, FOR, WHILE, SWITCH, TRY, CALL), 5),
    "closure_in_loop": ((FOR, CLOSURE, IF, CALL), 3),
    "ten_ifs": ((IF,) * 10 + (CALL,), 10),
}


def build(language: str, constructs) -> str:
    """The source of a file whose function f holds the constructs, or None when the language lacks one"""
    _, function, templates = LANGUAGES[language]
    text = templates.get(constructs[-1])
    for construct in reversed(constructs[:-1]):
        template = templates.get(construct)
        if template is None or text is None:
            return None
        text = template.replace("@@", text)
    return None if text is None else function.replace("@@", text)
