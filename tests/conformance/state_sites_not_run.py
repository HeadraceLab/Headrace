"""The listed sites of tests/test_is_it_there_one_function.py that no cell of the row one-answer runs in the three
ways yet (IT-2, part E; measured on the head of is-it-there-2 in ts3.12): the build and module models of the other
languages, init's templates, the API modules of the rules page and the team files, the caches' stamps. Each needs a
case whose project reaches it (a project of that language with the directory it reads in the three ways); until then
it is read, not run. tests/test_is_it_there_sites_run.py fails for a listed site that is neither run nor here."""
# cli_cycles._Sides._project_at's removal of a link (IT-3 round 2, H2) reads the extraction of a base revision, never
# the working tree the row puts in the three ways; and it runs only where the place has nothing to read (a link that
# leads nowhere or a loop on its way): where the place cannot be told (a link to a directory at mode 0 outside the
# repository, the third way) _project_at raises before it. Held by the real repositories of
# test_is_it_there_3_review.py and test_is_it_there_3_round3.py (the two links, the project's own directory and one on
# its way; the mode-0 way as the sentence that names the revision), not by the row
# NOT_YET_RUN counts the listed sites that no cell of the row one-answer runs yet; an entry is added only by the lead,
# with a reason, seen by an independent look (L2).
NOT_YET_RUN = frozenset((
    ('build_file_patterns.held_build_file', '.is_file()', 1),
    ('build_file_patterns.held_build_file', 'os.path.isfile', 1),
    ('build_file_patterns.held_build_file', 'os.scandir', 1),
    ('cache_keys._create_key', 'os.path.lexists', 1),
    ('cache_keys._read_key', 'except FileNotFoundError', 1),
    ('cache_keys._read_key', 'os.lstat', 1),
    ('checkers/coverage_r.test_stems', 'os.listdir', 1),
    ('checkers/coverage_r.test_stems', 'os.path.isfile', 1),
    ('checkers/dependency_context._file_stamp', 'os.stat', 1),
    ('checkers/naming.NamingChecker._manifest_targets', 'os.stat', 1),
    ('checkers/naming.NamingChecker._rust_target_file', 'os.path.isfile', 1),
    ('checkers/path_globs._close_directories', '.is_dir()', 1),
    ('checkers/path_globs._close_directories', '.is_symlink()', 1),
    ('checkers/path_globs._close_directories', 'os.scandir', 1),
    ('checkers/r_structure._missing_entry_points', 'os.path.isfile', 1),
    ('checkers/r_structure.project_findings', 'os.path.isfile', 1),
    # children.run_once (line K8 L1, 2026-12-23): its "not found" is a program that is not there, never a directory the
    # row puts in the three ways; the package reaches it only through the check that this interpreter runs Python
    # (parse_isolation.python_child_check, answered once per process and kept) and taskkill on Windows, so whether a
    # cell starts it depends on what the process ran before, not on the cell. The same kind as
    # core_second_opinion_run._started below. Held by tests/test_children.py
    # (test_a_program_that_is_not_there_is_not_started_not_finished: NotStarted(MISSING), never Finished)
    ('children.run_once', 'except FileNotFoundError', 1),
    ('cli_cycles._Sides._project_at', 'path_is_symlink', 1),
    ('cli_init_families.kept_template_files', 'os.path.lexists', 1),
    # Line S of K1 line B (the view of a side of git): no entry point asks a side of git yet, since no module of the
    # package imports cli_side_view, and host is asked by it alone; so no cell of the row reaches these three
    # functions. False from the day a command or a tool judges by a side's rules: the line that joins the view to it
    # takes these entries out, or gives each that stays a reason of its own. Until then held by
    # tests/test_refusals_of_this_machine.py (host._entry's two looks, each reached and refused; for _directory_at,
    # that a file there is not taken for a directory:
    # test_a_file_that_takes_the_place_of_a_directory_the_walk_has_passed_is_no_directory; the number and the words of
    # its error reach no answer) and by tests/test_views_conform.py (what os.access answers:
    # test_nothing_is_answered_past_a_directory_of_this_machine_that_may_not_be_entered, which is skipped where the
    # user is root; for host._Reader.outside, the number of its error:
    # test_a_persons_words_that_climb_out_of_the_top_are_this_machines_as_typed, a file with names behind it, outside)
    ('cli_side_view.SideView._directory_at', 'errno.ENOTDIR', 1),
    ('cli_side_view.SideView._directory_at', 'errno.ENOTDIR', 2),
    ('host._Reader.outside', 'errno.ENOTDIR', 1),
    ('host._entry', 'os.access', 1),
    ('host._entry', 'os.lstat', 1),
    ('config_files.link_loops', 'os.stat', 1),
    ('core_families._CoreFamilies._family_entries', '.stat()', 1),
    ('core_families._CoreFamilies._family_signature', 'os.stat', 1),
    ('core_second_opinion._option_reaches', 'os.path.isdir', 1),
    ('core_second_opinion_host.enabled_items', 'os.path.isdir', 1),
    ('core_second_opinion_run._started', 'except FileNotFoundError', 1),
    ('core_second_opinion_run.program_of', 'os.path.exists', 1),
    ('cpp_commands._project_dir', 'os.path.isdir', 1),
    ('cpp_projects._cmake_dirs', 'os.path.isfile', 1),
    ('cpp_projects._existing_databases', 'os.path.isfile', 1),
    ('cpp_projects._existing_databases', 'os.path.lexists', 1),
    ('cpp_projects._root_entries', 'os.path.isdir', 1),
    ('cpp_projects._strong_build_file', 'os.scandir', 1),
    ('cpp_projects._subdirectories', '.is_dir()', 1),
    ('cpp_projects._subdirectories', 'os.scandir', 1),
    ('cpp_projects.cpp_manifest_signature', '.is_file()', 1),
    ('cpp_projects.cpp_manifest_signature', 'os.scandir', 1),
    ('cpp_projects.cpp_manifest_signature', 'os.stat', 1),
    ('csharp_projects._nearest_props', 'os.path.isfile', 1),
    ('csharp_projects._nearest_props', 'os.path.isfile', 2),
    ('csharp_projects.csharp_manifest_signature', 'os.stat', 1),
    ('csharp_projects.find_csharp_manifests', '.is_file()', 1),
    ('csharp_projects.find_csharp_manifests', 'os.scandir', 1),
    ('detection._source_file_within', '.is_dir()', 1),
    ('detection._source_file_within', '.is_file()', 1),
    ('detection._source_file_within', 'os.scandir', 1),
    ('gitignore.GitignoreIndex._chain', 'os.lstat', 1),
    ('graph_validate._size', 'os.stat', 1),
    ('host_programs.command_in', 'os.access', 1),
    ('host_programs.command_in', 'os.path.isfile', 1),
    ('incremental.IncrementalScanner.get_cached_result', 'path_exists', 1),
    ('incremental.IncrementalScanner.get_deleted_files', 'path_exists', 1),
    ('jvm_builds._build_kind', 'os.path.isfile', 1),
    ('jvm_builds._build_kind', 'os.path.isfile', 2),
    ('jvm_builds._build_kind', 'os.path.isfile', 3),
    ('mcp_retry.held_state', 'os.path.lexists', 1),
    ('mcp_roots._is_directory', 'os.path.isdir', 1),
    ('parallel.OptimizedCache.get_stats', '.glob()', 1),
    ('parallel.OptimizedCache.invalidate', '.glob()', 1),
    ('parallel.OptimizedCache.invalidate', 'os.path.lexists', 1),
    ('parallel.OptimizedCache._write_entry', 'except FileNotFoundError', 1),
    ('project_roots._git_common_dir', 'path_is_symlink', 1),
    ('project_roots._has_glob_marker', '.is_file()', 1),
    ('project_roots._has_glob_marker', 'os.scandir', 1),
    ('r_manifests._holds_workdir_marker', 'os.scandir', 1),
    ('r_manifests._subproject', 'os.path.isdir', 1),
    ('r_manifests.r_manifest_signature', '.is_file()', 1),
    ('r_manifests.r_manifest_signature', '.stat()', 1),
    ('r_manifests.r_manifest_signature', 'os.scandir', 1),
    ('rule_templates_frameworks._fastapi', 'os.listdir', 1),
    ('rule_templates_frameworks._regular_file', 'os.listdir', 1),
    ('rule_templates_frameworks._regular_file', 'os.lstat', 1),
    ('rule_templates_frameworks._top_directories', '.is_dir()', 1),
    ('rule_templates_frameworks._top_directories', 'os.scandir', 1),
    ('rule_templates_r.missing_template_directories', 'os.path.isdir', 1),
    ('rule_ui.RuleUI.__init__', 'path_exists', 1),
    ('rule_ui.RuleUI.__init__', 'path_is_dir', 1),
    ('rule_ui.RuleUI.generate_html', 'path_exists', 1),
    ('rule_ui.RuleUI.load_config', 'except FileNotFoundError', 1),
    ('rust_lints._candidate_roots', 'os.path.isfile', 1),
    ('rust_lints._chain_lints', 'os.path.isfile', 1),
    ('rust_lints._crate_of', 'os.path.isfile', 1),
    ('rust_lints._file_lints', 'os.stat', 1),
    ('rust_lints._layout_lints', 'os.path.isfile', 1),
    ('rust_lints._layout_lints', 'os.path.isfile', 2),
    ('rust_lints._package_of', 'os.path.isfile', 1),
    ('rust_lints.module_allowed_lints', 'os.path.isfile', 1),
    ('rust_lints.rust_locations', 'os.path.isfile', 1),
    ('rust_lints.rust_locations.package_of', 'os.path.isfile', 1),
    ('scanning.ProjectScanning._scan_single_file', '.stat()', 1),
    ('source_walk._in_go_module', 'os.path.isfile', 1),
    ('source_walk.holds_project_manifest', '.is_dir()', 1),
    ('source_walk.holds_project_manifest', 'os.scandir', 1),
    ('subprojects._on_disk', 'os.listdir', 1),
    ('subprojects._on_disk', 'path_is_file', 1),
    ('swift_package_files._read_pbxproj', 'except FileNotFoundError', 1),
    ('swift_package_files._read_pbxproj', 'os.stat', 1),
    ('swift_packages._directory_facts', '.is_dir()', 1),
    ('swift_packages._directory_facts', '.is_file()', 1),
    ('swift_packages._directory_facts', 'os.scandir', 1),
    ('swift_packages._is_dir', 'os.path.isdir', 1),
    ('swift_packages._subdirectories', '.is_dir()', 1),
    ('swift_packages._subdirectories', 'os.scandir', 1),
    ('swift_packages.swift_manifest_signature', 'os.stat', 1),
    ('team.TeamCollaboration.__init__', 'path_exists', 1),
    ('team.TeamCollaboration.__init__', 'path_is_dir', 1),
    # IT-3's wider scan: the first two are the module's set of absent errnos (read by _is_regular_file, which the
    # row reaches: a module's constant is no function a run records); the others are reached by no cell of the row yet
    ('checkers/coverage_rules', 'errno.ENOENT', 1),
    ('checkers/coverage_rules', 'errno.ENOTDIR', 1),
    # --output held to the project (the review's M1 of 2026-12-12, the lead's ruling (a); the second look's M1 and L1 of
    # 2026-12-17: the same checks, two bases, linear): the identity checks of cli_output_file.outside_on_the_way run only after
    # refused_write has let every directory of the output's way through, so no cell in the three ways reaches them,
    # by construction; this row is false if refused_write ever lets a directory that cannot be told through to them
    ('project_place.project', 'os.stat', 1),  # K2 line 1: cli_output_file._root's lookup, moved
    ('cli_output_file.leads_outside', 'os.path.islink', 1),
    ('cli_output_file._here', 'os.getcwd', 1),
    ('cpp_projects._size', 'os.path.getsize', 1),
    ('parallel.OptimizedCache._disk_dir_is_safe', 'is_real_dir', 1),
    # Added by the lead's word of 2026-12-12 17:35, to be seen by the second look at this repair (line R-C). Neither is
    # reachable by the row's three ways, which put a directory (.headrace, pkg) of a Python project in a state that
    # cannot be told: repository_files._first_time stats a file only when a kind said once per state (Cargo.toml,
    # go.mod, compile_commands.json) is refused, and the row's projects hold no such manifest; it becomes false with a
    # cell whose project holds one of them under the directory the row puts in the three ways. source_walk.
    # is_special_entry looks at a walked entry with a source extension that is no regular file (a named pipe, a link
    # that leads nowhere), and the three ways change only a directory, which the walk never takes for a source file; it
    # becomes false with a cell whose walked directory holds such an entry.
    ('repository_files._first_time', 'os.stat', 1),
    ('source_walk.is_special_entry', '.stat()', 1),
    # The lead's ruling of 2026-12-22 on the look k1a1-2: the row's three ways put the rules file's directory where
    # whether the file is there cannot be told, so it cannot be loaded and every write is closed before the write
    # policy is asked: its stat of the target (enforcement_policy._write_policy) and the Git area it protects
    # (git_state, which the policy asks) are not reached. Each runs again with a cell whose rules load while the place
    # written or the Git directory is put in the three ways.
    ('enforcement_policy._EnforcementPolicy._write_policy', 'os.stat', 1),
    ('git_state._entries', 'os.scandir', 1),
    ('git_state._git_directories', 'os.path.lexists', 1),
    ('git_state._gitdir_from_file', 'path_is_dir', 1),
    ('git_state._signature', 'os.lstat (passed)', 1),
    ('git_state._signature', 'os.stat (passed)', 1),
))


