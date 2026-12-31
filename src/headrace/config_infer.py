"""
Config infer - rule inference: layers from the directory names of a project, naming styles from its names, and the
rules file generate_rules writes; and the project languages a value names (the rules-file language key, --language and
HEADRACE_LANGUAGE: one language name, a comma-separated string of them or a list, the primary first)

The methods and tables are those of ConfigManager (config.py), which lists _ConfigInfer and _ConfigLanguages among its
bases; the inference is moved here unchanged.
"""

import copy
import os
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from .language_table import CPP_LAYER_DIRS, family_row_of_language_or_family
from .languages import language_problem
from .repository_files import as_text_mode
from .rule_templates_tables import TEMPLATES  # RuleUI.TEMPLATES, below config (design K1, row C06-4)
from .source_decoding import read_source_file
from .utils import write_log


# Directory name -> inferred layer (_ConfigInfer.LAYER_DIR_NAMES), in the order the entries are written
INFERRED_LAYER_DIR_NAMES = {
    "presentation": ("views", "view", "controllers", "controller", "templates", "web", "api", "ui", "presentation"),
    "services": ("services", "service", "business"),
    "repositories": ("repositories", "repository", "dao", "dal"),
    "models": ("models", "model", "entities", "entity", "domain"),
}


def _family_of(language):
    """The family row of a language in the table of languages (None for a value outside it)"""
    return family_row_of_language_or_family(language)


