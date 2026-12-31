"""The guard of IT-1 (class C, a third state): "is it there" has three answers, there, absent and cannot tell, and
every reader that answers a person asks the one function, headrace.unsearchable.presence (the lead's ruling of
2026-12-01 18:45). A search of the source (AST) finds every direct look at the file system that answers whether
something is there (os.path.exists / isdir / isfile / islink / lexists, os.listdir / scandir / getcwd / stat / lstat /
walk / access, the methods exists / is_dir / is_file / is_symlink / iterdir / stat, the walks glob / rglob / iglob,
Path.cwd, safe_io's probes, any of these passed as a value to a function that calls it, and a try whose handler names FileNotFoundError or NotADirectoryError, the form of an open
or a read that takes "not found" for "not there") outside unsearchable and safe_io, which the function is built on.
IT-3 widened the search by a scan of the syntax trees, not by a list: safe_io's own probes `_mode_of` and
`is_real_dir`, the stat wrappers os.path.getsize / getmtime / getatime / getctime / samefile / ismount / isjunction,
shutil.which, a probe named anywhere but as the function called (kept in a name, a tuple, a default), a reading of
errno.ENOENT or errno.ENOTDIR outside a raise (the form of `except OSError` that takes "not found" for "not there"),
and no probe imported under another name (`from os.path import exists`, `import os.path as p`), which no search of
calls would see.
What it does NOT count (the review's M3 of IT-3, so a reader knows where the guard is blind): a reading of
errno.ELOOP, errno.ENAMETOOLONG or errno.EBADF (only ENOENT and ENOTDIR are read as "not found"); a test
`isinstance(e, FileNotFoundError)` inside an `except OSError` (only a handler's own type is read); an `open` or a read
in a `try` whose `except OSError` returns None or False; a probe module imported as a module under another name
(`from . import safe_io as x`, `import headrace.safe_io`) or reached through `getattr`. A site of those forms is found by
reading, not by this guard.
Each site is allowed by name with its reason; a new site fails, and so does a stale entry (a site that no longer
looks). The walks os.walk, glob and rglob skip a directory they cannot list in silence, the same on Python 3.10 to
3.15 (measured on each version on 2026-12-03): each such site's reason says why no person is told
"0 files" or "not there" from it."""
import ast
from pathlib import Path
from typing import Set, Tuple

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
OWN = ("unsearchable", "safe_io")  # the one function and the reads it is built on
OS_PATH = {"exists", "isdir", "isfile", "islink", "lexists", "ismount", "isjunction",
           "getsize", "getmtime", "getatime", "getctime", "samefile"}  # the last five: stat wrappers (IT-3)
OS = {"listdir", "scandir", "getcwd", "stat", "lstat", "walk", "access"}
SAFE_IO = {"path_exists", "path_is_file", "path_is_dir", "path_is_symlink", "_mode_of", "is_real_dir"}
METHODS = {"exists", "is_dir", "is_file", "is_symlink", "iterdir"}
WALKS = {"glob", "rglob", "iglob"}  # Path.glob, Path.rglob, glob.glob, glob.iglob: a walk that skips in silence
NOT_FOUND = {"FileNotFoundError", "NotADirectoryError"}  # a handler that takes "not found" for "not there"
SHUTIL = {"which"}  # a program's file on the search path (IT-3)
ERRNOS = {"ENOENT", "ENOTDIR"}  # a reading of "not found" in an OSError handler (IT-3)
# Modules a probe could be imported from under another name (IT-3): the scan sees calls by their spelling
PROBE_MODULES = {"os": OS, "os.path": OS_PATH, "shutil": SHUTIL, "glob": WALKS, "pathlib": set()}

LOADED = "the loaded files' own probes (a listing whose failure is cannot tell, listed=False; a loop of links that is there; the session's retry lists the disk now; the enforcement file's change note)"
STAMP = 'a stamp, digest or cache key: a failure means changed or no cache and is not said to a person'
WRITE = "before a write or a removal Headrace makes (hooks, init, sync export, safe_write's policy, the key directory): whether to create, keep or replace a file"
RAISES = ("a safe_io probe (presence's own reads): a refusal raises, and the caller says it with its reason or the "
          "command's sentence (unsearchable), never as nothing there")
WALK = "the scan's walk: a directory it cannot list is said by the walk's warning ('N directories cannot be read; the files in it were not scanned')"
DETECT = 'detection of languages and project markers: no sentence says a marker is missing; a marker that cannot be told counts as none, and the rules name the languages in use'
ASKED = ("the one function is asked first (unsearchable.untold, presence or told_or_refused, IT-2), so a path whose "
         "contents cannot be told (mode 0, a symbolic link that leads nowhere, a loop) is said with its state, alike "
         "in the three ways, before this probe tells there from not there")
MODEL = 'a build or module model of a language (C++, C#, Swift, R, Rust, JVM, JS): read to resolve imports and owners, no sentence says a file is missing'
ODD = ('a model\'s lister: an entry of its file\'s name that is no regular file is asked of the one reader, which '
       'refuses it and names it in the result (brief w73, ruling 1: no reader passes an odd entry over)')