def _case_insensitive(directory) -> bool:
    from pathlib import Path
    from headrace.utils import _is_case_insensitive
    return _is_case_insensitive(Path(directory))


# Listed sites the row reaches on some platforms only (round 3: the gate's linux3.15 did not reach the first):
# site -> (whether it is owed in the directory the row runs in, why). Searched by class in round 3: the listed sites
# whose function is called under a test of the platform (sys.platform, os.name, a case-sensitivity probe, a root user):
# only this one; the others test the platform inside a function the row reaches anyway (program_of,
# cpp_commands._project_dir, GitHooks.install, resolve_in_project, _is_case_insensitive), and cache_keys._read_key is
# not yet reached. A root user (mode 0 locks nothing) makes no row here: the row one-answer is not made as root
# (state_rows: "a root user searches every directory"), and the matrix's containers run the suite as a user of their own.
PLATFORM_DEPENDENT = {
    ("utils._canonical_case", "os.listdir", 1): (
        _case_insensitive, "utils.resolve_in_project calls it only on a case-insensitive file system (macOS, Windows), "
                           "to take a path's spelling on disk; a case-sensitive one (Linux) never runs it"),
}


def platform_excused(directory) -> dict:
    """The PLATFORM_DEPENDENT sites not owed where the row runs in directory, each with why"""
    return {site: why for site, (holds, why) in PLATFORM_DEPENDENT.items() if not holds(directory)}