class _ConfigInfer:
    """ConfigManager's rule inference (see config.ConfigManager)"""

    # Directory name -> inferred layer, the singular Java and Kotlin package names included; the layers each layer
    # must not depend on (only layers actually generated are kept)
    LAYER_DIR_NAMES = INFERRED_LAYER_DIR_NAMES  # (the table above, whose order carve_out_comment reads)
    # The names a C++ project adds (Qt and game-engine layouts: gui/, app/, core/, engine/): the C++ family row's
    # layer_dir_names in the table of languages, as a mapping made once here (the row holds pairs, which nothing can
    # change through this mapping). A family row without them takes none: in other languages app/ is the application
    # root (Laravel's app/, Rails' app/views/) and core/ holds every layer (src/Core/Services/), so they would swallow
    # the layers below them
    CPP_LAYER_DIR_NAMES = dict(CPP_LAYER_DIRS)
    LAYER_FORBIDDEN = {
        "presentation": ["repositories"],
        "services": ["presentation"],
        "repositories": ["presentation", "services"],
        "models": [],
    }
    # The layer directories the last infer_layers left out because each holds a sub-project of another family beside
    # sources of the primary language, or is one's root with such sources directly in it: (layer, directory,
    # [(language, root), ...])
    layers_left_out: tuple = ()
    # The layer directories the last infer_layers found but wrote into no pattern because no glob of the rules file
    # can name them (checkers.path_globs.literal_glob): (layer, directory), sorted
    layers_unnamed: tuple = ()
    # The layers of the last infer_layers without and with the carve-out; while names_without_carve_out is set it gives
    # the first, so that generate_rules lets the auto rule decide on the names' layers as they are without it
    names_layers: tuple = ()
    names_without_carve_out = False

    def infer_layers(self, *, gitignore) -> List[Dict]:
        """Infer layers from the project structure: several directories of the same layer are merged into a comma-separated
        glob (<directory>/**), and forbidden_dependencies refers only to layers actually generated; hidden directories,
        virtual environments, and dependency and build directories are skipped. A directory counts only when the files
        below it include source files of the project's languages (those a scan collects: languages.scan_extensions,
        without minified JavaScript), or when it holds no files yet (a new project skeleton; hidden files such as
        .gitkeep do not count): resource directories such as src/main/resources/templates or META-INF/services are not
        layers. Directory names are matched without regard to case (Controllers, Models and Services, as ASP.NET and
        Laravel applications name them), and each pattern keeps the directory as written. In a C++ project a directory
        below include/ is never a layer of its own: the first level below it is the project's directory
        (include/<project>/), and a layer directory deeper down gives the mirrored pattern include/**/<dir>/** only to
        a layer found outside include/ (below src/, lib/ or the root: the headers of src/views/ in
        include/app/views/). Paths that the language's test-file rule matches (checkers.base.is_test_path) do not
        count toward a layer, so a directory whose sources are all tests is none, and neither is an empty directory
        where a source file of the project's languages would be a test. A pattern whose directory contains a directory
        of another inferred layer is kept, and that layer's entry is written before its own (the carve-out: src/Web/**
        after src/Web/Services/**, the first matching layer wins), the entries otherwise in the order of
        LAYER_DIR_NAMES; it is dropped (the more specific layer wins) where the two layers nest in each other both
        ways, where no scanned file below it lies outside the other layers' directories, or where its order would
        change the precedence of C++ mirrored patterns (_carved_out_layers): a file with a layer
        without the carve-out keeps it. names_layers keeps both results; names_without_carve_out gives the first. The directories of one layer nested in each other are all kept. gitignore (a GitignoreIndex, or None) leaves the directories and
        the source files the repository's .gitignore files ignore out: an ignored directory is never a layer, and
        ignored sources do not make a directory one. A sub-project of another language family
        (layer_subprojects.other_family_subprojects) is left alone: no pattern names its root, a directory that
        holds it, or a directory inside it; the layer directories left out because they hold one beside sources of
        the primary language, or are one's root with such sources directly in them, are kept in layers_left_out
        (layer_subprojects.left_out_layers and left_out_roots) for init's comment. Each directory is written as
        checkers.path_globs.literal_glob writes it, and a layer's patterns as pattern_value joins them (a list where one
        holds a comma); a directory no glob can name is in no pattern, and in layers_unnamed (design K12, line G)."""
        from .languages import scan_extensions
        from .layer_subprojects import other_family_subprojects, outside_subprojects
        from .source_walk import walk_source_files
        dir_to_layer = {d: layer for layer, dirs in self.LAYER_DIR_NAMES.items() for d in dirs}
        family = _family_of(self.language)  # the layer names the language's family adds (C++: CPP_LAYER_DIR_NAMES)
        if family is not None:
            dir_to_layer.update({d: layer for layer, dirs in family.layer_dir_names for d in dirs})
        suffixes = tuple(scan_extensions(self.languages))
        listed = walk_source_files(self.project_path, gitignore=gitignore)
        # A directory holding only files the .gitignore files ignore is no new project skeleton: with_files counts
        # every file on disk, with_sources only the sources the walk keeps
        on_disk = listed if gitignore is None else walk_source_files(self.project_path, gitignore=None)
        with_files, with_sources = _directories_holding(on_disk, set(listed), suffixes)
        # The layer directories the walk enters, then the most specific layer of nested ones
        found, mirrored = self._layer_directories(gitignore, dir_to_layer, with_files, with_sources, suffixes)
        # The sub-projects of other families first: a directory at or inside one is not the project's to name
        others = other_family_subprojects(self.project_path, self.language, self.languages, gitignore=gitignore)
        roots = [root for _, root in others]
        # Then the one place and moment where a directory no glob can name is decided, before every other consumer
        # (the rule in the account of line G), for the directories the sub-project decision leaves in play: one that
        # is, holds or lies inside a sub-project of another family is judged as on main (_left_out says the first
        # two with their reason, the third is left alone); one in play takes no part below, its layer still counts
        # as found outside include/ for the mirrored patterns (present), and it is said (layers_unnamed)
        walked = found
        found, unnamed = _nameable(found)
        unnamed = [entry for entry in unnamed if outside_subprojects({"": [f"{entry[1]}/**"]}, roots)]
        present = frozenset(layer for layer, _ in unnamed)
        in_play = {f"{directory}/**" for _, directory in unnamed}
        beside = {layer: kept for layer, patterns in walked.items()
                  if (kept := [pattern for pattern in patterns if pattern not in in_play])}
        self.layers_left_out = _left_out(self.language, beside, mirrored, others, listed) if others else []
        found = outside_subprojects(found, roots)
        self.layers_unnamed = tuple(unnamed)  # each said with its true reason: no glob can name it
        carved, order = _carved_out_layers(found, mirrored, listed, suffixes, present)
        globs = frozenset(pattern for patterns in mirrored.values() for pattern in patterns)  # written as globs
        self.names_layers = (_layer_entries(_most_specific_layers(found, mirrored, present), self.LAYER_DIR_NAMES,
                                            self.LAYER_FORBIDDEN, globs=globs),
                             _layer_entries(carved, self.LAYER_DIR_NAMES, self.LAYER_FORBIDDEN, order, globs))
        return self.names_layers[0 if self.names_without_carve_out else 1]

    def _layer_directories(self, gitignore, dir_to_layer: Dict[str, str], with_files: Set[str], with_sources: Set[str],
                           suffixes: tuple) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
        """infer_layers' walk: the patterns of the layer directories found, and the mirrored include/**/<dir>/**
        patterns of a C++ project"""
        from .checkers.base import is_test_path
        from .scanner import should_skip_dir
        from .source_walk import begin_gitignore_listing, enter_directory
        found: Dict[str, List[str]] = {}
        mirrored: Dict[str, List[str]] = {}
        root_path = str(self.project_path)
        family = _family_of(self.language)  # the root below which the family's headers mirror the layers (C++: include)
        header_root = family.mirrored_header_root if family is not None else None
        listing = begin_gitignore_listing(gitignore)
        for root, dirs, _files in os.walk(root_path):
            if gitignore is not None:
                rel_root = Path(os.path.relpath(root, root_path)).as_posix()
                enter_directory(gitignore, listing, "" if rel_root == "." else rel_root)
            dirs[:] = sorted(d for d in dirs if not should_skip_dir(root, d, root=root_path, gitignore=gitignore))
            for d in dirs:
                layer = dir_to_layer.get(d.lower())
                if layer:
                    rel = Path(os.path.relpath(os.path.join(root, d), root_path)).as_posix()
                    # An empty directory is judged by the source files it could hold (tests/services/x.py): it is
                    # none when one of them would be a test
                    if rel in with_sources or (rel not in with_files and
                                               not any(is_test_path(f"{rel}/x{suffix}") for suffix in suffixes)):
                        # C++: a layer directory below include/<project>/ is mirrored as include/**/<dir>/** (the
                        # headers of src/views/ lie in include/<project>/views/); include/<dir>/ itself is no layer
                        if header_root is not None and rel.split("/", 1)[0] == header_root:
                            if rel.count("/") >= 2 and f"{header_root}/**/{d}/**" not in mirrored.get(layer, ()):
                                mirrored.setdefault(layer, []).append(f"{header_root}/**/{d}/**")
                        elif f"{rel}/**" not in found.get(layer, ()):
                            found.setdefault(layer, []).append(f"{rel}/**")
        return found, mirrored

    # The candidate styles of the C++ naming inference per key, in the order they are tried
    CPP_INFERRED_STYLES = {
        "functions": ("camelCase", "snake_case", "PascalCase"),
        "classes": ("camelCase", "snake_case", "PascalCase"),
        "namespaces": ("camelCase", "snake_case", "PascalCase"),
        "constants": ("kPascalCase", "UPPER_SNAKE_CASE", "PascalCase", "snake_case"),
    }
    # The share of the counted names a candidate style must accept to be written
    INFERENCE_THRESHOLD = 0.8
    # The fewest counted names of a key from which a style is inferred (Addendum 9, R3); below it the key keeps its
    # default
    INFERENCE_MINIMUM = 5

    def infer_naming(self) -> Dict:
        """Infer the naming conventions: the naming rules in effect, and for a C++ or R project the styles its own
        code uses (infer_cpp_naming, infer_r_naming) for the keys that still hold their default; init and the
        generate_rules tool write the result"""
        return self._naming_and_decided()[0]

    def _naming_and_decided(self) -> Tuple[Dict, Set[str]]:
        """infer_naming's result (the caller's own copy) and the keys it decided: the rules file's and the inferred"""
        naming = copy.deepcopy(self.get_naming_config())  # generate_rules writes into it; the session's stay (AZL-25)
        # A key the rules file sets keeps its value, equal to the default or not (behaviour-A finding 6)
        explicit = set(naming) if self.loaded_from is not None and "naming" in self.config \
            and "naming" not in self.defaulted_sections else set()
        # the inference of the reach language's family, where the table says init infers its naming (C++, R)
        family = _family_of(self.reach_language or self.language)
        if family is None or not family.naming_inferred:
            return naming, explicit
        infer = getattr(self, f"infer_{family.name}_naming")
        inferred = {key: style for key, style in infer(gitignore=self.gitignore).items() if key not in explicit}
        self.naming_counts = {key: self.style_counts[key] for key in inferred}  # (followed, counted) for init's comment
        return {**naming, **inferred}, explicit | set(inferred)

    def infer_cpp_naming(self, *, gitignore) -> Dict:
        """The C++ naming styles the project's own code uses: the names of its C++ files that are no test code (by
        path or content), not vendored and not generated, per key (functions: functions and methods with a checkable
        name, a macro-made name not among them; classes: every type; namespaces: each segment of each namespace
        path; constants: constexpr and const variables and enumerators). A name counts when it has a
        case-distinguishing feature (an _, or an upper-case letter after its first character; leading underscores
        stripped) or is one word starting with a capital (Widget, which only PascalCase accepts); a lower-case
        one-word name (run) counts for nothing. With at least INFERENCE_MINIMUM (5) counted names, a candidate style
        (CPP_INFERRED_STYLES) that accepts at least 80 % of them is written; otherwise the key keeps its default.
        Each file is read and recognized once (linear)"""
        from .cpp_symbols import (CPP_ENTRY_POINTS, cpp_symbols, includes_test_framework, is_cpp_test_path,
                                  is_generated_cpp)
        from .budgets import NotUsed, symbols_of_another_file
        from .languages import CPP_SUFFIXES
        from .source_walk import is_cpp_vendored_path, walk_source_files
        names: Dict[str, List[str]] = {key: [] for key in self.CPP_INFERRED_STYLES}

        def counted(key: str, name: str) -> None:
            core = name.lstrip("_")
            if core and ("_" in core or core[0].isupper() or any(ch.isupper() for ch in core[1:])):
                names[key].append(core)

        for rel in walk_source_files(self.project_path, set(CPP_SUFFIXES), gitignore=gitignore):
            if is_cpp_test_path(rel) or is_cpp_vendored_path(rel):
                continue
            try:
                code = as_text_mode(read_source_file(self.project_path, rel, "cpp"))
            except (OSError, ValueError):
                continue
            if is_generated_cpp(code, rel):
                continue
            symbols = symbols_of_another_file(cpp_symbols, code, rel,
                                              "its names are not used to propose the C++ naming styles",
                                              checks=("naming",))  # the check whose rules it proposes
            if isinstance(symbols, NotUsed):  # too heavy to walk: the file's check refuses it; it proposes nothing
                continue
            if any(f.kind == "test" for f in symbols.functions) or includes_test_framework(
                    item.path for item in symbols.includes):
                continue
            for function in symbols.functions:
                if function.kind in ("function", "method") and not function.out_of_line and not function.macro_name \
                        and function.name not in CPP_ENTRY_POINTS and function.linkage != "C" \
                        and not function.override:
                    counted("functions", function.name)
            for declared in symbols.types:
                counted("classes", declared.name)
            for constant in symbols.constants:
                if constant.kind != "macro" and not constant.out_of_line:
                    counted("constants", constant.name)
            for path in symbols.namespaces:
                for segment in path.split("::"):
                    if segment != "(anonymous)":
                        counted("namespaces", segment)
        # The style each key's counted names follow
        return self._inferred_styles(names)

    def _inferred_styles(self, names: Dict[str, List[str]], styles: Optional[Dict] = None) -> Dict:
        """infer_cpp_naming's result (infer_r_naming's with styles, the candidates per key): per key with at least
        INFERENCE_MINIMUM counted names, the first candidate style that accepts at least INFERENCE_THRESHOLD of
        them; style_counts: per key inferred, the names that follow its style and the names counted"""
        from .checkers.naming import STYLE_CHECKS
        inferred, self.style_counts = {}, {}
        for key, candidates in (styles or self.CPP_INFERRED_STYLES).items():
            found = names[key]
            if len(found) < self.INFERENCE_MINIMUM:
                continue
            for style in candidates:
                followed = sum(1 for name in found if STYLE_CHECKS[style](name))
                if followed >= self.INFERENCE_THRESHOLD * len(found):
                    inferred[key], self.style_counts[key] = style, (followed, len(found))
                    break
        return inferred

    def _plurality_styles(self, names: Dict[str, List[str]], styles: Dict) -> Dict:
        """infer_r_naming's result (decisions Addendum 6): per key with at least INFERENCE_MINIMUM counted names, the
        style that accepts the most of them (the earlier candidate on a tie), when it accepts at least R_INFERENCE_SHARE
        of them and at least R_INFERENCE_LEAD times the names of the runner-up"""
        from .checkers.naming import STYLE_CHECKS
        inferred, self.style_counts = {}, {}
        for key, candidates in styles.items():
            found = names[key]
            if len(found) < self.INFERENCE_MINIMUM:
                continue
            counts = sorted(((sum(1 for name in found if STYLE_CHECKS[style](name)), -position, style)
                             for position, style in enumerate(candidates)), reverse=True)
            leading, runner_up = counts[0][0], counts[1][0] if len(counts) > 1 else 0
            if leading >= self.R_INFERENCE_SHARE * len(found) and leading >= self.R_INFERENCE_LEAD * runner_up:
                inferred[key], self.style_counts[key] = counts[0][2], (leading, len(found))
        return inferred

    # R's plurality rule: the leading style's share of the counted names, and its lead over the runner-up
    R_INFERENCE_SHARE = 0.6
    R_INFERENCE_LEAD = 2
    # The candidate styles of the R naming inference per key, the earlier winning a tie (design section 8)
    R_INFERRED_STYLES = {
        "functions": ("snake_case", "camelCase", "dot.case", "PascalCase"),
        "variables": ("snake_case", "camelCase", "dot.case", "PascalCase"),
    }

    def infer_r_naming(self, *, gitignore) -> Dict:
        """The R naming styles the project's own code uses, by the plurality rule (_plurality_styles): the functions
        (kinds function and generic; the names the naming check exempts not among them: the S3 methods of its
        generics and registrations, _r_files_with_s3_facts, the hooks, backtick and ..x.. names, is.<x> and as.<x>)
        and the top-level variables (assignments of a value) of the R files that are no test and not generated. A
        name counts when it has a case-distinguishing feature (an _, a ., or an upper-case letter after its first
        character; leading dots and underscores stripped) or is one word starting with a capital"""
        from .checkers.base import is_test_path
        from .checkers.naming_r import _exempt, exempt_function, is_s3_method
        from .r_symbols import is_generated_r
        names: Dict[str, List[str]] = {key: [] for key in self.R_INFERRED_STYLES}

        def counted(key: str, name: str) -> None:
            core = name.lstrip("._")
            if core and ("_" in core or "." in core or core[0].isupper() or any(ch.isupper() for ch in core[1:])):
                names[key].append(core)

        for rel, code, symbols, (generics, pairs) in self._r_files_with_s3_facts(gitignore):
            if is_test_path(rel) or is_generated_r(code, rel):
                continue
            for function in symbols.functions:
                if function.kind in ("function", "generic") and not exempt_function(function.name) \
                        and not is_s3_method(function.name, generics, pairs):
                    counted("functions", function.name)
            classes = {item.name for item in symbols.classes}
            for assigned in symbols.assignments:
                if assigned.value_kind == "value" and assigned.name not in classes and not _exempt(assigned.name):
                    counted("variables", assigned.name)
        return self._plurality_styles(names, self.R_INFERRED_STYLES)

    def _r_files_with_s3_facts(self, gitignore):
        """(path, code, RSymbols, the S3 generics and registered pairs of the naming check) of each readable R file
        of the project: the sub-projects from the manifests on disk, the generics of the other files of a file's
        sub-project counted once per file, the literal registrations of every file"""
        from collections import Counter
        from .checkers.naming_r import s3_facts
        from .languages import R_SUFFIXES
        from .r_packages import RPackageIndex, r_package_model
        from .r_symbols import r_generic_names, r_symbols
        from .source_walk import walk_source_files
        files = []
        for rel in walk_source_files(self.project_path, set(R_SUFFIXES), gitignore=gitignore):
            try:
                code = as_text_mode(read_source_file(self.project_path, rel, "r"))
            except (OSError, ValueError):
                continue
            symbols = r_symbols(code, rel)
            top = frozenset(r_generic_names(code, symbols, rel))  # the file's generics (decisions Addendum 13 (5))
            files.append((rel, code, symbols, top))
        entries = [{"path": rel, "top_level_functions": sorted(top)} for rel, _, _, top in files]
        model = r_package_model(self.project_path, entries)
        index = RPackageIndex(model, entries)
        registered = {(generic, name) for _, _, symbols, _ in files for generic, name, _ in symbols.s3_registrations}
        defined: Dict[Optional[str], Counter] = {}
        for rel, _, _, top in files:
            defined.setdefault(index.subproject_of(rel), Counter()).update(top)
        for rel, code, symbols, top in files:
            owner = index.subproject_of(rel)
            declared = index.declared(rel)
            if declared is None:
                declared = frozenset(package.name for package in symbols.packages)
            pairs, namespace = set(registered), set()
            if owner is not None:
                namespace = {(str(item[0]), str(item[1])) for item in model["subprojects"][owner].get("s3_methods")
                             or () if isinstance(item, (list, tuple)) and len(item) >= 2}
            others = _OtherFunctions(defined[owner], top)
            yield rel, code, symbols, s3_facts(symbols, declared, others, pairs | namespace, top,
                                               {generic for generic, _ in namespace})

    def generate_rules(self, template: Optional[str] = None, layers_from: str = "names", graph=None) -> Dict:
        """Generate rules for the project: the inferred layers and naming and the size rules in effect; with a
        template (a name of RuleUI.TEMPLATES; ValueError for another), every key of the template but naming is
        written over them, and of the template's naming only the styles it names for keys the inference did not
        decide (design H1; the presets strict and relaxed name none: the designer's answer 4.5 of 2026-11-29);
        layers and layer_inference as layer_graph_infer.inferred_layers gives them (graph: its callable)"""
        from .layer_graph_infer import checked_layers_from, inferred_layers
        from .config_class_methods import as_written
        from .config_overrides import lists_as_read
        layers_from, found = checked_layers_from(layers_from), next((item for item in TEMPLATES
                                                                      if item.name == template), None)
        if found is None and template is not None:
            raise ValueError(f"unknown template '{template}' (one of: {', '.join(t.name for t in TEMPLATES)})")
        naming, decided = self._naming_and_decided()
        # an answer never reads what an earlier call left (M3)
        self.names_layers, self.layers_left_out, self.layers_unnamed = (), (), ()
        self.names_without_carve_out = True  # auto takes the graph or the names as it does without the carve-out
        try:
            layers, proposal = inferred_layers(self, layers_from, graph, found is not None and "layers" in found.config)
        finally:
            self.names_without_carve_out = False
        if self.names_layers and layers is self.names_layers[0]:
            layers = self.names_layers[1]  # the names' layers are written: with the carve-out
        rules = {"layers": layers, "naming": naming, **lists_as_read(self.config, self.get_size_config())}
        rules["size"] = as_written(rules["size"], self._raw_rules())  # no max_class_methods it does not find (S2)
        for key, value in (found.config.items() if found is not None else ()):
            if key != "naming":
                rules[key] = copy.deepcopy(value)
        if not rules["size"]:  # no built-in size is written: each family's own applies (design A, ruling 8)
            del rules["size"]
        styles = (found.config.get("naming") or {}) if found is not None else {}
        naming.update({key: style for key, style in styles.items() if key not in decided})
        if proposal is not None:
            rules["layer_inference"] = proposal.summary()
            decided_on, carved = ([[layer["name"] for layer in side] for side in self.names_layers]
                                  if self.names_layers else ([], []))
            spoken = "declined" not in rules["layer_inference"] or rules["layers"]  # a sentence names the names' layers
            if decided_on and spoken and sorted(decided_on) != sorted(carved):
                rules["layer_inference"]["names_without_carve_out"] = decided_on  # the layers auto decided on
        if found is not None and "layers" in found.config:
            self.layers_unnamed = ()  # a template's layers are written, not the names': nothing is left out of them
        return rules


