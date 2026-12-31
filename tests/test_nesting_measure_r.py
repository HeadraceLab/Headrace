"""The nesting depth of an R function, measured by Headrace's own reader (design-nesting-and-detection-20261128
section 1, test 5, ruling N4; stream q24a): braces only. The open { of an if, else, for, while, repeat and of an
anonymous function each open a level; a body without braces opens none; a named function inside another is measured
on its own; an R Markdown chunk is measured. Read from the sixth value of measured_r_functions."""
import pytest

from headrace.r_symbols import measured_r_functions


def depths(code: str, path=None) -> dict:
    return {item[0]: item[5] for item in measured_r_functions(code, path, nesting=True)}


SHAPES = [
    ("plain", "f <- function(x) {\n  g(x)\n}\n", {"f": 0}),
    ("if", "f <- function(x) {\n  if (x) {\n    g()\n  }\n}\n", {"f": 1}),
    ("else_if_chain", "f <- function(x) {\n  if (a) {\n    g()\n  } else if (b) {\n    g()\n  } else if (c) {\n"
     "    g()\n  } else {\n    g()\n  }\n}\n", {"f": 1}),
    ("if_in_else_block", "f <- function(x) {\n  if (a) {\n    g()\n  } else {\n    if (b) {\n      g()\n    }\n"
     "  }\n}\n",
     {"f": 2}),
    ("for", "f <- function(x) {\n  for (i in x) {\n    g(i)\n  }\n}\n", {"f": 1}),
    ("while", "f <- function(x) {\n  while (x) {\n    g()\n  }\n}\n", {"f": 1}),
    ("repeat", "f <- function(x) {\n  repeat {\n    break\n  }\n}\n", {"f": 1}),
    ("anonymous_function", "f <- function(x) {\n  lapply(x, function(y) {\n    if (y) {\n      g()\n    }\n  })\n}\n",
     {"f": 2}),
    ("backslash_lambda", "f <- function(x) {\n  lapply(x, \\(y) {\n    g(y)\n  })\n}\n", {"f": 1}),
    ("body_without_braces", "f <- function(x) {\n  if (x) g() else h()\n  for (i in x) g(i)\n"
     "  lapply(x, function(y) y + 1)\n}\n", {"f": 0}),
    ("one_expression_function", "f <- function(x) if (x) {\n  g()\n}\n", {"f": 1}),
    ("braced_call_argument", "f <- function(x) {\n  tryCatch({\n    if (x) {\n      g()\n    }\n  }, error = h)\n}\n",
     {"f": 1}),
    ("plain_braces", "f <- function(x) {\n  {\n    g()\n  }\n}\n", {"f": 0}),
    ("named_inner_alone", "f <- function(x) {\n  inner <- function(y) {\n    if (y) {\n      if (x) {\n"
     "        g()\n      }\n    }\n  }\n  inner(x)\n}\n", {"f": 0, "inner": 2}),
    ("deep", "f <- function(x) {\n  if (a) {\n    for (i in x) {\n      while (b) {\n        repeat {\n"
     "          lapply(i, function(j) {\n            g(j)\n          })\n          break\n        }\n      }\n    }\n"
     "  }\n}\n", {"f": 5}),
    ("s4_method", 'setMethod("show", "A", function(object) {\n  if (a) {\n    g()\n  }\n})\n', {"show": 1}),
    ("r6_method", 'A <- R6::R6Class("A", public = list(\n  run = function() {\n    if (a) {\n      g()\n    }\n'
     '  }\n))\n',
     {"run": 1}),
]


@pytest.mark.parametrize("name, code, expected", SHAPES, ids=[item[0] for item in SHAPES])
def test_each_r_shape(name, code, expected):
    found = depths(code)
    assert {key: found[key] for key in expected} == expected


def test_an_r_markdown_chunk_is_measured():
    document = "# Title\n\n```{r}\nf <- function(x) {\n  if (x) {\n    for (i in x) {\n      g(i)\n    }\n  }\n}\n```\n"
    assert depths(document, "a.Rmd") == {"f": 2}


def test_ten_braced_ifs():
    code = "f <- function(x) {\n" + "".join("if (x) {\n" for _ in range(10)) + "g()\n" + "}\n" * 10 + "}\n"
    assert depths(code) == {"f": 10}