# ALLOWED counts the sites that look at the file system outside the one function, each with its reason; an entry is
# added only by the lead, with a reason, seen by an independent look (L2).
ALLOWED = {
    ('source_walk.is_special_entry', '.stat()', 1): "the scan's walk: an entry that is no directory and no regular file once links are resolved is listed so its check gives the file error; one whose kind cannot be told is not listed here, and the walk's line on links names a link that leads nowhere",
    ('repository_files._first_time', 'os.stat', 1): "the one reader of repository files: the state of a refused file, so that a refusal said once is said again when the file changes (no answer to a person)",
    ('repository_files._path', 'os.lstat', 1): "the one reader of repository files: a link at the file of a kind that follows no link is refused and said by its caller (never read as absent)",
    # moved (K2 line 1, 2026-12-20): repository_files._inside's two lookups and cli_output_file._root's are now the
    # one judgement of "inside the project"; the identity of each directory on the way is safe_io._identity's
    ('project_place.project', 'os.stat', 1): "the one judgement of inside the project (K2): the project's directory examined before its identity is taken, against which a real path (the reader of repository files) or the way of --output is judged; a failure raises, so the reader refuses the file as unreadable and --output refuses the write with its reason, never read as absent",
    ('repository_files._read', 'os.stat', 1):"the one reader of repository files: the look before the open; absent is a refusal kind of its own, every other refusal is recorded and said",
    ('repository_files._still_judged', 'os.stat', 1):"the one reader of repository files: after the open, the judged real path is still its own real path and the file opened (the lead's ruling 2 of w74); a failure refuses the read as changed",
    ('repository_files._read', 'os.stat', 2):"the one reader of repository files: the judged real path looked at again, so that a link swapped once between the judgement and the open has no other file opened (the lead's ruling 2 of w74; more swaps: ledger row N-47); a failure is a refusal of its own, recorded and said",
    ('cache_keys._create_key', 'os.path.lexists', 1): STAMP,
    ('cache_keys._read_key', 'os.lstat', 1): STAMP,
    ('checkers/coverage.TestCoverageChecker._directory_names', 'os.scandir', 1): 'the test-file check: a test directory that cannot be listed gives no test file, so the finding stays (the stricter side); it says no test file was found, not that none exists',
    ('checkers/coverage_r.test_stems', 'os.listdir', 1): 'the R test-file check: as the test-file check (the finding stays; it says none was found)',
    ('checkers/coverage_r.test_stems', 'os.path.isfile', 1): 'the R test-file check: as the test-file check (the finding stays; it says none was found)',
    ('checkers/coverage_rules._is_regular_file', 'os.stat', 1): "the test-file check's own three answers: an absent errno is no file, any other error is raised",
    ('checkers/dependency_context._file_stamp', 'os.stat', 1): STAMP,
    ('checkers/naming.NamingChecker._manifest_targets', 'os.stat', 1): STAMP,
    ('checkers/naming.NamingChecker._rust_target_file', 'os.path.isfile', 1): "Rust naming reads the crate's Cargo.toml targets when one is there: a fact of the check, no sentence about the manifest",
    ('checkers/path_globs.listed_slashes', 'os.path.isfile', 1): 'a glob of the rules is read as a literal path only when that file is there: a fact of the matching, no sentence',
    ('checkers/path_globs._close_directories', '.is_dir()', 1): "the 'did you mean' hint of names_nothing lists the directories close to a name; a directory it cannot list gives no hint (whether the glob names something is asked of unsearchable.listing first)",
    ('checkers/path_globs._close_directories', '.is_symlink()', 1): "the 'did you mean' hint of names_nothing lists the directories close to a name; a directory it cannot list gives no hint (whether the glob names something is asked of unsearchable.listing first)",
    ('checkers/path_globs._close_directories', 'os.scandir', 1): "the 'did you mean' hint of names_nothing lists the directories close to a name; a directory it cannot list gives no hint (whether the glob names something is asked of unsearchable.listing first)",
    ('checkers/path_globs.non_directory_parent', 'os.stat', 1): "names a glob's parent that is a file (rules check); a refusal answers no such parent, so no sentence is made of it",
    ('checkers/r_structure._missing_entry_points', 'os.path.isfile', 1): 'a required entry point that is not a file there: unsearchable.presence decides the words (_untold: absent, "does not exist"; cannot tell, "whether entry point ... exists cannot be told: <reason>"); the finding stays either way (the stricter side)',
    ('checkers/r_structure.project_findings', 'os.path.isfile', 1): 'a required renv.lock that is not a file there: unsearchable.presence decides the words (_untold: absent, "has no renv.lock"; cannot tell, "whether ... cannot be told: <reason>"); the finding stays either way (the stricter side, never a pass)',
    ('cli_graph.graph_path_refused', 'os.stat', 1): "a graph file a person names, after unsearchable.read_refusal: a name the system refuses for itself is said with the system's reason",
    ('cli_cycles._Sides._project_at', 'path_is_symlink', 1): "a removal Headrace makes in its own extraction of a revision: presence (follow) found nothing to read at the project's place, and the link on its way is taken out so the side holds no project there (review H2 of IT-3)",
    ('cli_commands._project_dir', 'os.scandir', 1): ASKED,
    ('cli_commands._resolve_target', 'os.scandir', 1): ASKED,
    ('cli_init.init_project', 'os.path.lexists', 1): WRITE,
    ('cli_init_families._kept_rules', 'os.path.isfile', 1): WRITE,
    ('cli_init_families.kept_template_files', 'os.path.lexists', 1): WRITE,
    ('cli_init_proposals.measured_proposals', 'os.path.lexists', 1): WRITE,
    ('config_enforcement._file_state', 'os.lstat', 1): LOADED,
    ('config_enforcement._file_state', 'os.stat', 1): LOADED,
    ('config_enforcement.enforcement_file_path', 'os.path.exists', 1): LOADED,
    ('config_enforcement.stamp_of', 'os.stat', 1): STAMP,
    ('config_files.link_loops', 'os.stat', 1): LOADED,
    ('config_lint_schema_copies.lint_schema_copies', 'os.path.isfile', 1): 'rules check compares a schema copy only when it is there; nothing is said of a copy that is not',
    ('config_override_bases._file_table_imports', 'os.stat', 1): STAMP,
    ('core_baseline._looked_up', 'os.stat', 1): "whether the directory that would hold the baseline can be looked up, before an answer of absent is used again (IT-3: the one function asked once per run): a refusal asks unsearchable.presence again",
    ('core_baseline._CoreBaseline.baseline_state', 'os.lstat', 1): "the baseline file's state: a refusal asks unsearchable.presence first, so cannot tell is 'cannot be read (<reason>)' naming the directory, and only an absent file is 'does not exist' (said for a named file)",
    ('core_directory_listing._code_files_under', '.is_dir()', 1): "the directory check's listing: a directory it cannot list is reported in its unreadable list and said",
    ('core_directory_listing._code_files_under', '.is_file()', 1): "the directory check's listing: a directory it cannot list is reported in its unreadable list and said",
    ('core_directory_listing._code_files_under', 'os.scandir', 1): "the directory check's listing: a directory it cannot list is reported in its unreadable list and said",
    ('core_families._CoreFamilies._family_signature', 'os.stat', 1): STAMP,
    ('core_scope._CoreScope._directory_target', 'os.path.isdir', 1): "whether a target a person names is a directory decides the form of the scope's note; a refusal is handled by _unusable_target",
    ('core_scope._CoreScope._unusable_target', 'os.lstat', 1): 'a target a person names: a refusal other than not found is said with its reason',
    ('core_second_opinion._option_reaches', 'os.path.isdir', 1): "whether a path argument is the project directory itself, for the host's consent: a path that cannot be told is not, so the consent enables nothing (the stricter side), and no sentence says it is missing",
    ('core_second_opinion_host.enabled_items', 'os.path.isdir', 1): "an item of HEADRACE_EXTERNAL_COMMANDS that is no existing directory enables nothing (the stricter side) and is warned of as no directory",
    ('core_second_opinion_run.program_of', 'os.path.exists', 1): "the program's file: in run_program, cannot_tell beside it asks unsearchable.presence first, so a program under a directory that cannot be searched is said as cannot be told, never as not found; _named and _outside do not ask it (the review's M4)",
    ('cpp_commands._project_dir', 'os.path.isdir', 1): MODEL,
    ('cpp_projects._cmake_dirs', 'os.path.isfile', 1): MODEL,
    ('cpp_projects._existing_databases', 'os.path.isfile', 1): MODEL,
    ('cpp_projects._existing_databases', 'os.path.lexists', 1): ODD,
    ('cpp_projects._root_entries', 'os.path.isdir', 1): MODEL,
    ('cpp_projects._strong_build_file', 'os.scandir', 1): MODEL,
    ('cpp_projects._subdirectories', '.is_dir()', 1): MODEL,
    ('cpp_projects._subdirectories', 'os.scandir', 1): MODEL,
    ('cpp_projects.cpp_manifest_signature', '.is_file()', 1): STAMP,
    ('cpp_projects.cpp_manifest_signature', 'os.scandir', 1): STAMP,
    ('cpp_projects.cpp_manifest_signature', 'os.stat', 1): STAMP,
    ('cpp_projects.cpp_project_model', 'os.path.isdir', 1): MODEL,
    ('csharp_projects._nearest_props', 'os.path.isfile', 1): MODEL,
    ('csharp_projects.csharp_manifest_signature', 'os.stat', 1): STAMP,
    ('csharp_projects.find_csharp_manifests', '.is_file()', 1): MODEL,
    ('csharp_projects.find_csharp_manifests', 'os.scandir', 1): MODEL,
    ('detected_languages._Walk._marks', '.is_dir()', 1): DETECT,
    ('detected_languages._Walk.note_file', '.is_file()', 1): DETECT,
    ('detected_languages._walk', '.is_dir()', 1): DETECT,
    ('detected_languages._walk', 'os.scandir', 1): DETECT,
    ('detection._build_file_dir_below', '.is_dir()', 1): DETECT,
    ('detection._build_file_dir_below', 'os.scandir', 1): DETECT,
    ('detection._holds_path', '.is_dir()', 1): DETECT,
    ('detection._holds_path', 'os.scandir', 1): DETECT,
    ('detection._root_files', 'os.scandir', 1): DETECT,
    ('detection._source_file_within', '.is_dir()', 1): DETECT,
    ('detection._source_file_within', '.is_file()', 1): DETECT,
    ('detection._source_file_within', 'os.scandir', 1): DETECT,
    ('detection._swift_markers', '.is_dir()', 1): DETECT,
    ('detection._swift_markers', 'os.scandir', 1): DETECT,
    ('enforcement_policy._EnforcementPolicy._write_policy', 'os.stat', 1): WRITE,
    ('git_state._entries', 'os.scandir', 1): "the hooks directory's entries for the Git state stamp: a failure is no entry, no sentence",
    ('git_state._git_directories', 'os.path.lexists', 1): 'where Git keeps its files, for the state stamp: no sentence',
    ('gitignore.GitignoreIndex._chain', 'os.lstat', 1): 'whether a directory is real before reading its .gitignore: a refusal reads none, and the walk says the directory cannot be read',
    ('gitignore.GitignoreIndex._source', '.is_file()', 1): "a .gitignore that cannot be read is said by the index's warning (the README's caps and warnings)",
    ('gitignore.GitignoreIndex._source', 'os.lstat', 1): "a .gitignore that cannot be read is said by the index's warning (the README's caps and warnings)",
    ('gitignore.GitignoreIndex.ignores_path', 'os.lstat', 1): 'as _chain',
    ('graph_validate._size', 'os.stat', 1): STAMP,
    ('hooks.GitHooks.install', 'os.path.lexists', 1): WRITE,
    ('hooks.GitHooks.uninstall', 'os.path.lexists', 1): ASKED,
    ('hooks_unreadable.unreadable_reason', 'os.lstat', 1): 'names a hook file that cannot be read, with its reason (hooks status)',
    ('incremental.IncrementalScanner._load_cache', 'os.path.lexists', 1): STAMP,
    ('incremental.IncrementalScanner.is_changed', 'os.stat', 1): STAMP,
    ('incremental.IncrementalScanner.reusable_result', 'os.stat', 1): STAMP,
    ('incremental.IncrementalScanner.update_cache', 'os.stat', 1): STAMP,
    ('js_aliases._Reader.regular', 'os.stat', 1): MODEL,
    ('js_aliases._read_model', 'os.path.lexists', 1): ODD,
    ('js_aliases._stats', 'os.stat', 1): STAMP,
    ('jvm_builds._build_kind', 'os.path.isfile', 1): MODEL,
    ('mcp_retry.held_state', 'os.path.lexists', 1): LOADED,
    ('mcp_roots._checked_project_path', 'os.path.isdir', 1): 'a usable project root is a directory; when it is not, missing_words words why from one answer of presence (cannot be used (the state) / cannot be examined (the reason) / does not exist), else it is not a directory',
    ('mcp_roots._is_directory', 'os.path.isdir', 1): "whether a client root is a directory; a root that is not one is refused with NO_OPEN_ROOT's sentence, a person sees no claim that it is missing",
    ('mcp_sections._has_directory', '.is_dir()', 1): "the instructions say a layer's directory exists only when it is listed; nothing is said when it is not",
    ('mcp_sections._has_directory', 'os.scandir', 1): "the instructions say a layer's directory exists only when it is listed; nothing is said when it is not",
    ('parallel.OptimizedCache.invalidate', 'os.path.lexists', 1): STAMP,
    ('project_map._locate_rust_files', 'os.path.isfile', 1): MODEL,
    ('project_paths.ancestor_manifest_signature', 'os.stat', 1): STAMP,
    ('project_roots._has_glob_marker', '.is_file()', 1): DETECT,
    ('project_roots._has_glob_marker', 'os.scandir', 1): DETECT,
    ('r_manifests._holds_workdir_marker', 'os.scandir', 1): DETECT,
    ('r_manifests._subproject', 'os.path.isdir', 1): MODEL,
    ('r_manifests.r_manifest_signature', '.is_file()', 1): STAMP,
    ('r_manifests.r_manifest_signature', 'os.scandir', 1): STAMP,
    ('rule_templates_frameworks._fastapi', 'os.listdir', 1): 'as _regular_file',
    ('rule_templates_frameworks._regular_file', 'os.listdir', 1): "init's framework template is proposed only when its marker file is there: no sentence about a missing marker",
    ('rule_templates_frameworks._regular_file', 'os.lstat', 1): "init's framework template is proposed only when its marker file is there: no sentence about a missing marker",
    ('rule_templates_frameworks._top_directories', '.is_dir()', 1): "init's template reads the top directories it can list: no sentence about the others",
    ('rule_templates_frameworks._top_directories', 'os.scandir', 1): "init's template reads the top directories it can list: no sentence about the others",
    ('rule_templates_r.missing_template_directories', 'os.path.isdir', 1): "init's template note lists the directories the project lacks (a proposal, never a verdict); a directory whose presence cannot be told is left out of it and named with its reason (untold_template_directories asks unsearchable.presence)",
    ('rust_lints._candidate_roots', 'os.path.isfile', 1): MODEL,
    ('rust_lints._chain_lints', 'os.path.isfile', 1): MODEL,
    ('rust_lints._crate_of', 'os.path.isfile', 1): MODEL,
    ('rust_lints._file_lints', 'os.stat', 1): STAMP,
    ('rust_lints._layout_lints', 'os.path.isfile', 1): MODEL,
    ('rust_lints._package_of', 'os.path.isfile', 1): MODEL,
    ('rust_lints.module_allowed_lints', 'os.path.isfile', 1): MODEL,
    ('rust_lints.rust_locations', 'os.path.isfile', 1): MODEL,
    ('rust_lints.rust_locations.package_of', 'os.path.isfile', 1): MODEL,
    ('scanner.ProjectScanner._parse_file', 'os.stat', 1): 'a file the scan reads: not found is raised as such, any other refusal is its parse_error, said in the result',
    ('source_extensions.unread_collector.passed', '.is_file()', 1): WALK,
    ('source_links.link_not_entered', 'os.lstat', 1): 'whether an entry of a listing is a symbolic link: one that cannot be told is no link the walk names (the walk itself says a directory it cannot list)',
    ('source_links.link_not_entered', 'os.stat', 1): 'where a symbolic link leads: a link the system cannot follow is named with its state, the system\'s reason (a link that leads nowhere), never left out',
    ('derived._recorded_hashes', 'os.listdir', 1): STAMP + ": Headrace's own installation, no file of the project; one that cannot be listed leads to the hashes of the files",
    ('derived._source_files', 'os.walk', 1): "the token of Headrace's own package, no file of the project: a directory that cannot be listed raises (onerror), so there is no token, no disk cache is used, and the log says why",
    ('source_walk._in_go_module', 'os.path.isfile', 1): DETECT,
    ('source_walk._listing', 'os.scandir', 1): WALK,
    ('source_walk.skip_reason', 'os.path.isfile', 1): 'whether the walk skips an output directory: a marker that cannot be told keeps the directory scanned (no file is lost), no sentence',
    ('build_file_patterns.held_build_file', '.is_file()', 1): DETECT,
    ('build_file_patterns.held_build_file', 'os.path.isfile', 1): DETECT,
    ('build_file_patterns.held_build_file', 'os.scandir', 1): DETECT,
    ('source_walk.holds_project_manifest', '.is_dir()', 1): DETECT,
    ('source_walk.holds_project_manifest', 'os.scandir', 1): DETECT,
    ('source_walk.record_links', '.is_symlink()', 1): WALK,
    ('source_walk.walk_source_files', '.is_dir()', 1): WALK,
    ('source_walk.walk_source_files', '.is_file()', 1): WALK,
    ('source_walk_r.r_output_source', 'os.path.isfile', 1): 'as source_walk.skip_reason',
    ('subprojects._on_disk', 'os.listdir', 1): DETECT,
    ('swift_package_files._read_pbxproj', 'os.stat', 1): 'a project file that cannot be read is said by its warning (FileNotFoundError: none)',
    ('swift_packages._directory_facts', '.is_dir()', 1): MODEL,
    ('swift_packages._directory_facts', '.is_file()', 1): MODEL,
    ('swift_packages._directory_facts', 'os.scandir', 1): MODEL,
    ('swift_packages._is_dir', 'os.path.isdir', 1): MODEL,
    ('swift_packages._subdirectories', '.is_dir()', 1): MODEL,
    ('swift_packages._subdirectories', 'os.scandir', 1): MODEL,
    ('swift_packages.swift_manifest_signature', 'os.stat', 1): STAMP,
    ('sync.DataSync.export_graph_json', 'os.path.lexists', 1): WRITE,
    ('sync.SyncManager.written', 'os.path.lexists', 1): WRITE,
    ('sync.SyncManager.get_sync_status', 'os.path.lexists', 1): "sync status' marker: asked after unsearchable.told_or_refused, which stops the command with the state's sentence (exit 2) when its place cannot be told, so 'does not exist' is said only of a marker that is not there",
    ('sync._mtime', 'os.stat', 1): STAMP,
    ('tools/sync_tools.SyncExportTool.execute_tool', 'os.path.lexists', 1): WRITE,
    ('utils._canonical_case', 'os.listdir', 1): 'the case of a path as the disk spells it: a directory it cannot list keeps the name as given',
    ('utils.refused_name', 'os.lstat', 1): "returns the system's refusal of a name for the caller to say",
    ('utils.resolve_in_project', 'os.stat', 1): 'resolving a path a person names: a refusal is raised with its reason (_unresolvable)',
    ('benchmark._load_test_codes', 'path_exists', 1): RAISES,
    ('checkers/coverage.TestCoverageChecker._build_index', 'os.walk', 1): "the test-file check's index of test files: a directory os.walk cannot list gives no test file, so the finding stays (it says none was found)",
    ('cli_base._in_worktree', 'path_is_symlink', 1): "a changed path looked at itself: a refusal raises. check --base's selection lets it stop the command (base_selection); pre-commit's worktree form counts the path as not gone, so the file is checked and its refusal said (_gone_from_worktree); the cycle step that did not run keeps the path as a file of the run's own (no_regular_files: the stricter side)",
    ('project_place.named_place', 'path_is_dir', 1): "whether the place a person names reaches a directory (k2-1): "
        "one that cannot be told is no directory, so a link keeps its own name and the caller's look at it (_resolve_target's "
        "stat, the root finders) says the refusal with its reason",
    ('cli_base._in_worktree', 'path_is_file', 1): "whether a file is there, links followed: a refusal is an answer of its own (None). pre-commit's worktree form counts it as not gone, so the file is checked and its refusal said (_gone_from_worktree); the cycle step that did not run keeps the path as a file of the run's own (no_regular_files); check --base's selection asks only whether the path is a link, so a target that refuses the look stops nothing (base_selection)",
    ('cli_commands._project_dir', 'path_is_dir', 1): ASKED,
    ('cli_commands._resolve_target', '.stat()', 1): ASKED,
    ('cli_commands._resolve_target', 'path_is_dir', 1): ASKED,
    ('cli_commands.missing_path_line', 'path_exists', 1): ASKED,
    ('cli_output_file.leads_outside', 'os.path.islink', 1): "--output held to its bases (the second look's L1 of 2026-12-17): whether a directory on the output's way is a symbolic link, so that its real path is asked for it alone; not an answer to whether something is there: refused_write was asked of the output's directories just before",
    ('cli_output_file._here', 'os.getcwd', 1): "--output held to the current directory (the second look's M1 (b), 2026-12-17; the short look's F1, 2026-12-18): the place a relative --output starts, which a current directory that is gone refuses with its reason; for an absolute --output it is gone means only the root holds the way",
    ('cli_output_file.write_output', 'path_is_symlink', 1): "--output: a link at the file itself is removed so that the file replaces it, never written through (finding 02-3); refused_write asked of its directories just before",
    ('config_infer._ConfigInfer._layer_directories', 'os.walk', 1): "init's layer inference walks the directories it can list (a proposal, not a verdict); the scan's warning says what it cannot read",
    ('core.CoreChecker.check_file', 'path_exists', 1): ASKED,
    ('core.CoreChecker.check_file', 'path_is_file', 1): ASKED,
    ('core_families._CoreFamilies._family_entries', '.stat()', 1): STAMP,
    ('csharp_projects._nearest_props', 'os.path.isfile', 2): MODEL,
    ('git_state._gitdir_from_file', 'path_is_dir', 1): RAISES,
    ('gitignore.GitignoreIndex._source', '.stat()', 1): "a .gitignore that cannot be read is said by the index's warning",
    ('graph_json.GraphJsonReader.load', 'path_is_file', 1): RAISES,
    ('graph_validate._load', 'path_is_file', 1): ASKED,
    ('hooks.GitHooks._find_git_dir', 'path_is_dir', 1): ASKED,
    ('hooks.GitHooks.install', 'os.path.lexists', 2): WRITE,
    ('hooks.GitHooks.install', 'os.path.lexists', 3): WRITE,
    ('hooks.GitHooks.uninstall', 'os.path.lexists', 2): ASKED,
    ('host_programs.git_command', 'os.path.isfile', 1): "git found nowhere it can be run: a file named git on an absolute entry of the search path makes the error the system's own (Permission denied, review R12, F21), as starting it gave before",
    ('host_programs.command_in', 'os.access', 1): 'the lookup of a program Headrace starts or prints (git, init\'s headrace-mcp, the second opinion\'s program on Windows) on the absolute entries of the search path: a place it cannot read holds no program it takes, and nothing is said of it',
    ('host_programs.command_in', 'os.path.isfile', 1): "the same lookup: a program is a file of that place (for the second opinion, run_program's cannot_tell asks unsearchable.presence first; the review's M4)",
    ('incremental.IncrementalScanner.get_cached_result', 'path_exists', 1): RAISES,
    ('incremental.IncrementalScanner.get_deleted_files', 'path_exists', 1): RAISES,
    ('jvm_builds._build_kind', 'os.path.isfile', 2): MODEL,
    ('jvm_builds._build_kind', 'os.path.isfile', 3): MODEL,
    ('layer_subprojects._walk_down', '.is_dir()', 1): "init's subprojects of other families: a proposal from the directories it can list, no sentence of the others",
    ('layer_subprojects._walk_down', '.is_dir()', 2): "init's subprojects of other families: a proposal from the directories it can list, no sentence of the others",
    ('project_roots._git_common_dir', 'path_is_symlink', 1): RAISES,
    ('project_roots._is_dir', 'path_is_dir', 1): "whether the start of the walk up is a directory: a path whose contents cannot be told is refused by the command before (untold_line); the markers ask presence (_marked: one that cannot be told marks its directory, IT-2 H1)",
    ('r_manifests.r_manifest_signature', '.stat()', 1): STAMP,
    ('rule_ui.RuleUI.__init__', 'path_exists', 1): RAISES,
    ('rule_ui.RuleUI.__init__', 'path_is_dir', 1): RAISES,
    ('rule_ui.RuleUI.generate_html', 'path_exists', 1): RAISES,
    ('rust_lints._layout_lints', 'os.path.isfile', 2): MODEL,
    ('scanning.ProjectScanning._scan_single_file', '.stat()', 1): 'a file the scan reads: a refusal leaves it out of the scan; check_file reads it again and says the refusal',
    ('source_walk._marker_reason', 'os.path.isfile', 1): 'whether the walk skips an output directory: a marker that cannot be told keeps the directory scanned (no file is lost), no sentence',
    ('source_walk_r.r_output_source', 'os.path.isfile', 2): 'as source_walk.skip_reason',
    ('subprojects._on_disk', 'path_is_file', 1): RAISES,
    ('sync.DataSync.import_graph_json', 'path_is_file', 1): RAISES,
    ('sync._to_read', 'path_is_file', 1): ASKED,
    ('sync.SyncManager.get_sync_status', 'path_exists (passed)', 1): ("the external graph.json's place as "
        "graph_json.default_graph_json chose it: under .headrace, the state of .headrace has already stopped the command "
        "(told_or_refused just above); the default of earlier versions under a directory that cannot be searched is "
        "named by graph_json_error with the system's reason (review G1); one in a directory that is a link that leads "
        "nowhere or loops is not chosen by default_graph_json, which then names the new default (queue IT-3)"),
    # ('sync.SyncManager.get_sync_status', 'path_exists', 1) left (K2 line 1, N-39): the export is looked at by the one reader
    ('team.TeamCollaboration.__init__', 'path_exists', 1): RAISES,
    ('team.TeamCollaboration.__init__', 'path_is_dir', 1): RAISES,
    ('tools/argument_resolver._a_file', 'path_is_dir', 1): RAISES,
    ('tools/check_tools._is_project_file', 'path_is_file', 1): RAISES,
    ('tools/project_tools.CheckProjectTool.execute_tool', 'path_exists', 1): ASKED,
    ('tools/project_tools.CheckProjectTool.execute_tool', 'path_is_dir', 1): ASKED,
    ('tools/project_tools.CheckProjectTool.execute_tool', 'path_is_dir', 2): ASKED,
    ('tools/project_tools.CheckProjectTool.execute_tool', 'path_is_file', 1): ASKED,
    ('utils._is_case_insensitive', 'path_exists', 1): RAISES,
    ('utils.existing_project_relpath', 'path_exists', 1): RAISES,
    ('cache_keys._read_key', 'except FileNotFoundError', 1): STAMP,
    # Found by IT-3's wider scan (the stat wrappers, shutil.which, safe_io's own probes, errno readings)
    ('checkers/coverage_rules', 'errno.ENOENT', 1): "the test-file check's absent errnos (_ABSENT_ERRNOS, read by _is_regular_file, listed): not found, under a file, a symbolic link that leads nowhere and a loop are read as no test file there (a link that leads nowhere or a loop is not there, the rule of 2026-12-05: pre-commit --staged passes, exit 0); no permission is raised and said ('cannot access the path, so the corresponding test file cannot be checked'), exit 1; both as on main (the review's H4 reproduction). The same set holds ENAMETOOLONG, read as no test file: a name too long cannot be told (IT-3 round 2, H1), a reading of the stream test-file-salvage's file, for the lead",
    ('checkers/coverage_rules', 'errno.ENOTDIR', 1): "as the test-file check's errno.ENOENT",
    ('core_scope._CoreScope._unusable_target', 'errno.ENOENT', 1): "as its os.lstat: not found is left to the scope's note, and a target under a symbolic link that leads nowhere is not found (not there, the rule of 2026-12-05: the pre-flight's test_presence note, go ahead); mode 0 on its way is refused with its reason (the directory that cannot be searched named), a loop as 'path cannot be resolved (symlink loop)'; all as on main",
    ('core_scope._CoreScope._unusable_target', 'errno.ENOTDIR', 1): "as its errno.ENOENT",
    ('cpp_projects._size', 'os.path.getsize', 1): "the bytes a compilation database counts against the read budget: one that cannot be examined counts 0, and its read (read_compile_database) says why it cannot be read",
    ('parallel.OptimizedCache._disk_dir_is_safe', 'is_real_dir', 1): STAMP,
    ('children.run_once', 'except FileNotFoundError', 1): "a child's program, started: not found is the system's answer that the program (or what it needs to start) is not there, given as NotStarted(MISSING) with the system's words, and said by each caller; it is never read as found",
    ('core_second_opinion_run._started', 'except FileNotFoundError', 1): "the opinion's program, started: program_of asked unsearchable.presence of its file and of each directory of the search path first, so not found here is a program that is not there",
    ('detection.root_language', '.glob()', 1): DETECT,
    ('git_state._signature', 'os.lstat (passed)', 1): STAMP,
    ('git_state._signature', 'os.stat (passed)', 1): STAMP,
    ('parallel.OptimizedCache.get_stats', '.glob()', 1): STAMP,
    ('parallel.OptimizedCache.invalidate', '.glob()', 1): STAMP,
    ('parallel.OptimizedCache._write_entry', 'except FileNotFoundError', 1): STAMP,
    ('rule_ui.RuleUI.load_config', 'except FileNotFoundError', 1): "the rules page reads rules.yaml: safe_read_text refuses every symbolic link on the way, so not found is no file there (the defaults); any refusal is raised as RuleConfigError and said",
    ('scanner.ProjectScanner._parse_file', 'except FileNotFoundError', 1): 'a file the scan reads: not found is raised as such (it left between the walk and the read), any other refusal is its parse_error, said in the result',
    ('scanner.ProjectScanner.parse_path', 'except FileNotFoundError', 1): 'the incremental scan: a file the walk found and the read does not is one that left; no sentence says it is missing',
    ('swift_package_files._read_pbxproj', 'except FileNotFoundError', 1): 'a project file that cannot be read is said by its warning (FileNotFoundError: none)',
    # line S of K1 line B (the view of a side of git): the lead's word of 2026-12-22 (line S), for host.py's looks at
    # directories above the repository's top, the resolver of the design's section 2.6
    ('cli_side_view.SideView._directory_at', 'errno.ENOTDIR', 1): "makes the error of a file that stands where a directory is asked for, and reads none: the look that found the file did not fail",
    ('cli_side_view.SideView._directory_at', 'errno.ENOTDIR', 2): "as its errno.ENOTDIR, 1: the words of the same error",
    ('host._Reader.outside', 'errno.ENOTDIR', 1): "makes the error of a file with names left behind it, which os.lstat found, and reads none: the reading ends there with the system's own answer",
    ('host._entry', 'os.access', 1): "whether a directory above the repository's top, or outside it, that os.lstat found may be entered: where it may not, a reading ends there if any name is left, `..` too, and the view of this machine, which is handed the path as it stands, says the system's own 'Permission denied'. No is never read as nothing there",
    ('host._entry', 'os.lstat', 1): "the resolver of where a path enters the repository (host.enter; and host.places_from, once a run, for the top itself where its identity is not given): one entry above the repository's top, or on the way of a path that never meets the top, looked at without following. Where the top is known, by its text or by its identity, no entry of the working tree is looked at: the walk stops where it meets the top, and a place inside the repository is read in the side's own tree. Where the top is known by neither (a file system that gives a directory no identity and a path spelt otherwise than the top; a second mount of a directory below the top) the walk passes it unseen and does look at entries below it: the path is then outside the repository to every side, and this machine answers it (host.enter says so, and Places names the case). A failure ends the reading and is the answer, the system's own error: the view of this machine is not asked for a path with names left behind a failure (the invariant of ruling R20d, tests/test_refusals_of_this_machine.py). The lead's word of 2026-12-22 (line S), and the rulings of 2026-12-23 on the looks' k1bs-2 and k1bsb-7",
}