# The note of Headrace.generate_rules when no layer was inferred (decision D4 of 2026-11-12)
NO_LAYERS_INFERRED_NOTE = ("no layers were inferred: no directory carries a name the inference knows (such as views, "
                           "services, repositories, or models), so the layer dependency check stays off until layers "
                           "are written in the rules file; the layer syntax is in CONFIG.md, section 2 (Layers)")
# The note of generate_rules when no layer was inferred and a layer directory found is one no glob of the rules file
# can name (layers_unnamed; design K12, line G; no_layers_note): which directories were left out and why, the import
# graph's reason when it declined, and in layers_from names the pointer to the graph inference
UNNAMED_NO_LAYERS_NOTE = ("no layers were inferred: {which}{graph}, so the layer dependency check stays off until layers "
                          "are written in the rules file; the layer syntax is in CONFIG.md, section 2 (Layers)")
UNNAMED_ONLY = ("each directory found that carries a name the inference knows is one no glob of the rules file can name "
                "(a note of its own names each)")
UNNAMED_AND_LEFT_OUT = ("each layer directory found was left out: {directories} because {reason}, the others because "
                        "no glob of the rules file can name them (a note of its own names each)")
GRAPH_GIVES_NONE = ", and the import graph gives no proposal ({reason})"


def no_layers_note(left_out, unnamed, inference, layers_from: str, shown=str, reason=None) -> Optional[str]:
    """The note of generate_rules when no layer was inferred and unnamed (_ConfigInfer.layers_unnamed) holds a
    directory: UNNAMED_NO_LAYERS_NOTE, beside the directories left out beside a sub-project (left_out, as
    _ConfigInfer.layers_left_out holds them) when there are some, "each" before the reason where they are several,
    with the graph's reason when inference (generate_rules' layer_inference) declined, and NAMES_POINTER in
    layers_from names; None without such a directory (the notes of main stand). The directories through shown, and the
    graph's reason as reason gives it when given (GraphProposal.reason, its root through shown: design K12, line Q)"""
    if not unnamed:
        return None
    from .layer_graph_infer import NAMES_POINTER
    from .layer_subprojects import LEFT_OUT_REASON, left_out_directories
    several = len(dict.fromkeys(directory for _, directory, _ in left_out)) > 1
    directories = left_out_directories(left_out, shown) + (", each" if several else "")
    which = UNNAMED_AND_LEFT_OUT.format(directories=directories, reason=LEFT_OUT_REASON) if left_out else (
        UNNAMED_ONLY)
    declined = reason if reason is not None else (inference or {}).get("declined")
    graph = GRAPH_GIVES_NONE.format(reason=declined) if inference and "declined" in inference else ""
    return UNNAMED_NO_LAYERS_NOTE.format(which=which, graph=graph) + (NAMES_POINTER if layers_from == "names" else "")


