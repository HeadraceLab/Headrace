"""
RuleUI - rule templates and configuration

Rule templates, a read/write API for a file of the set of rules (.headrace/rules.yaml, or a family file
.headrace/rules.<family>.yaml with RuleUI(family=...)), and a read-only HTML preview page (generate_html).
The package contains no HTTP server: the preview page only shows the current settings and the available
templates; to change them, use this module's API or edit rules.yaml directly.

Construction and read-only operations write no files; writes do not follow symlinks and replace atomically.
When rules.yaml cannot be read, fails to parse or is not a mapping, load_config raises RuleConfigError, the
modifying methods return False and the original file stays unchanged.
"""

import copy
import errno
import functools
import html
import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .config_files import family_path
from .config_keys import size_default
from .rule_templates_tables import TEMPLATES, registry_template_body, template_family  # below config (K1, C06-4)
from .rule_templates_tables import (  # noqa: F401  (re-exported: moved to rule_templates_tables)
    LAYOUT_FRAMEWORK_TEMPLATES, R_FRAMEWORK_TEMPLATES, RuleTemplate)
from .config_fallback import fallback_config, page_fallback, reach_of, to_write
from .languages import language_family
from .safe_io import path_exists, path_is_dir
from .repository_files import FILE_KINDS, as_text_mode, read_repository_file, read_repository_text
from .utils import error_reason, safe_write_text, write_log, write_text_in_dir

RULES_FILE = ".headrace/rules.yaml"


@functools.lru_cache(maxsize=None)
def _rules_dumper():
    """The YAML writer of the rules file: PyYAML's safe writer, with a string that holds U+0085 written in double
    quotes (PyYAML writes it into a single-quoted scalar, where its reader takes it for a line break and folds it into
    a space; rework R2-1 of 2026-11-13)"""
    import yaml

    class RulesDumper(yaml.SafeDumper):
        pass

    RulesDumper.add_representer(str, lambda dumper, value: dumper.represent_scalar(
        "tag:yaml.org,2002:str", value, style='"' if "\x85" in value else None))
    from .config_renamed import RenamedRules  # a level read under an old section name is a mapping (q32 L2)
    RulesDumper.add_representer(RenamedRules, yaml.SafeDumper.represent_dict)
    return RulesDumper


def dump_rules_yaml(rules, sort_keys: bool = False) -> str:
    """rules as the YAML text of a rules file (block style, Unicode kept; in the order of the mappings unless
    sort_keys), written by the YAML writer so that every value, a name from the project included, reads back as it
    was. headrace init and save_config write the rules file through here."""
    import yaml
    return yaml.dump(rules, Dumper=_rules_dumper(), sort_keys=sort_keys, default_flow_style=False, allow_unicode=True)


class RuleConfigError(ValueError):
    """rules.yaml cannot be read (symlink, permissions, encoding), is not valid YAML, contains a value that cannot
    be constructed or is nested too deep, or its top level is not a mapping"""


def _shown(value):
    """A size limit as the preview page shows it: off where the methods-per-class check is off (None)"""
    return "off" if value is None else value


def _deep_merge(base: Dict, update: Dict) -> Dict:
    """Deep-merge update into base (modifies base in place and returns it): keys whose values are mappings on
    both sides are merged recursively; otherwise update wins"""
    for key, value in update.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = copy.deepcopy(value)
    return base


def _reason(error: BaseException) -> str:
    return error_reason(error) if isinstance(error, OSError) else (str(error) or type(error).__name__)


# What a writer says before it writes a rules file that holds comments, which the YAML writer does not keep (the
# designer's ruling 12 of 2026-12-14: say so before writing, or refuse and name the file)
COMMENTS_DROPPED = "{file} is written anew through the YAML writer: its comments are not kept"


def holds_comments(project_path, rel: str) -> bool:
    """Whether the rules file at rel (project-relative) exists and holds a comment line, read through the one reader as
    load_config reads it (a refusal, recorded by the reader, answers False)"""
    try:
        text = read_repository_text(project_path, rel, FILE_KINDS["rules_preview"])
    except (OSError, ValueError):
        return False
    return any(line.lstrip().startswith("#") for line in text.splitlines())


def _reachable(project_path: Path) -> bool:
    """Whether the project directory can be reached (its absolute path formed), asked silently: _unreachable says it"""
    try:
        os.path.abspath(project_path)
    except OSError:
        return False
    return True


