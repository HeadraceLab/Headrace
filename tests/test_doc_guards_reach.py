"""The three guards of the documents (English, quotes of program output, HTML tags) take one list of the documents,
tests/_documents.documents (every Markdown file at the repository's root and under docs/), each but the exclusions it
names with their reasons, so a document added tomorrow reaches all three (review of engine-matrix, L1; the lead's
ruling 4 of 2026-12-01)"""
import test_doc_no_html_tags as html
import test_doc_quotes_match_source as quotes
import test_english_docs as english
from _documents import documents

GUARDS = {"english": (english, {}), "quotes": (quotes, quotes.NOT_QUOTING), "html": (html, html.RECORDS)}


def test_a_markdown_file_added_at_the_root_or_under_docs_reaches_the_three_guards(tmp_path):
    """Mutants r-2, r-3, 13: a guard back to a list of its own"""
    (tmp_path / "docs").mkdir()
    (tmp_path / "NEW.md").write_text("x\n", encoding="utf-8")
    (tmp_path / "docs" / "NEW.md").write_text("x\n", encoding="utf-8")
    assert documents(tmp_path) == ["NEW.md", "docs/NEW.md"]
    for name, (guard, _) in GUARDS.items():
        assert {"NEW.md", "docs/NEW.md"} <= set(guard.documents_of(tmp_path)), name


def test_each_guard_takes_every_document_but_the_exclusions_it_names():
    for name, (guard, excluded) in GUARDS.items():
        assert set(excluded) <= set(documents()), name
        assert guard.documents_of() == [path for path in documents() if path not in excluded], name