# The notes of generate_rules (and init's) for a layer directory no glob of the rules file can name (layers_unnamed;
# design K12, line G: said, never dropped): its files belong to no layer written, or to the layer whose pattern holds
# the directory. The layer is one of the name inference (INFERRED_LAYER_DIR_NAMES), Headrace's word, so it stands bare;
# the holder is Headrace's word as well when the layers written are the name inference's, and a name of the repository
# (a directory's, quoted in the MCP answer) when they are the import graph's (unnamed_layer_notes; line Q)
UNNAMED_LAYER_DIRECTORY_NOTE = ("the directory {directory} is left out of layer {layer}: no glob of the rules file "
                                "can name it ({why}), so its files belong to no layer")
UNNAMED_LAYER_DIRECTORY_HELD_NOTE = ("the directory {directory} is left out of layer {layer}: no glob of the rules "
                                     "file can name it ({why}), so its files belong to the layer {holder}, whose "
                                     "pattern holds the directory")


def unnamed_layer_notes(unnamed, layers=(), shown=None, repository_layers: bool = False) -> List[str]:
    """For each (layer, directory) of unnamed (_ConfigInfer.layers_unnamed), its note as the record
    layer_graph_units.LeftOutNote: UNNAMED_LAYER_DIRECTORY_HELD_NOTE where one of layers (the layers written) takes
    the directory's files, as the layer check reads them, else UNNAMED_LAYER_DIRECTORY_NOTE; with shown, the
    sentences with the names from the project written by shown. The holder is a name of the repository (among the
    names) when layers are the import graph's, each named after a directory (repository_layers; the look's k12q-1),
    Headrace's word (among the words) when they are the name inference's"""
    from .checkers.dependency import DependencyChecker
    from .checkers.path_globs import why_unnamed
    from .layer_graph_units import LeftOutNote
    checker = DependencyChecker(list(layers or ()))
    notes = []
    for layer, directory in unnamed:
        holder = checker.layer_of(f"{directory}/x")
        held = {"holder": holder} if holder != "unknown" else {}
        names = {"directory": directory, **(held if repository_layers else {})}
        words = {"layer": layer, "why": why_unnamed(directory), **({} if repository_layers else held)}
        template = UNNAMED_LAYER_DIRECTORY_HELD_NOTE if held else UNNAMED_LAYER_DIRECTORY_NOTE
        notes.append(LeftOutNote.made(template, names, words, layer))
    return notes if shown is None else [note.sentence(shown) for note in notes]


