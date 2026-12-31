"""
Config family files - the family files beside the shared rules file, read into the family rules (step D2 of rules per
language, rulings F2 to F4 and M7; the designer's answers C1 and C3; CONFIG section "Rules per language")

A family file (config_files.rules_files) holds at its top level the sections family rules may hold, without a languages
wrapper. It is read with the limits and the loader of the shared file (ConfigManager._load_yaml) and validated by the
code that reads the languages section (config_family.family_rules_read); its problems are logged in the forms of the
shared file, the family file named as the file. One that cannot be read or parsed, or is not a mapping, gives its
family the level below, the shared rules, and is logged. A family file is used in place of the family's section, which
is logged as well. A file rules.<x>.yaml whose x is reserved or no family is not read and is logged. Nothing raises.
"""

from typing import Dict, NamedTuple, Optional

from .config_files import FAMILY_FILE, RulesFiles, unloaded_reason
from .config_family import family_rules_read
from .config_family_levels import is_source
from .languages import FAMILY_NAMES, LANGUAGE_TITLES, family_label, language_family
from .config_not_read import file_warning, loader_warning, logged_verdict, named_as
from .log import said_as

# The warnings of a family file that cannot be read, cannot be parsed, or whose top level is not a mapping: its family
# takes the shared rules (M7, C3; ConfigManager._load_yaml)
FILE_MESSAGES = ("rules file cannot be read, using {level}: {path} ({reason})",
                 "rules file cannot be parsed, using {level}: {path} ({reason})",
                 "rules file top level should be a mapping, using {level}: {path}")
# The level a whole family file that cannot be read names when the languages entry stands in (R3-12, R3-10);
# otherwise config_family_levels.section_level names it
FILE_LEVELS = ("languages.{family} of the shared rules",)
# The end of the message for a file rules.<x>.yaml whose x is no family and no reserved name (a warning, answer C1)
UNKNOWN_FILE = "is not named for a language family, ignored"


class FamilyFiles(NamedTuple):
    """The record of the family files of a configuration (ConfigManager.family_files): the files found (rules_files),
    the family files read by family and those that could not be read or parsed or whose top level is not a mapping;
    shown(family) names a family file as the program prints paths"""
    found: RulesFiles
    loaded: Dict[str, str]
    unreadable: Dict[str, str]
    shown_paths: Dict[str, str]
    sources: tuple = ()  # the families whose file is a source of their rules (config_family_levels.source_keys; R3-00)

    def shown(self, family: str) -> Optional[str]:
        return self.shown_paths.get(family)

    def paths(self):
        """Every file rules.<x>.yaml found: the family files, the reserved and the unknown names"""
        return [*self.found.family.values(), *self.found.reserved.values(), *self.found.unknown.values()]


def _warn(manager, path: str):
    return lambda message: loader_warning(manager, path, message)


