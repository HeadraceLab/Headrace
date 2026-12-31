"""R Markdown and Quarto documents (design section 3, M5, M6 and L8; tests 2 and 3 of section 14): knitr's fence
state machine, each R chunk masked on its own with fresh state, everything else blanked in place; mask_source(code,
"r") is the script form and mask_r_path picks the document form by the path.

Each docstring names the mutant the test catches.
"""
import re

import pytest

from headrace.masking_r import is_r_document, mask_r_document, mask_r_path, r_chunks
from headrace.source_masking import mask_r_path as reexported_mask_r_path
from headrace.source_masking import mask_source
from _timing import fastest


def _chunk_texts(code):
    return [code[start:end] for start, end in r_chunks(code)]


# ---------- 2. chunks ----------

def test_a_knitr_chunk_is_read_and_prose_is_not():
    """Mutant: the fence machine reads no chunk, or the prose too"""
    code = "# Title\n\nSome `x <- 1` prose.\n\n```{r setup, echo=FALSE}\nx <- 1\n```\n\nMore prose.\n"
    assert _chunk_texts(code) == ["x <- 1\n"]


@pytest.mark.parametrize("opener,closer", [("````{r}", "````"), ("~~~{r}", "~~~"), ("```{R}", "```"),
                                           ("``` {r label}", "```")])
def test_four_backtick_tilde_and_upper_case_fences(opener, closer):
    """Mutant: only three backticks open a chunk, or the engine must be lower case"""
    code = f"{opener}\ny <- 2\n{closer}\n"
    assert _chunk_texts(code) == ["y <- 2\n"]


def test_a_closer_must_be_as_long_and_of_the_same_character():
    """Mutant: any fence line closes the chunk"""
    code = "````{r}\na <- 1\n```\n~~~~\nb <- 2\n````\n"
    assert _chunk_texts(code) == ["a <- 1\n```\n~~~~\nb <- 2\n"]


def test_a_closer_may_carry_trailing_spaces_but_no_text():
    """Mutant: a closer with trailing spaces is no closer, or a fence with text after it closes"""
    code = "```{r}\na <- 1\n```   \nprose\n```{r}\nb <- 2\n```python\nc <- 3\n```\n"
    assert _chunk_texts(code) == ["a <- 1\n", "b <- 2\n```python\nc <- 3\n"]


def test_a_verbatim_chunk_and_other_engines_are_not_code():
    """Mutant: {{r}} or {python} reads as an R chunk"""
    code = "``` {{r}}\nnot <- code\n```\n```{python}\nx = 1\n```\n```{r}\nyes <- 1\n```\n"
    assert _chunk_texts(code) == ["yes <- 1\n"]


def test_inside_a_fence_nothing_opens():
    """Mutant: an R opener inside a non-R fence opens a chunk"""
    code = "````markdown\n```{r}\nshown <- 1\n```\n````\n```{r}\nrun <- 1\n```\n"
    assert _chunk_texts(code) == ["run <- 1\n"]


def test_indented_and_blockquoted_chunks_count():
    """Mutant: the fence pattern allows no indentation or > prefix"""
    code = "1. Step\n\n    ```{r}\n    a <- 1\n    ```\n\n> ```{r}\n> b <- 2\n> ```\n"
    assert [text.strip() for text in _chunk_texts(code)] == ["a <- 1", "> b <- 2"]
    masked = mask_r_document(code)
    assert masked.split("\n")[7] == "  b <- 2"


@pytest.mark.parametrize("header", ["```{r, eval = FALSE}", "```{r eval=F}", "```{r, engine = 'python'}"])
def test_a_header_that_turns_evaluation_off_makes_no_chunk(header):
    """Mutant: the header options are not read"""
    assert _chunk_texts(f"{header}\ninstall.packages('x')\n```\n") == []


def test_a_leading_eval_false_option_makes_no_chunk():
    """Mutant: the #| lines are not read"""
    code = "```{r}\n#| label: setup\n#| eval: false\ninstall.packages('x')\n```\n```{r}\n#| echo: false\nok <- 1\n```\n"
    assert _chunk_texts(code) == ["#| echo: false\nok <- 1\n"]