class _LayerInference(_ConfigInfer):
    """The layer inference of _ConfigInfer on its own: the project path and its languages, primary first"""

    def __init__(self, project_path, languages):
        self.project_path, self.languages = Path(project_path), tuple(languages)
        self.language = self.languages[0]


def layers_left_out(project_path, languages, *, gitignore) -> List[Tuple[str, str, List[Tuple[str, str]]]]:
    """The layer directories the layer inference of a project of these languages (primary first) leaves out because
    each holds a sub-project of another family beside sources of the primary language, or is one's root with such
    sources directly in it (infer_layers' layers_left_out), for the comment headrace init writes; gitignore is the
    project's .gitignore index or None"""
    inference = _LayerInference(project_path, languages)
    inference.infer_layers(gitignore=gitignore)
    return list(inference.layers_left_out)


class _OtherFunctions:
    """The top-level functions of the other R files of a sub-project: the names a Counter of the sub-project counts
    in more files than the file's own"""

    def __init__(self, counts, own):
        self.counts, self.own = counts, own

    def __contains__(self, name) -> bool:
        return self.counts.get(name, 0) > (1 if name in self.own else 0)


# The helpers of the layer inference from directory names (_ConfigInfer.infer_layers): the directories that hold
# files and sources, the layer directories left out beside sub-projects of other families, the drop of a containing
# pattern, and the entries written per layer; and the comment of the carve-out init writes over them

