"""Linear time for the R masking, chunks and recognizer (design section 11; test 15 of section 14): four times the
input takes at most eight times as long, the fastest of five runs each, with the baseline counted as at least 100
milliseconds. The fixtures are synthetic text, never deeper than 10,000 brackets; the recognizer is iterative.
"""
import time

import pytest

from headrace.masking_r import mask_r, mask_r_document
from headrace.r_symbols import r_symbols
from _timing import fastest as _best


MASKING = {
    "percent-runs": lambda n: "%" * n,
    "lone-percents": lambda n: "x % y\n" * (n // 6),
    "percent-on-one-line": lambda n: "a %in% b " * (n // 9),
    "raw-openers": lambda n: 'r"---(' * (n // 6),
    "raw-closed": lambda n: 'x <- r"---(a)---"\n' * (n // 18),
    "quotes-unclosed-per-line": lambda n: 'x <- "a\n' * (n // 8),
    "backticks": lambda n: "`" * n,
    "comments": lambda n: "x # c\n" * (n // 6),
}


@pytest.mark.parametrize("kind", sorted(MASKING))
def test_r_masking_is_linear(kind):
    """Mutant: a rescan per percent, quote, raw-string opener or comment makes the masking quadratic"""
    small, large = _best(mask_r, MASKING[kind](1 << 16)), _best(mask_r, MASKING[kind](1 << 18))
    assert large < 8 * max(small, 0.1), f"{kind}: 64K took {small:.4f}s, 256K took {large:.4f}s"


DOCUMENTS = {
    "fences": lambda n: "```{r}\nx <- 1\n```\nprose\n" * (n // 24),
    "unclosed-strings-per-chunk": lambda n: '```{r}\nx <- "a\n```\n' * (n // 20),
    "non-r-fences": lambda n: "```python\nx = 1\n```\n" * (n // 20),
    "one-open-fence": lambda n: "```{r}\n" + "x <- 1\n" * (n // 7),
    "option-lines": lambda n: "```{r}\n" + "#| echo: false\n" * (n // 15) + "```\n",
}


@pytest.mark.parametrize("kind", sorted(DOCUMENTS))
def test_r_document_masking_is_linear(kind):
    """Mutant: a rescan per fence or chunk option line makes the document masking quadratic"""
    small, large = _best(mask_r_document, DOCUMENTS[kind](1 << 16)), _best(mask_r_document, DOCUMENTS[kind](1 << 18))
    assert large < 8 * max(small, 0.1), f"{kind}: 64K took {small:.4f}s, 256K took {large:.4f}s"


RECOGNIZER = {
    "unclosed-calls": lambda n: "x <- f(\n" * (n // 8),
    "functions": lambda n: "f <- function(a, b = 1) {\n  a + b\n}\n" * (n // 36),
    "nested-lambdas": lambda n: "f <- " + "function(x) " * (n // 24) + "1\n",
    "nested-braces": lambda n: "{\n" * min(n // 4, 10_000) + "}\n" * min(n // 4, 10_000) + "x\n" * (n // 4),
    "dollar-chain": lambda n: "x" + "$a" * (n // 2) + "\n",
    "many-names": lambda n: "".join(f"n{i} + " for i in range(n // 8)) + "1\n",
    "uses-in-deep-functions": lambda n: "g <- function() {\n" * 60 + "a + b\n" * (n // 6) + "}\n" * 60,
    "r6-members": lambda n: "A <- R6Class('A', public = list(\n" + "m = function() x <<- 1,\n" * (n // 24) + "z = 1))\n",
    "sources": lambda n: 'source(file.path("R", "a.R"))\n' * (n // 30),
    "double-brackets": lambda n: "x[[y[1]]]\n" * (n // 10),
    "formulas-in-masking": lambda n: "mutate(d, y = !!a + {{ b }}, f = y ~ x)\n" * (n // 40),
    "sources-in-deep-braces": lambda n: "{\n" * (n // 20) + "source(f)\n" * (n // 20),
    "text-chunk-document": lambda n: "```{r}\nf <- function() 1\n```\n" * (n // 30),
}


@pytest.mark.parametrize("kind", sorted(RECOGNIZER))
def test_the_recognizer_is_linear(kind):
    """Mutant: a rescan per bracket, operator, name or frame lookup makes the recognizer quadratic"""
    def read(text):
        return r_symbols(text, "a.Rmd" if kind == "text-chunk-document" else "a.R")
    small, large = _best(read, RECOGNIZER[kind](1 << 15)), _best(read, RECOGNIZER[kind](1 << 17))
    assert large < 8 * max(small, 0.1), f"{kind}: 32K took {small:.4f}s, 128K took {large:.4f}s"


def test_forty_thousand_lines_of_open_calls_are_read():
    """Section 11: 40,000 lines of x <- f( (10,000 brackets at most per fixture elsewhere; this one is open calls)"""
    start = time.perf_counter()
    symbols = r_symbols("x <- f(\n" * 40_000)
    assert time.perf_counter() - start < 10
    assert len(symbols.calls) == 40_000
