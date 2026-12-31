"""The user documents describe the supported interpreters only: since 0.1.1 requires Python 3.10 or later
(requires-python), README, GUIDE, CONFIG and the documents under docs/ name no Python version below 3.10. The CHANGELOG is
history and keeps the versions of earlier releases."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = ["README.md", "docs/GUIDE.md", "CONFIG.md", "docs/API.md", "docs/TESTING.md", "docs/CONTRIBUTING.md", "docs/AGENTS.md"]
VERSION = re.compile(r"(?<![\w.])3\.(\d+)(?![\w.])")
FLOOR_MINOR = 10


@pytest.mark.parametrize("doc", DOCS)
def test_document_names_no_python_below_the_floor(doc):
    path = ROOT / doc
    if not path.exists():
        pytest.skip(f"{doc} is not part of this checkout")
    old = [f"{number}: {line.strip()[:120]}"
           for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
           if any(int(m.group(1)) < FLOOR_MINOR for m in VERSION.finditer(line))]
    assert old == [], old