def _kind(call: ast.Call) -> str:
    func = call.func
    if isinstance(func, ast.Name) and func.id in SAFE_IO:
        return func.id  # safe_io's probes, imported by name (the reads presence is built on: the second look's L2)
    if not isinstance(func, ast.Attribute):
        return ""
    owner = func.value
    if isinstance(owner, ast.Attribute) and isinstance(owner.value, ast.Name) and owner.value.id == "os" and \
            owner.attr == "path" and func.attr in OS_PATH:
        return f"os.path.{func.attr}"
    if isinstance(owner, ast.Name) and owner.id == "os" and func.attr in OS:
        return f"os.{func.attr}"
    if isinstance(owner, ast.Name) and owner.id == "safe_io" and func.attr in SAFE_IO:
        return func.attr
    if isinstance(owner, ast.Name) and owner.id == "shutil" and func.attr in SHUTIL:
        return f"shutil.{func.attr}"
    if func.attr in WALKS:
        return f".{func.attr}()"
    if func.attr == "cwd" and isinstance(owner, ast.Name) and owner.id == "Path":
        return "Path.cwd"
    if func.attr == "stat" and not (isinstance(owner, ast.Name) and owner.id == "os"):
        return ".stat()"  # Path.stat and DirEntry.stat
    return f".{func.attr}()" if func.attr in METHODS and not call.args else ""


