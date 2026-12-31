"""Review round 9, F8: the hygiene check exempts only the body of if __name__ == "__main__":, and else and elif
branches are checked as usual.

When the main guard matched, the whole if statement used to be skipped, yet the else / elif branches are exactly
what runs at import time (when pytest imports the module, __name__ is not "__main__"), so a sys.exit in them would
abort the entire test run without being caught.
"""
import importlib.util
from pathlib import Path

import pytest


def _hygiene_module():
    path = Path(__file__).resolve().parent / "test_release_hygiene.py"
    spec = importlib.util.spec_from_file_location("_hygiene_under_test_r9", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("source, expected", [
    # the else branch runs at import time
    ("import sys\nif __name__ == '__main__':\n    pass\nelse:\n    sys.exit(1)\n", [5]),
    ("if '__main__' == __name__:\n    pass\nelse:\n    exit()\n", [4]),
    # both the condition and the body of elif run at import time
    ("import sys\nif __name__ == '__main__':\n    pass\nelif True:\n    sys.exit(2)\n", [5]),
    ("import sys\nif __name__ == '__main__':\n    pass\nelif sys.exit(3):\n    pass\n", [4]),
    ("import os\nif __name__ == '__main__':\n    pass\nelif False:\n    pass\nelse:\n    os._exit(4)\n", [7]),
    # the body is still exempt; with both a body and an else, only the else is reported
    ("import sys\nif __name__ == '__main__':\n    sys.exit(0)\nelse:\n    pass\n", []),
    ("import sys\nif __name__ == '__main__':\n    sys.exit(0)\nelse:\n    quit()\n", [5]),
    # a function body inside else does not run at import time
    ("if __name__ == '__main__':\n    pass\nelse:\n    def f():\n        exit()\n", []),
])
def test_main_guard_exempts_only_its_body(tmp_path, source, expected):
    hygiene = _hygiene_module()
    path = tmp_path / "test_x.py"
    path.write_text(source, encoding="utf-8")
    assert hygiene._module_level_exit_calls(path) == expected
