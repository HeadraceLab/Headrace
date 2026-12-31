"""Every place that reads or probes a file Headrace loads as settings goes through config_loaded_files or stands in its
table OTHER_READERS with its reason (the lead's ruling of 2026-11-30 on the review's table of ten other readers): the
source of the configuration modules (config*, enforcement*, rule_ui, team, cli_init*, mcp_retry, mcp_notes) is
searched for the raw calls that read or probe a file (READS), and each function that makes one is named in
OTHER_READERS or in NOT_LOADED_FILES (what else it reads), so that another raw reader cannot appear unseen. A probe made
through the one function unsearchable.presence is not such a call and is not in READS: RuleUI._as_written and
RuleUI._no_rules_file ask it whether the rules file is there (the lead's ruling 2 of 2026-12-06), as
enforcement_policy does, and this guard does not see them; tests/test_is_it_there_one_function.py holds that every
probe outside presence is listed."""
import ast
import re
from pathlib import Path

from headrace.config_loaded_files import NOT_LOADED_FILES, OTHER_READERS

SRC = Path(__file__).resolve().parent.parent / "src" / "headrace"
MODULES = re.compile(r"(config|enforcement|rule_ui|team|cli_init|mcp_retry|mcp_notes)")
# load_yaml: the one reader of YAML (yaml_reading, repair line R-E), which the parsers of a rules file call
READS = re.compile(r"read_config_text\(|read_small_file\(|safe_read_text\(|yaml\.(safe_)?load\(|(?<![\w.])load_yaml\(|"
                   r"json\.loads?\(|"
                   r"os\.path\.l?exists\(|os\.scandir\(|os\.stat\(|os\.lstat\(|path_exists\(|\.exists\(\)|"
                   r"\.read_text\(|\bopen\(|os\.readlink\(|read_bytes\(|"
                   # the one reader of repository files (line R-C) and its two forms
                   r"read_repository_file\(|read_repository_text\(|read_rules_file\(|"
                   # and the one load, which reads with it and makes the file's model (line K4)
                   r"load_repository_file\(|"
                   # and the reader of source files through it, which decodes them as their language reads them (R-F)
                   r"read_source_file\(")


def _readers():
    found = set()
    for path in sorted(SRC.glob("*.py")):
        if not MODULES.match(path.stem) or path.stem == "config_loaded_files":
            continue
        text = path.read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and READS.search(
                    ast.get_source_segment(text, node) or ""):
                found.add(f"{path.stem}.{node.name}")
    return found


def test_every_reader_of_the_configuration_modules_is_in_a_table():
    found = _readers()
    assert found - set(OTHER_READERS) - set(NOT_LOADED_FILES) == set()


def test_no_row_of_the_tables_is_stale():
    found = _readers()
    assert (set(OTHER_READERS) | set(NOT_LOADED_FILES)) - found == set()