def _directories_holding(on_disk: List[str], kept: Set[str], suffixes: tuple) -> Tuple[Set[str], Set[str]]:
    """infer_layers' directories: those that hold a file on disk (hidden files aside), and those that hold a source of
    the project's languages the walk keeps (minified JavaScript and test code aside)"""
    from .checkers.base import is_test_path
    from .languages import is_minified_js
    with_files, with_sources = set(), set()
    for rel in on_disk:
        parts = rel.split("/")
        if parts[-1].startswith("."):
            continue
        source = rel in kept and rel.endswith(suffixes) and not is_minified_js(rel) and not is_test_path(rel)
        for depth in range(1, len(parts)):
            directory = "/".join(parts[:depth])
            with_files.add(directory)
            if source:
                with_sources.add(directory)
    return with_files, with_sources


def _left_out(primary: str, found: Dict[str, List[str]], mirrored: Dict[str, List[str]], others, listed: List[str]):
    """infer_layers' layer directories left out because they hold a sub-project of others beside sources of the
    primary language (layer_subprojects.left_out_layers over the layers kept when only the sub-projects themselves are
    left out, and the primary's source files of listed, test code and minified JavaScript aside), or are one's root
    with such sources directly in them (left_out_roots over the layers kept when no sub-project is left out), by
    directory"""
    from .checkers.base import is_test_path
    from .languages import family_suffixes, is_minified_js, language_family
    from .layer_subprojects import left_out_layers, left_out_roots, outside_subprojects
    suffixes = tuple(family_suffixes(language_family(primary)))
    sources = [rel for rel in listed if rel.endswith(suffixes) and not is_minified_js(rel) and not is_test_path(rel)]
    roots = [root for _, root in others]
    held = left_out_layers(_most_specific_layers(outside_subprojects(found, roots, holders=True), mirrored), others,
                           sources)
    held += left_out_roots(_most_specific_layers(found, mirrored), others, sources)
    return sorted(held, key=lambda item: item[1])


def _most_specific_layers(found: Dict[str, List[str]], mirrored: Dict[str, List[str]],
                          present: frozenset = frozenset()) -> Dict[str, List[str]]:
    """infer_layers' patterns once a pattern whose directory holds a directory of another layer is dropped, with the
    mirrored patterns of the layers kept and of the layers of present (found outside include/ by a directory no glob
    can name: the rule in the account of design K12, line G)"""
    # A pattern whose directory contains a directory of another layer is dropped (the more specific layer wins);
    # a layer left without patterns is not generated
    # (review round 1 H4: each directory's proper ancestors are collected once with the layers below them, so
    # the drop is linear in the directories, each costing its length times its depth, not patterns times
    # directories; containment is by whole path segments, so src/WebApi/Services lies below src/WebApi, never
    # below src/Web)
    directories = {pattern[:-3]: layer for layer, patterns in found.items() for pattern in patterns}
    layers_below: Dict[str, Set[str]] = {}
    for directory, layer in directories.items():
        cut = directory.rfind("/")
        while cut > 0:
            below = layers_below.setdefault(directory[:cut], set())
            if len(below) < 2:
                below.add(layer)
            cut = directory.rfind("/", 0, cut)
    found = {layer: kept for layer, patterns in found.items()
             if (kept := [p for p in patterns if not layers_below.get(p[:-3], set()) - {layer}])}
    # The mirrored patterns accompany a layer found outside include/ only
    for layer, patterns in mirrored.items():
        if layer in found:
            found[layer] += patterns
        elif layer in present:
            found[layer] = list(patterns)
    return found


def _carved_out_layers(found: Dict[str, List[str]], mirrored: Dict[str, List[str]], listed: List[str],
                       suffixes: tuple, present: frozenset = frozenset()) -> Tuple[Dict[str, List[str]], List[str]]:
    """infer_layers' patterns with the carve-out (design of init's proposals, section 5) and the order of the layers: a
    pattern whose directory holds a directory of another layer is kept and that layer is written first, so that the
    first matching layer gives it the files of its directory and the containing pattern the others. The pattern is
    dropped as before (_most_specific_layers: the more specific layer wins) where the two layers nest in each other
    both ways (the other layer, or one it holds, holds a directory of this one elsewhere), where none of the scanned
    files below it (listed with suffixes, minified JavaScript aside) lies outside the directories of the other layers,
    and where the order it needs would change the precedence the mirrored include/**/<dir>/** patterns of a C++
    project have without the carve-out (_mirrors_reordered; the layers' containing patterns are tried in the table's
    order, each kept only when that precedence holds). The mirrored patterns of the layers written, and of the layers
    of present (_most_specific_layers), are added"""
    from .languages import is_minified_js
    directories = {pattern[:-3]: layer for layer, patterns in found.items() for pattern in patterns}
    inner = _inner_layers(directories)
    reach = _reach({(directories[holder], layer) for holder, layers in inner.items() for layer in layers})
    dropped = {holder for holder, layers in inner.items()
               if any(directories[holder] in reach.get(layer, ()) for layer in layers)}
    if inner:
        files = [rel for rel in listed if rel.endswith(suffixes) and not is_minified_js(rel)]
        kept = {directory: layer for directory, layer in directories.items() if directory not in dropped}
        dropped |= set(inner) - _with_own_files(kept, inner, files)
    holders: Dict[str, Set[str]] = {}
    for holder in set(inner) - dropped:
        holders.setdefault(directories[holder], set()).add(holder)
    on_main = _most_specific_layers(found, mirrored, present)
    for kept in _choices(holders, inner):  # the most containing directories first
        written, order = _written(found, mirrored, directories, dropped | (set(inner) - dropped - kept), on_main,
                                  present)
        if order is not None:
            return written, order
    written, order = _written(found, mirrored, directories, set(inner), on_main, present)  # (the empty set always fits)
    return written, order or [name for name in INFERRED_LAYER_DIR_NAMES if name in written]


