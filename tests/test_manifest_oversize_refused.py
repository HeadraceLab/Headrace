"""A Cargo.toml, go.mod or go.work larger than its cap (1 MB) is refused with the warning an oversize manifest of
PHP, C#, R and Swift gets, and is no longer parsed cut short at the cap without a word (line R-C, ruling 3)."""
import logging
from pathlib import Path

CAP = 1 << 20


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def _padded(head: str, comment: str) -> str:
    """head, then comment lines past the cap"""
    line = comment + " " + "x" * 70 + "\n"
    return head + line * (CAP // len(line) + 2)


def test_an_oversize_cargo_manifest_is_refused_with_the_warning(tmp_path, caplog):
    from headrace.rust_crates import _read_manifest
    (tmp_path / "Cargo.toml").write_text(_padded('[package]\nname = "big"\n', "#"), encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert _read_manifest(tmp_path, "") is None
    assert _warnings(caplog) == [f"Cargo.toml is larger than {CAP} bytes; its crates are not used to resolve Rust imports"]


def test_an_oversize_go_mod_is_refused_with_the_warning(tmp_path, caplog):
    from headrace.go_modules import _read_module_path
    (tmp_path / "go.mod").write_text(_padded("module example.com/big\n", "//"), encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert _read_module_path(Path(tmp_path), "") is None
    assert _warnings(caplog) == [f"go.mod is larger than {CAP} bytes; its module is not used to resolve Go imports"]


def test_an_oversize_go_work_is_refused_with_the_warning(tmp_path, caplog):
    from headrace.go_modules import _read_text
    (tmp_path / "go.work").write_text(_padded("go 1.22\nuse ./a\n", "//"), encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert _read_text(Path(tmp_path), "", "go.work") is None
    assert _warnings(caplog) == [f"go.work is larger than {CAP} bytes; its modules are not used to resolve Go imports"]
