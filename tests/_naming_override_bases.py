"""The reader of CONFIG.md shared by tests/test_naming_override_bases.py and
tests/test_naming_override_bases_init.py."""


def _config_md() -> str:
    from pathlib import Path
    return " ".join((Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8").split())