def _unreachable(project_path: Path) -> bool:
    """Whether the project directory cannot be reached, its absolute path not to be formed (a relative project path
    while the current directory is gone), logged as save_config logs a failed write: the one place every writer of the
    rules file asks before it reads or writes (save_config and update_config, and through them apply_template,
    reset_config and import_config), so that all five answer False there with save_config's words and none raises
    from load_config's fallback (RU-CWD)"""
    try:
        os.path.abspath(project_path)
    except OSError as e:
        write_log(f"rule configuration save failed: {_reason(e)}", "warning")
        return True
    return False


class RuleUI:
    """Rule customization UI"""
    
    # Predefined rule templates: the list of rule_templates_tables, moved there below config (design K1, row C06-4); the
    # same object, so a caller that reads or changes RuleUI.TEMPLATES reads or changes the one list
    TEMPLATES = TEMPLATES
    
    def __init__(self, project_path: str = ".", family: Optional[str] = None):
        """family: the file of the set this instance reads and writes, the family file .headrace/rules.<family>.yaml of a
        language family (ValueError for a name that is no family's); None for the rules file (step D3)"""
        from .languages import FAMILY_NAMES
        if family is not None and family not in FAMILY_NAMES:
            raise ValueError(f"'{family}' is not a language family (one of: {', '.join(FAMILY_NAMES)})")
        self.family = family
        self.rules_file = RULES_FILE if family is None else family_path(family)
        self.project_path = Path(project_path)
        if not path_is_dir(self.project_path):
            if path_exists(self.project_path):
                raise NotADirectoryError(errno.ENOTDIR, "project path is not a directory", str(project_path))
            raise FileNotFoundError(errno.ENOENT, "project directory does not exist", str(project_path))
        # Do not create .headrace on construction: it is created on the first save
        self.config_dir = self.project_path / ".headrace"
        self.config_file = self.project_path / self.rules_file
        # Why the last export_config was refused before it wrote (the second opinion closes its path, or the rules file
        # cannot be loaded: core_second_opinion_exports.export_refusal), None when it was not or before any: the caller
        # reads the reason beside the answer False (the designer's words of 2026-12-22, a closure says why)
        self.export_refusal: Optional[str] = None
    
    def get_templates(self, category: Optional[str] = None) -> List[Dict]:
        """Get the rule templates
        
        Args:
            category: category filter (preset, language, framework, all)
            
        Returns:
            List of templates
        """
        templates = self.TEMPLATES
        
        if category and category != "all":
            templates = [t for t in templates if t.category == category]
        
        return [
            {
                "name": t.name,
                "description": t.description,
                "category": t.category,
                "is_default": t.is_default,
            }
            for t in templates
        ]
    
    def get_template_config(self, template_name: str) -> Optional[Dict]:
        """Get a template's config (a copy; modifying it does not affect the template itself)
        
        Args:
            template_name: template name
            
        Returns:
            The template config, or None if it does not exist
        """
        for template in self.TEMPLATES:
            if template.name == template_name:
                config = copy.deepcopy(template.config)
                if template.naming_language:
                    from .checkers.naming import NamingChecker
                    config["naming"] = NamingChecker.default_naming(template.naming_language)
                return config
        return None
    
    def apply_template(self, template_name: str) -> bool:
        """Apply a template: override only the settings the template covers (deep merge) and keep the others,
        such as layers; on a family file, the family's standard template with the registry's naming in full
        (registry_template_body, S0 B-19)
        
        Args:
            template_name: template name
            
        Returns:
            Whether it succeeded (False if the template does not exist, rules.yaml cannot be read or the write
            fails)
        """
        config = self.get_template_config(template_name)
        if config is None:
            return False
        if self.family is not None and template_family(template_name) != self.family:
            write_log(f"only the family's own standard template applies to {self.rules_file}, not applied", "warning")
            return False
        if self.family is not None:  # a family file: the registry's body (S0 B-19)
            config = registry_template_body(template_name)
        if self.family is None and config.get("size") and _reachable(self.project_path) and self._family_blocks():
            return self._preset_in_place(template_name, config["size"])  # the designer's ruling 6 (a)
        return self.update_config(config)
    
    def load_config(self) -> Dict:
        """Load the current config; when rules.yaml does not exist, return the naming defaults of the project's
        language the shared rules reach and the size limits in effect (config_fallback). Uses the same loader as
        ConfigManager (config.RulesYamlLoader): values that look like dates or times are kept as strings.
        
        Raises:
            RuleConfigError: rules.yaml cannot be read, is not valid YAML, contains a value that cannot be
                constructed (for example !!int abc, !!bool maybe) or is nested too deep, its aliases make it one
                that cannot be loaded (yaml_reading.ExpansionError, said in its own words), or its top level is not
                a mapping (an empty file counts as an empty mapping)
        """
        import yaml
        from .config_enforcement import RulesYamlLoader  # as config re-exports it, without a cycle
        from .yaml_reading import ExpansionError, load_yaml
        
        try:
            text = read_repository_text(self.project_path, self.rules_file, FILE_KINDS["rules_preview"])
        except FileNotFoundError:
            if self.family is not None:  # a family without a family file has no rules of its own
                return {}
            return fallback_config(self.project_path)
        except (OSError, ValueError) as e:
            raise RuleConfigError(f"cannot read {self.rules_file} ({_reason(e)})") from None
        try:
            config = load_yaml(text, RulesYamlLoader)
        except ExpansionError as e:  # valid YAML that cannot be loaded: what happened, in plain words (M3, look of 12-18)
            raise RuleConfigError(f"{self.rules_file} cannot be loaded: {e.problem}") from None
        except yaml.YAMLError as e:
            raise RuleConfigError(f"{self.rules_file} is not valid YAML ({type(e).__name__})") from None
        # ValueError, KeyError etc. while constructing values, and RecursionError when nested too deep: the set
        # of exception types is open-ended
        except Exception as e:
            raise RuleConfigError(f"{self.rules_file} cannot be parsed ({type(e).__name__})") from None
        if config is None:
            return {}
        if not isinstance(config, dict):
            raise RuleConfigError(f"the top level of {self.rules_file} must be a mapping")
        return config
    
    def save_config(self, config: Dict) -> bool:
        """Save the config (writes the whole of rules.yaml; symlinks not followed, atomic replace), as it is given:
        written means chosen, and load_config's fallback supplies no size limit (each language family's built-in
        limits apply; design A), so nothing is left out
        
        Args:
            config: config dict
            
        Returns:
            Whether it succeeded (False, with the original file unchanged, if it is not a mapping, contains a
            value that cannot be written as YAML (nesting too deep included) or the write fails)
        """
        import yaml
        
        if not isinstance(config, dict):
            write_log("rule configuration must be a mapping, not saved", "warning")
            return False
        if _unreachable(self.project_path):
            return False
        try:
            text = dump_rules_yaml(config, sort_keys=True)
            if holds_comments(self.project_path, self.rules_file):  # said before writing (ruling 12)
                write_log(COMMENTS_DROPPED.format(file=self.rules_file), "info")
            safe_write_text(self.project_path, self.rules_file, text)
        except (OSError, ValueError, yaml.YAMLError) as e:
            write_log(f"rule configuration save failed: {_reason(e)}", "warning")
            return False
        except RecursionError:
            # PyYAML's output is pure Python recursion and uses more stack frames per level than loading does,
            # so a rules.yaml that can be read may still fail to be written
            write_log("rule configuration save failed: nested too deeply to be written as YAML", "warning")
            return False
        return True
    
    def _no_rules_file(self) -> bool:
        """Whether there is no rules file to read, asked of the one function (unsearchable.presence, as a reader asks:
        a link that leads nowhere is not there); a file that cannot be told is there, and reading it says why"""
        from .unsearchable import ABSENT, presence
        return presence(self.config_file, follow=True).answer == ABSENT
    
    def update_config(self, updates: Dict) -> bool:
        """Update the config (deep-merged into the current settings)
        
        Args:
            updates: the config to update
            
        Returns:
            Whether it succeeded (False, with the original file unchanged, if updates is not a mapping, rules.yaml
            cannot be read, the merged result cannot be written as YAML (nesting too deep included) or the write
            fails)
        """
        if not isinstance(updates, dict):
            write_log("rule configuration update must be a mapping, not saved", "warning")
            return False
        if _unreachable(self.project_path):
            return False
        try:
            config = to_write(self.load_config(), self.family is None and self._no_rules_file())
        except RuleConfigError as e:
            write_log(f"{e}, not changed", "warning")
            return False
        try:
            merged = _deep_merge(config, updates)
        except RecursionError:
            # Copying an extremely deeply nested value (copy.deepcopy) is recursive: handled the same as a
            # failure to write
            write_log("rule configuration save failed: nested too deeply to be written as YAML", "warning")
            return False
        return self.save_config(merged)
    
    def _family_blocks(self) -> Dict[str, Tuple[Optional[str], Dict]]:
        """{family: (its family file's name, None for languages.<family> of the rules file; its rules)} of each family
        whose rules hold a block: a family file that is a source of its family's rules (config_family_levels.
        is_source; the languages entry is not read beside it) and that writes a size, else the rules file's languages
        entry that writes a size; {} when the rules file cannot be read"""
        from .languages import FAMILY_NAMES
        try:
            shared = self.load_config() if not self._no_rules_file() else {}
        except RuleConfigError:
            return {}
        found: Dict[str, Tuple[Optional[str], Dict]] = {}
        section = shared.get("languages") if isinstance(shared.get("languages"), dict) else {}
        for family, rules in section.items():
            if isinstance(rules, dict) and isinstance(rules.get("size"), dict):
                found[family] = (None, rules)
        for family in FAMILY_NAMES:
            try:
                own = RuleUI(str(self.project_path), family=family).load_config()
            except RuleConfigError:
                continue
            from .config_family_levels import is_source
            if is_source(family, own):  # the family's rules are this file's: its block, or none
                found.pop(family, None)
                if isinstance(own.get("size"), dict):
                    found[family] = (family_path(family), own)
        return found

    def _preset_in_place(self, name: str, preset: Dict) -> bool:
        """A preset on a set of rules that writes family blocks (the designer's ruling 6 (a) of 2026-12-14): its limits
        written in place into each block (config_size_block.preset_in_place), every other key kept, none deleted; and
        into the shared size as main writes it, so that a family without a block gets the preset as on main (the
        lead's ruling 1 after the independent look). The rules file and each family file holding a block are rewritten
        through the YAML writer (comments not kept); one log line says per family the old and the new value, the shared
        section's and the families that take the preset from it, and names the files (the writers return a bool); a
        failed write logs what was written before it (L3)"""
        from .config_path_rules import limit_in_effect, size_entries
        from .config_size_block import preset_in_place, preset_summary
        blocks = self._family_blocks()
        languages, changes = preset_in_place({family: rules for family, (_, rules) in blocks.items()}, preset, blocks)
        rules_before = self.load_config()  # the value in effect before the preset, read and composed as the check does
        in_effect = {**rules_before, "languages": {family: rules for family, (_, rules) in blocks.items()}}
        effect = {(family, key): limit_in_effect(in_effect, family, key, RULES_FILE) for family, key, _, new in changes
                  if new is not None}
        written: List[str] = []
        shared = self.load_config()
        before = dict(shared.get("size") or {}) if isinstance(shared.get("size"), dict) else {}
        shared["size"] = {**before, **preset}
        for family, (path, _) in blocks.items():
            if path is None:
                shared["languages"][family] = languages[family]
        steps = [(RULES_FILE, lambda: self.save_config(shared))] + [
            (path, lambda family=family: RuleUI(str(self.project_path), family=family).save_config(languages[family]))
            for family, (path, _) in blocks.items() if path is not None]
        for path, write in steps:
            if not write():
                if written:
                    write_log(f"the preset {name} was written into {', '.join(written)} before {path} failed", "warning")
                return False
            written.append(path)
        shared_changes = [(key, before.get(key), value, key in before) for key, value in preset.items()]
        entries = size_entries(in_effect, tuple(preset), self.project_path)  # their files keep the entry's value (L2)
        write_log(preset_summary(name, changes, written, shared_changes, effect, entries), "info")
        return True

    def reset_config(self) -> bool:
        """Reset to the default config: the size limits revert to the strict template's; the other settings, the
        naming among them, are kept (the template holds no naming style)"""
        return self.apply_template("strict")
    
    def export_config(self, output_path: str) -> bool:
        """Export the config (JSON, written to the location given by the caller; atomic replace, and when the
        target is a symlink the link itself is replaced)
        
        Args:
            output_path: output path
            
        Returns:
            Whether it succeeded
        """
        from .core_second_opinion_exports import export_refusal  # it asks first, as every writer (invariant 3)
        self.export_refusal = export_refusal(self.project_path, output_path, "rule configuration export")
        if self.export_refusal is not None:
            return False
        try:
            config = to_write(self.load_config(), self.family is None and self._no_rules_file())
            target = Path(output_path)
            write_text_in_dir(target.parent, target.name, json.dumps(config, indent=2, ensure_ascii=False))
            return True
        except (OSError, ValueError, TypeError) as e:
            write_log(f"rule configuration export failed: {_reason(e)}", "warning")
            return False
    
    def import_config(self, input_path: str) -> bool:
        """Import the config (a JSON object that replaces the whole of rules.yaml)
        
        Args:
            input_path: input path
            
        Returns:
            Whether it succeeded (False, with no file written, if it cannot be read, is not a JSON object or the
            write fails)
        """
        try:
            config = json.loads(as_text_mode(read_repository_file(None, input_path, FILE_KINDS["named_input"])
                                             .raise_for_refusal()))
        # json.load raises RecursionError when nested too deep; treated as unreadable
        except (OSError, ValueError, RecursionError) as e:
            write_log(f"rule configuration import failed: {_reason(e)}", "warning")
            return False
        return self.save_config(config)
    
    def generate_html(self) -> str:
        """Generate the read-only HTML preview page: the current naming and size settings and the available
        templates. Every value taken from rules.yaml is escaped.
        
        Raises:
            RuleConfigError: rules.yaml cannot be read or is not a mapping
        """
        config = self.load_config()
        templates = self.get_templates()
        config, notes = page_fallback(self.project_path, config) if self.family is None and not path_exists(
            self.config_file) else (config, [])  # what applies, with its notes (a family file, C++ and R)
        note = "".join(f'\n        <p class="note">{self._esc(text)}</p>' for text in notes)
        page = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Headrace rule configuration</title>
    {self._html_css()}
