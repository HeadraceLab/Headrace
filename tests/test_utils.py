"""Tests for utils module"""
from pathlib import Path
from headrace.utils import detect_language, get_logger, write_log, to_dict, safe_get


class TestDetectLanguage:
    def test_python_project(self):
        lang = detect_language(Path("."), gitignore=None)
        assert lang == "python"

    def test_with_setup_py(self, tmp_path):
        (tmp_path / "setup.py").touch()
        lang = detect_language(tmp_path, gitignore=None)
        assert lang == "python"

    def test_with_package_json(self, tmp_path):
        (tmp_path / "package.json").touch()
        lang = detect_language(tmp_path, gitignore=None)
        assert lang == "javascript"

    def test_with_tsconfig(self, tmp_path):
        (tmp_path / "package.json").touch()
        (tmp_path / "tsconfig.json").touch()
        lang = detect_language(tmp_path, gitignore=None)
        assert lang == "typescript"

    def test_with_cargo_toml(self, tmp_path):
        (tmp_path / "Cargo.toml").touch()
        lang = detect_language(tmp_path, gitignore=None)
        assert lang == "rust"

    def test_with_go_mod(self, tmp_path):
        (tmp_path / "go.mod").touch()
        lang = detect_language(tmp_path, gitignore=None)
        assert lang == "go"

    def test_with_pom_xml(self, tmp_path):
        (tmp_path / "pom.xml").touch()
        lang = detect_language(tmp_path, gitignore=None)
        assert lang == "java"

    def test_default_python(self, tmp_path):
        lang = detect_language(tmp_path, gitignore=None)
        assert lang == "python"


class TestGetLogger:
    def test_get_logger(self):
        logger = get_logger("test_logger")
        assert logger is not None
        assert logger.name == "test_logger"


class TestWriteLog:
    def test_write_log_info(self):
        write_log("test message", "info")

    def test_write_log_error(self):
        write_log("error message", "error")


class TestToDict:
    def test_with_dict(self):
        d = {"a": 1, "b": 2}
        assert to_dict(d) == d

    def test_with_object(self):
        class Obj:
            def __init__(self):
                self.x = 1
                self.y = 2
        result = to_dict(Obj())
        assert result["x"] == 1
        assert result["y"] == 2

    def test_with_value(self):
        result = to_dict(42)
        assert result == {"value": 42}


class TestSafeGet:
    def test_simple_key(self):
        d = {"a": 1}
        assert safe_get(d, "a") == 1

    def test_nested_key(self):
        d = {"a": {"b": {"c": 3}}}
        assert safe_get(d, "a", "b", "c") == 3

    def test_missing_key(self):
        d = {"a": 1}
        assert safe_get(d, "b") is None

    def test_default_value(self):
        d = {}
        assert safe_get(d, "a", default=99) == 99