class _ConfigFamilyFiles:
    """ConfigManager's family files (a mixin; see config.ConfigManager)"""

    @property
    def family_files(self) -> FamilyFiles:
        """The record of the family files (FamilyFiles), after the configuration was loaded"""
        self.config
        return self._family_record or FamilyFiles(RulesFiles(None, "", {}, {}, {}), {}, {}, {})

    @property
    def rules_named_at_launch(self) -> bool:
        """Whether the rules files in use were named at launch (--config, HEADRACE_CONFIG: config_files.RulesFiles.given),
        so that their paths are the user's words; False when they are found at Headrace's default place (.headrace/),
        whose fixed names are its own (the designer's answer 5 of 2026-12-18)"""
        self.config  # reading the rules finds the files in use (config_files.rules_files)
        found = getattr(self, "_files", None)
        return found is not None and found.given is not None

    def _family_data(self) -> Dict[str, Dict]:
        """The family files as read, {family: mapping}, the unreadable ones left out; logs what is not read (the
        reserved and unknown names, the files that cannot be read); {} when no files were looked for"""
        found = getattr(self, "_files", None)
        if found is None:
            return {}
        for name, path in found.reserved.items():
            family = language_family(name)
            file_warning(self, path, f"is reserved, not read ({LANGUAGE_TITLES[name]} belongs to the family "
                                     f"{family_label(family)}; use {FAMILY_FILE.format(family)})")
        if found.unlisted:  # rules check names it (an error: whether a family file is there cannot be told)
            logged_verdict(self, f"family files cannot be listed, so none is read: {found.unlisted}", None)
        for path in found.unknown.values():
            file_warning(self, path, said_as(f"{UNKNOWN_FILE} (the families: {', '.join(map(family_label, FAMILY_NAMES))})",
                                          "warning"))  # a stray or backup file: a warning (the designer's answer C1)
        data, loaded, unreadable = {}, {}, {}
        self._family_pending = []  # the warnings of the files that cannot be read, logged with their level
        for family, path in found.family.items():
            read = self._load_yaml(path, FILE_MESSAGES, lambda text, *rest, family=family:
                                   self._family_pending.append((family, text, rest)))
            (loaded if read is not None else unreadable)[family] = path
            if read is not None:
                data[family] = read
        self.family_unloaded_reasons = {family: unloaded_reason(text, found.family[family], *rest[1:])
                                        for family, text, rest in self._family_pending}
        shown = {family: self._shown(path) for family, path in found.family.items()}
        sources = tuple(family for family in data if is_source(family, data[family]))
        self._family_record = FamilyFiles(found, loaded, unreadable, shown, sources)
        return data

    def _refused_family_files(self, config: Dict) -> None:
        """Each family file refused while it was read (config_not_read.refuse, for one of its REFUSAL_KINDS) made a
        file that cannot be loaded, as one that cannot be parsed is: it moves from the files loaded to those that cannot
        be, with its reason, and its rules leave config (its family's files then fail with its finding,
        core_rules_file.family_unloaded_of)"""
        from .config_not_read import refusal_of
        record = self._family_record
        for family, path in list(record.loaded.items()) if record is not None else ():
            reason = refusal_of(self, path)
            if reason is None:
                continue
            record.unreadable[family] = record.loaded.pop(family)
            self.family_unloaded_reasons = {**getattr(self, "family_unloaded_reasons", {}), family: reason}
            languages = config.get("languages") or {}
            if getattr(languages.get(family), "source", None) is not None:
                del languages[family]

    def family_files_replacing(self) -> Dict[str, str]:
        """The family files that are sources (FamilyFiles.sources), by family, each named as a file beside the shared
        file (rules.<family>.yaml): the files that replace their family's languages entry when it is a source too
        (R3-10, R3-13)"""
        record = self._family_record
        return {family: FAMILY_FILE.format(family) for family in (record.sources if record is not None else ())}

    def _shown(self, path: str) -> str:
        inside = self.path_in_project(path)
        return inside if inside is not None else str(path)

    def _family_files_read(self, config: Dict, data: Dict[str, Dict], normalizers, shared=None) -> None:
        """The family files as read (data) normalized into config["languages"]: a file that is a source in place of its
        family's section; one that cannot be read or sets no key is no source, and the section stands in (R3-10).
        shared: the shared rules file as read (None: none was read). The warning of a file that cannot be read names its level"""
        primary = getattr(self, "reach_language", None) or getattr(self, "language", None)
        for family, text, rest in getattr(self, "_family_pending", ()):
            level = _file_level(config, family, primary, shared)
            logged_verdict(self, text.replace("{level}", level, 1), self._shown_given(self._files.family[family]),
                           named_as(text).replace("{level}", level, 1), "error", *rest[1:])
        self._family_pending = []
        record = self._family_record
        if record is None or not record.found.family:
            return
        result = dict(config.get("languages") or {})  # the section's families first, in the order written
        for family in record.found.family:
            if family in record.sources:
                result.pop(family, None)  # not read from the section (normalize_languages_section)
            if family in data:  # read for its messages as well when it is no source; then it adds nothing
                family_rules_read(result, family, "", data[family], config, _warn(self, record.loaded[family]),
                                  normalizers, primary, source=record.shown(family), shared=shared)
        if result:
            config["languages"] = result
        else:
            config.pop("languages", None)


def _file_level(config: Dict, family: str, primary: Optional[str], shared) -> str:
    """The level a family file that cannot be read leaves its family (FILE_LEVELS): the languages entry that stands
    in, else the level of all its keys (config_family_levels.section_level: the shared rules, the built-in defaults,
    or both with the pointer to rules check --families)"""
    from .config_family_levels import section_level
    entry = (config.get("languages") or {}).get(family)
    if entry is not None and getattr(entry, "source", None) is None:
        return FILE_LEVELS[0].format(family=family)
    return section_level(config, family, language_family(primary), shared)