def _probe_name(node: ast.AST) -> str:
    """The name of a probe the node refers to without calling it (safe_io's probes by name or as safe_io.<name>,
    os.path.<exists...>, os.<listdir...>), "" for anything else"""
    if isinstance(node, ast.Name) and node.id in SAFE_IO:
        return node.id
    if isinstance(node, ast.Attribute):
        owner = node.value
        if isinstance(owner, ast.Attribute) and isinstance(owner.value, ast.Name) and owner.value.id == "os" and \
                owner.attr == "path" and node.attr in OS_PATH:
            return f"os.path.{node.attr}"
        if isinstance(owner, ast.Name) and owner.id == "os" and node.attr in OS:
            return f"os.{node.attr}"
        if isinstance(owner, ast.Name) and owner.id == "safe_io" and node.attr in SAFE_IO:
            return node.attr
        if isinstance(owner, ast.Name) and owner.id == "shutil" and node.attr in SHUTIL:
            return f"shutil.{node.attr}"
    return ""


def _passed(call: ast.Call) -> list:
    """"<probe> (passed)" for each probe the call is given as an argument (`_probed(path_is_file, path)`): the callee
    looks with it, so the look is the caller's direct read (round 2, M1 of the review: the guard saw calls only)"""
    return [f"{name} (passed)" for name in (_probe_name(argument) for argument in
                                            [*call.args, *(keyword.value for keyword in call.keywords)]) if name]