</head>
<body>
    <div class="container">
        <h1>Headrace rule configuration</h1>
        <p class="note">Read-only preview. To change the settings, edit {self.rules_file} or call RuleUI.apply_template / update_config.</p>{note}
        {self._html_naming_form(config)}
        {self._html_size_form(config)}
        {self._html_templates(templates)}
    </div>
</body>
</html>
"""
        return page
    
    def _html_css(self) -> str:
        return """<style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f5f5f5; padding: 20px; }
        .container { max-width: 800px; margin: 0 auto; }
        h1 { color: #333; margin-bottom: 20px; }
        .note { color: #666; margin-bottom: 20px; }
        .card { background: white; border-radius: 8px; padding: 20px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .card h2 { color: #666; font-size: 18px; margin-bottom: 15px; }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid #eee; padding: 8px; text-align: left; }
        th { color: #333; font-weight: 500; width: 40%; }
        code { background: #f0f0f0; padding: 2px 4px; border-radius: 3px; }
    </style>"""
    
    @staticmethod
    def _esc(value) -> str:
        return html.escape("" if value is None else str(value), quote=True)
    
    @staticmethod
    def _section(config: dict, name: str) -> dict:
        value = config.get(name, {})
        return value if isinstance(value, dict) else {}
    
    def _html_rows(self, rows) -> str:
        return "".join(f'<tr><th>{self._esc(label)}</th><td id="{self._esc(element_id)}">{self._esc(value)}</td></tr>'
                       for label, element_id, value in rows)
    
    def _html_templates(self, templates: list) -> str:
        rows = "".join(f'<tr><th><code>{self._esc(t["name"])}</code></th><td>{self._esc(t["description"])}</td></tr>'
                       for t in templates)
        return f'<div class="card"><h2>Available templates (RuleUI.apply_template)</h2><table>{rows}</table></div>'
    
    def _html_naming_form(self, config: dict) -> str:
        n = self._section(config, 'naming')
        rows = [("Function naming style", "naming_functions", n.get('functions', '')),
                ("Class naming style", "naming_classes", n.get('classes', '')),
                ("Constant naming style", "naming_constants", n.get('constants', ''))]
        return f'<div class="card"><h2>Naming rules</h2><table>{self._html_rows(rows)}</table></div>'
    
    def _html_size_form(self, config: dict) -> str:
        s = self._section(config, 'size')
        family = self.family or language_family(reach_of(self.project_path))  # the built-in values of the page's family
        rows = [(label, f"size_{key}", _shown(s.get(key, size_default(key, family)))) for label, key in
                (("Max file lines", "max_file_lines"), ("Max function lines", "max_function_lines"),
                 ("Max class methods", "max_class_methods"))]
        return f'<div class="card"><h2>Size limits</h2><table>{self._html_rows(rows)}</table></div>'
