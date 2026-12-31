"""AZL-31, D-sound: no well-formed file gets a note of code that does not close, in any entry point that carries
one (check_new_code, skipped_checks, naming_skips). The files: the review's two corpora (stress files of every
language's lexing and 67 small probes: JSX/TSX text with an apostrophe, a quote or a bracket, C# headers written
once per #if branch, regexes in every position, raw strings, heredocs, R Markdown, ...), each checked in its language's
sample project. A note is the only output AZL-31 adds, so with none the output is main's."""
import pytest

from conformance.language_samples import RULES, SAMPLES
from conformance.wellformed_corpus_a import F as CORPUS_A
from conformance.wellformed_corpus_b import F as CORPUS_B
from conformance.wellformed_probes import P
from conformance.wellformed_probes2 import P as P2
from headrace import Headrace

CASES = [(path.split("/", 1)[0], path.split("/", 1)[1], text) for path, text in {**CORPUS_A, **CORPUS_B}.items()]
CASES += [(language, rel, text) for language, rel, text in [*P.values(), *P2.values()]]
IDS = list({**CORPUS_A, **CORPUS_B}) + list(P) + list(P2)
UNCLOSED_WORDS = ("do not close", "does not close")


@pytest.fixture(scope="module")
def guards(tmp_path_factory):
    found = {}
    for language, sample in SAMPLES.items():
        root = tmp_path_factory.mktemp(f"wf-{language}")
        rules = RULES.format(language=language, views=sample["views"], repositories=sample["repositories"])
        files = {**sample["files"],
                 ".headrace/rules.yaml": rules.replace("forbidden_patterns:\n", "forbidden_patterns:\n  dangerous_calls: true\n")}
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        found[language] = Headrace(str(root))
    return found


@pytest.mark.parametrize("language,rel,text", CASES, ids=IDS)
def test_well_formed_code_gets_no_note(language, rel, text, guards):
    guard = guards[language]
    notes = list(guard.check_new_code(rel, text).skipped_checks) + guard.skipped_checks(rel, text) + \
        guard.naming_skips(text, rel)
    assert [note for note in notes if any(words in str(note) for words in UNCLOSED_WORDS)] == []