def _choices(holders: Dict[str, Set[str]], inner: Dict[str, Set[str]]) -> List[Set[str]]:
    """The sets of containing directories _carved_out_layers tries, the largest first (then in the table's order of
    their layers): per layer, the directories whose inner layers lie within one union of its directories' inner
    layers, or none of them; the directories of one layer with the same inner layers ask the same order, so at most 8
    choices a layer and 9 ** 4 sets whatever the number of directories"""
    import itertools
    options = []
    for layer in [name for name in INFERRED_LAYER_DIR_NAMES if name in holders]:
        sets = {frozenset(inner[holder]) for holder in holders[layer]}
        unions = {frozenset().union(*chosen) for size in range(1, len(sets) + 1)
                  for chosen in itertools.combinations(sorted(sets, key=sorted), size)}
        kept = [{holder for holder in holders[layer] if inner[holder] <= union} for union in sorted(unions, key=sorted)]
        options.append(sorted(kept, key=lambda chosen: (-len(chosen), sorted(chosen))) + [set()])
    combined = [set().union(*choice) for choice in itertools.product(*options)]
    return sorted(combined, key=lambda chosen: -len(chosen))


def _written(found: Dict[str, List[str]], mirrored: Dict[str, List[str]], directories: Dict[str, str],
             gone: Set[str], on_main: Dict[str, List[str]], present: frozenset = frozenset()
             ) -> Tuple[Dict[str, List[str]], Optional[List[str]]]:
    """The patterns of found without the directories gone, with the mirrored patterns of the layers written, and the
    order of the layers (_acceptable_order; None when there is none)"""
    written = {layer: kept for layer, patterns in found.items() if (kept := [p for p in patterns if p[:-3] not in gone])}
    remaining = {directory: layer for directory, layer in directories.items() if directory not in gone}
    before: Dict[str, Set[str]] = {}
    for holder, layers in _inner_layers(remaining).items():
        before.setdefault(remaining[holder], set()).update(layers)
    for layer, patterns in mirrored.items():
        if layer in written or layer in present:
            written[layer] = written.get(layer, []) + patterns
    return written, _acceptable_order(list(written), before, mirrored, on_main)


def _acceptable_order(names: List[str], before: Dict[str, Set[str]], mirrored: Dict[str, List[str]],
                      on_main: Dict[str, List[str]]) -> Optional[List[str]]:
    """The first order of names, among _order's and then the permutations of it, that writes every layer after the
    layers before names for it (an inner layer before the layer whose directory holds it) and keeps the precedence of
    every mirrored pattern written without the carve-out (not _mirrors_reordered): under such an order no file that has
    a layer without the carve-out changes it; None when none does"""
    import itertools
    ruled = _order(names, before)
    for order in itertools.permutations(ruled):
        position = {name: index for index, name in enumerate(order)}
        if all(position[inner] < position[name] for name in order for inner in before.get(name, ()) if inner in position) \
                and not _mirrors_reordered(list(order), mirrored, on_main):
            return list(order)
    return None


def _order(names: List[str], before: Dict[str, Set[str]]) -> List[str]:
    """names in the table's order, each layer preceded by the layers before names for it that are not written yet
    (in the table's order, theirs first): a containing layer comes right after the last of its inner layers, and every
    other layer keeps its place in the table's order"""
    order: List[str] = []

    def emit(name: str) -> None:
        if name not in order:
            for inner in INFERRED_LAYER_DIR_NAMES:
                if inner in before.get(name, ()) and inner in names:
                    emit(inner)
            order.append(name)
    for name in INFERRED_LAYER_DIR_NAMES:
        if name in names:
            emit(name)
    return order


def _mirrors_reordered(order: List[str], mirrored: Dict[str, List[str]], on_main: Dict[str, List[str]]) -> bool:
    """Whether order puts a layer with mirrored patterns before a layer whose mirrored patterns are written without the
    carve-out (on_main) while that layer came first there or the first had none there: the mirrored globs of two
    names overlap (include/**/views/** and include/**/services/** both match include/x/services/views/a.h), so such a
    header would change layer"""
    main_order = [name for name in INFERRED_LAYER_DIR_NAMES if name in on_main and name in mirrored]
    carrying = [name for name in order if name in mirrored]
    return any(later in main_order and (first not in main_order or main_order.index(first) > main_order.index(later))
               for position, first in enumerate(carrying) for later in carrying[position + 1:])


def _inner_layers(directories: Dict[str, str]) -> Dict[str, Set[str]]:
    """Per layer directory (directory -> layer) that holds directories of other layers, the layers of those (each
    directory's proper ancestors are visited once, by whole path segments: src/WebApi/Services lies below src/WebApi,
    never below src/Web)"""
    inner: Dict[str, Set[str]] = {}
    for directory, layer in directories.items():
        cut = directory.rfind("/")
        while cut > 0:
            above = directory[:cut]
            if directories.get(above, layer) != layer:
                inner.setdefault(above, set()).add(layer)
            cut = directory.rfind("/", 0, cut)
    return inner


def _reach(edges: Set[Tuple[str, str]]) -> Dict[str, Set[str]]:
    """The layers each layer reaches through edges (holder layer, held layer), directly or through others"""
    reach: Dict[str, Set[str]] = {}
    for holder, held in edges:
        reach.setdefault(holder, set()).add(held)
    changed = True
    while changed:
        changed = False
        for targets in reach.values():
            more = set().union(*(reach.get(layer, set()) for layer in targets)) - targets
            if more:
                targets |= more
                changed = True
    return reach


def _with_own_files(kept: Dict[str, str], inner: Dict[str, Set[str]], files: List[str]) -> Set[str]:
    """The directories of inner (those that hold directories of other layers) with a file of files whose nearest layer
    directory (of kept) is of their own layer, reached through directories of that layer only"""
    own: Set[str] = set()
    for rel in files:
        layer, cut = None, rel.rfind("/")
        while cut > 0:
            above = rel[:cut]
            found = kept.get(above)
            if found is not None and layer is not None and found != layer:
                break
            if found is not None:
                layer = found
                if above in inner:
                    own.add(above)
            cut = rel.rfind("/", 0, cut)
    return own


