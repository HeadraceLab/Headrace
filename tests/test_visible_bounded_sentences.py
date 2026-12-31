"""K6 line A (design-k6-bounded-notes-20261222.v2, section 2.1; the lead's ruling, points 1 and 5): visible is the one
holder of how a sentence shows the repository's input. cut_shown cuts a value by rule (B), at most the width with
"..." included, cut first and then escaped once; named_then_counted names the first five items of a list in their
order and counts the rest, the count always given (test 1). Test 7: on the reading put to the designer as his question
22, a list a sentence names and a list an MCP answer bounds keep the same order and both account for every item."""
import pytest

from headrace.core_result_json import SKIPS_SHOWN, bound_words
from headrace.visible import FIRST_NAMED, SHOWN_LINE_CHARS, counted_rest, cut_shown, cut_text, named_then_counted


# ---------- cut_shown and cut_text: rule (B) ----------

@pytest.mark.parametrize("width", [3, 20, 80, 120, 400])
def test_a_text_longer_than_the_width_is_cut_to_the_width_with_the_dots_included(width):
    text = "a" * (width * 3)
    shown = cut_shown(text, width)
    assert len(shown) == width
    assert shown == "a" * (width - 3) + "..."
    assert cut_text(text, width) == shown


@pytest.mark.parametrize("text", ["", "src/app.py", "x" * 120])
def test_a_text_within_the_width_is_given_as_it_is(text):
    assert cut_shown(text, 120) == text
    assert cut_text(text, 120) == text


def test_the_cut_comes_first_and_the_escape_once_after_it_so_no_escape_is_split():
    text = "a" * 116 + "\n" + "b" * 50
    # cut to 117 characters of the text (116 letters and the line feed), then the line feed escaped once
    assert cut_shown(text, 120) == "a" * 116 + "\\n" + "..."
    assert cut_text(text, 120) == "a" * 116 + "\n" + "..."


def test_a_text_within_the_width_with_a_control_character_is_escaped_as_visible_escapes_it():
    assert cut_shown("a\tb", 10) == "a\\tb"
    assert cut_text("a\tb", 10) == "a\tb"


def test_the_width_of_a_sentence_taken_whole_from_the_repository_is_that_of_a_sentence_of_the_rules():
    from headrace.config_not_read import SHOWN_WORDS_CHARS
    assert SHOWN_LINE_CHARS == SHOWN_WORDS_CHARS == 400


# ---------- named_then_counted: the first five, then "and N more" ----------

def test_twelve_items_name_the_first_five_in_their_order_and_count_seven():
    items = [f"item{index}" for index in range(12)]
    assert named_then_counted(items) == "item0, item1, item2, item3, item4, and 7 more"


@pytest.mark.parametrize("count", [0, 1, 4, 5])
def test_five_or_fewer_items_are_all_named_with_no_tail(count):
    items = [f"item{index}" for index in range(count)]
    assert named_then_counted(items) == ", ".join(items)
    assert "more" not in named_then_counted(items)


def test_six_items_name_five_and_count_one():
    assert named_then_counted("abcdef") == "a, b, c, d, e, and 1 more"


def test_the_tail_takes_a_noun_as_the_count_asks_for_it_and_the_joiner_of_the_sentence():
    problems = [f"argument paths[{index}] must be a string" for index in range(7)]
    text = named_then_counted(problems, joiner="; ", noun="item with a problem", plural="items with a problem")
    assert text.endswith("argument paths[4] must be a string; and 2 more items with a problem")
    assert counted_rest(1, "unknown argument", "unknown arguments") == "and 1 more unknown argument"
    assert counted_rest(3, "unknown argument", "unknown arguments") == "and 3 more unknown arguments"


def test_the_length_does_not_grow_with_the_list_beyond_the_width_of_its_count():
    small = named_then_counted(["x"] * 1000)
    large = named_then_counted(["x"] * 1_000_000)
    assert len(large) - len(small) == len("999995") - len("995")


def test_the_number_named_is_first_named():
    assert FIRST_NAMED == 5


# ---------- test 7: the sentence and the MCP list bound agree ----------

def test_a_named_list_and_a_bounded_mcp_list_keep_the_order_and_account_for_every_item():
    items = [f"f{index:02}.py" for index in range(30)]
    sentence = named_then_counted(items)
    named = sentence.split(", and ")[0].split(", ")
    assert named == items[:FIRST_NAMED]  # the same order as the list, its first items
    rest = int(sentence.rsplit("and ", 1)[1].split(" ")[0])
    assert len(named) + rest == 30  # every item accounted for
    words = bound_words("skips", 30, "records", True)
    assert f"the first {SKIPS_SHOWN} of 30 records" in words and f"the other {30 - SKIPS_SHOWN}" in words