def _in_calls(tree: ast.AST) -> Set[int]:
    """The nodes of tree that are a call's function or one of its arguments (_kind and _passed read those): a probe
    named anywhere else (a name, a tuple, a default) is given to code that looks with it as well, so it is this
    place's direct read too (IT-3)"""
    return {id(part) for node in ast.walk(tree) if isinstance(node, ast.Call)
            for part in (node.func, *node.args, *(keyword.value for keyword in node.keywords))}


def _errno_reading(node: ast.Attribute, raised: Set[int]) -> bool:
    """errno.ENOENT / errno.ENOTDIR read outside a raise: a handler that takes "not found" for "not there" by its
    number (`except OSError as e: if e.errno == errno.ENOENT`), the form `except FileNotFoundError` has by its name"""
    return isinstance(node.value, ast.Name) and node.value.id == "errno" and node.attr in ERRNOS and id(node) not in raised


def _not_found(handler: ast.ExceptHandler) -> bool:
    """Whether an except clause names FileNotFoundError or NotADirectoryError (alone or in a tuple)"""
    named = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type] if handler.type else []
    return any((isinstance(name, ast.Name) and name.id in NOT_FOUND) or
               (isinstance(name, ast.Attribute) and name.attr in NOT_FOUND) for name in named)


class _Looks(ast.NodeVisitor):
    """The direct looks of one module's tree, added to found as (module.function, kind, place)"""

    def __init__(self, module: str, tree: ast.AST, found: Set[Tuple[str, str, int]]):
        self.module, self.found, self.stack, self.counts = module, found, [], {}
        self.in_calls = _in_calls(tree)
        self.raised = {id(inner) for node in ast.walk(tree) if isinstance(node, ast.Raise) for inner in ast.walk(node)}

    def visit_FunctionDef(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()
    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def _add(self, kind):
        where = ".".join([self.module, *self.stack])
        self.counts[(where, kind)] = self.counts.get((where, kind), 0) + 1
        self.found.add((where, kind, self.counts[(where, kind)]))

    def visit_Call(self, node):
        kind = _kind(node)
        if kind:
            self._add(kind)
        for passed in _passed(node):  # a probe passed as a value is a direct look as well (round 2, M1)
            self._add(passed)
        self.generic_visit(node)

    def _named_probe(self, node):
        name = _probe_name(node)
        if name and id(node) not in self.in_calls:  # a probe kept in a name, a tuple or a default (IT-3)
            self._add(f"{name} (passed)")

    def visit_Name(self, node):
        self._named_probe(node)

    def visit_Attribute(self, node):
        self._named_probe(node)
        if _errno_reading(node, self.raised):
            self._add(f"errno.{node.attr}")
        self.generic_visit(node)

    def visit_Try(self, node):
        if any(_not_found(handler) for handler in node.handlers):
            self._add("except FileNotFoundError")
        self.generic_visit(node)


def sites() -> Set[Tuple[str, str, int]]:
    """(module.function, the kind of look, its place among the looks of that kind in the function: 1, 2, ...) for every
    direct look outside OWN, so that a second look inside a listed function is a site of its own (the second look's L2)"""
    found: Set[Tuple[str, str, int]] = set()
    for path in sorted(SRC.rglob("*.py")):
        module = path.relative_to(SRC).with_suffix("").as_posix()
        if module not in OWN:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            _Looks(module, tree, found).visit(tree)
    return found


def test_no_reader_looks_at_the_file_system_outside_the_one_function_unless_it_is_listed():
    assert sorted(sites() - set(ALLOWED)) == [], "ask headrace.unsearchable.presence, or list the site with its reason"


def test_no_entry_of_the_list_is_stale():
    assert sorted(set(ALLOWED) - sites()) == [], "a site that no longer looks: remove its line"


def test_every_entry_has_a_reason():
    assert all(reason.strip() for reason in ALLOWED.values())