def test_an_unclosed_chunk_ends_at_the_end_of_the_file():
    """Mutant: an unclosed chunk is dropped"""
    code = "prose\n```{r}\nx <- 1\ny <- 2"
    assert _chunk_texts(code) == ["x <- 1\ny <- 2"]


def test_an_unclosed_string_ends_at_its_fence():
    """M5: every chunk is masked with fresh state. Mutant: one lexer state runs over every chunk"""
    code = '```{r}\na <- "open\n```\n\nprose " here\n\n```{r}\nb <- 1 # comment\n```\n'
    masked = mask_r_document(code)
    assert len(masked) == len(code)
    lines = masked.split("\n")
    assert lines[1] == 'a <- "    '
    assert lines[7] == "b <- 1          "
    assert lines[4].strip() == ""


def test_prose_is_blanked_and_chunk_lines_keep_their_file_lines():
    """Mutant: the prose is kept, or the chunk text moves"""
    code = "Prose with \"quote and # hash.\n```{r}\nx <- 'a' # c\n```\nEnd.\n"
    masked = mask_r_document(code)
    assert masked == "\n".join(" " * len(line) for line in code.split("\n")[:2]) + "\nx <- ' '    \n   \n    \n"


def test_noweb_references_are_blanked_inside_chunks():
    """L8: a noweb reference never reads as <<-. Mutant: the reference line is lexed as code"""
    code = "```{r}\n<<setup>>\nx <<- 1\n```\n"
    masked = mask_r_document(code)
    assert masked.split("\n")[1].strip() == ""
    assert masked.split("\n")[2] == "x <<- 1"


def test_comment_offsets_are_the_file_offsets():
    """Mutant: the comment offsets are relative to the chunk"""
    code = "Intro\n```{r}\nx <- 1 # c\n```\n"
    comments = []
    mask_r_document(code, comments)
    assert [code[a:b] for a, b in comments] == ["# c"]


def test_ten_thousand_fences_are_read_in_linear_time():
    """Section 11: the fence machine is one pass over the lines"""

    def best(code):
        return fastest(mask_r_document, code)

    unit = "```{r}\nx <- 1\n```\nprose\n"
    small, large = best(unit * 10_000), best(unit * 40_000)
    assert large < 8 * max(small, 0.1), (small, large)


# ---------- 3. the script form, the path and custom patterns ----------

def test_mask_source_r_is_the_script_form():
    """M4: mask_source(code, "r") reads the whole text as R. Mutant: mask_source returns R code unmasked"""
    code = "Prose x <- 1 # c\ny <- 'a'\n"
    assert mask_source(code, "r") == "Prose x <- 1    \ny <- ' '\n"


@pytest.mark.parametrize("path,document", [("a.Rmd", True), ("doc/b.rmd", True), ("c.qmd", True), ("N.RMD", True),
                                           ("d.R", False), ("e.r", False), ("rmd.R", False)])
def test_is_r_document_reads_the_suffix_in_any_case(path, document):
    """Mutant: the suffix is compared as written"""
    assert is_r_document(path) is document


def test_mask_r_path_takes_the_document_form_for_a_document():
    """Mutant: mask_r_path always masks the script form"""
    code = "prose x <- 1\n```{r}\ny <- 2\n```\n"
    assert mask_r_path(code, "a.qmd") == mask_r_document(code)
    assert mask_r_path(code, "a.R") == mask_source(code, "r")
    assert reexported_mask_r_path is mask_r_path


def test_a_pattern_over_the_masked_document_is_silent_in_prose_and_fires_in_a_chunk():
    """The masking half of test 3 (the checker half is cluster C's: ForbiddenPatternChecker reads R files once
    PATTERN_LANGUAGES holds r). Mutant: the prose is read as code"""
    code = "Run setwd('x') first.\n\n```{r}\nsetwd('y')\n```\n"
    masked = mask_r_path(code, "notes.Rmd")
    assert [code.count("\n", 0, m.start()) + 1 for m in re.finditer(r"\bsetwd\s*\(", masked)] == [4]