def _nameable(found: Dict[str, List[str]]) -> Tuple[Dict[str, List[str]], List[Tuple[str, str]]]:
    """found (layer -> its <directory>/** patterns) without the directories no glob of the rules file can name
    (checkers.path_globs.literal_glob gives none), a layer left without one dropped, and those directories as (layer,
    directory), sorted: they take no part in the layers, the carve-out or auto's decision, and are said
    (unnamed_layer_notes; design K12, line G)"""
    from .checkers.path_globs import literal_glob
    kept: Dict[str, List[str]] = {}
    unnamed: List[Tuple[str, str]] = []
    for layer, patterns in found.items():
        for pattern in patterns:
            if literal_glob(pattern[:-3]) is None:
                unnamed.append((layer, pattern[:-3]))
            else:
                kept.setdefault(layer, []).append(pattern)
    return kept, sorted(unnamed)


def _layer_entries(found: Dict[str, List[str]], layer_dir_names: Dict, layer_forbidden: Dict,
                   order: Optional[List[str]] = None, globs: frozenset = frozenset()) -> List[Dict]:
    """infer_layers' result: one entry per layer found, in the order of LAYER_DIR_NAMES or in order (the carve-out's,
    _carved_out_layers). The patterns of found are <directory>/** with the directory as the walk found it, except
    those of globs (the mirrored include/**/<dir>/**, globs already): each directory is written as
    checkers.path_globs.literal_glob writes it, and a layer's patterns as pattern_value joins them (in the order of the
    directories, a list where one holds a comma); every directory of found is one a glob can name (_nameable)"""
    from .checkers.path_globs import literal_glob, pattern_value
    written: Dict[str, List[str]] = {}
    for name, patterns in found.items():
        for pattern in sorted(patterns):
            written.setdefault(name, []).append(pattern if pattern in globs else f"{literal_glob(pattern[:-3])}/**")
    layers = []
    for name in order if order is not None else [name for name in layer_dir_names if name in found]:
        if name in written:
            layers.append({
                "name": name, "pattern": pattern_value(written[name]),
                "forbidden_dependencies": [f for f in layer_forbidden[name] if f in written],
            })
    return layers


# The comment line init writes above layers for an inner layer whose entry comes before the containing layer's while
# the table's order has it after (ruling K1 of the lead, 2026-11-30)
CARVED_OUT_COMMENT = "# {layer}: {directory} is written before {pattern}, which holds it (the first matching layer wins)"


def carve_out_comment(comment: Callable[..., str], layers: Sequence[Dict]) -> str:
    """CARVED_OUT_COMMENT, written by comment (cli_init.rules_comment, which shows the names safely), for each
    directory of a layer of layers (those infer_layers gives) that lies inside a pattern of a layer written after it
    which the order of LAYER_DIR_NAMES puts first, naming the innermost such pattern; "" for none"""
    from .checkers.path_globs import literal_glob
    rank = {name: position for position, name in enumerate(INFERRED_LAYER_DIR_NAMES)}
    lines = []
    for position, layer in enumerate(layers):
        for directory in _plain_directories(layer):
            holders = [(len(held), other["name"], held) for other in layers[position + 1:]
                       for held in _plain_directories(other) if directory.startswith(held + "/")]
            if holders:
                _, name, held = max(holders)
                if rank.get(name, len(rank)) < rank.get(layer["name"], -1):
                    lines.append(comment(CARVED_OUT_COMMENT, layer=layer["name"], directory=directory,
                                         pattern=literal_glob(held) + "/**"))
    return "".join(lines)


def _plain_directories(layer: Dict) -> List[str]:
    """The directories of the <directory>/** patterns of an inferred layer (no mirrored include/**/<dir>/**), each
    read back from its glob (checkers.path_globs.path_of_literal_glob; the pattern a string or a list,
    split_patterns)"""
    from .checkers.path_globs import path_of_literal_glob, split_patterns
    patterns = split_patterns(layer.get("pattern")) if layer.get("pattern") else []
    directories = (path_of_literal_glob(p[:-3]) for p in patterns if p.endswith("/**"))
    return [directory for directory in directories if directory is not None]


# The rules-file language key with a wrong value (ConfigManager.get_languages): what the key takes, once, then what
# was given; the warning is the exception's sentence (languages.LanguageValueError.sentence) followed by
# DETECTING_INSTEAD, and INVALID_LANGUAGE the same as a template ({given}: LanguageValueError.given)
DETECTING_INSTEAD = ", detecting the languages instead"
INVALID_LANGUAGE = language_problem("{given}") + DETECTING_INSTEAD


def env_languages(value: Optional[str]) -> Optional[str]:
    """HEADRACE_LANGUAGE as the MCP server passes it on: the names joined with commas, primary first (one name stays as
    it is); None when the variable is unset or empty, or holds a name that is not a language name, which is logged
    with the one sentence of a wrong language value and ignored (the languages are then detected)"""
    from .languages import normalize_languages
    try:
        names = normalize_languages(value or None)
    except ValueError as e:
        write_log(f"HEADRACE_LANGUAGE ignored ({e}); detecting the languages instead", "warning")
        return None
    return ",".join(names) or None


class _ConfigLanguages:
    """ConfigManager's project languages (see config.ConfigManager)"""

    @property
    def languages(self) -> Tuple[str, ...]:
        """The project languages, primary first: the tuple set by Headrace next to language, (language,) until then"""
        return self._languages if self._languages is not None else (self.language,)

    @languages.setter
    def languages(self, value) -> None:
        self._languages = tuple(value)

    def get_languages(self) -> Tuple[str, ...]:
        """The project languages the rules file names with its language key, primary first: one name, a
        comma-separated string or a list of names (language: [typescript, go]); () when there is no rules file or no
        key (null counts as not written), and the languages are detected. A wrong value (an unknown name, a value of
        another type) warns once (LanguageValueError.sentence, then DETECTING_INSTEAD) and gives (). Readable
        before the language is set"""
        if self._rules_languages is None:
            raw = self._raw_rules()
            self._rules_languages = self._normalize_languages(*raw) if raw is not None else ()
        return self._rules_languages

    def _normalize_languages(self, data, path: str) -> Tuple[str, ...]:
        from .config_not_read import loader_warning  # the warning is a note of the results too
        from .languages import LanguageValueError, normalize_languages
        try:
            return normalize_languages(data.get("language"))
        except LanguageValueError as e:
            from .config_keys import wrong  # the detected languages can be fewer: config_not_read decides (line A1)
            from .languages import LANGUAGE_TAKES
            loader_warning(self, path, wrong(f"{e.sentence}{DETECTING_INSTEAD}", "language", data.get("language"),
                                             right=LANGUAGE_TAKES))
            return ()
