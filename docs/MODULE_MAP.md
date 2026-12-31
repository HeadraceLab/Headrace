# The module map of `src/headrace`: where to look

This file is generated from the tree of the commit that holds it, by the maintainers, at each merge into main. Do not edit it by hand: change the code, and the map follows at the next merge. It describes the package and holds nothing: no test reads it. 432 modules, 121213 lines.

## 1. How to read it

- **Its own words**: the first paragraph of a module's docstring, cut at 170 characters; where that paragraph is shorter than 60 characters, the first sentence of the next one follows it. Where the words say "split out of" or "moved", the module is a part of another; section 5 names the module it came out of where the source shows the link (section 4 gives the rule).
- **in** and **out**: how many other modules of the package (its `__init__.py` files aside) import it, and how many it imports. Two counts are given as `module level / anywhere`: the second also counts imports written inside functions, which the first does not show.
- **hub**: a module that stands as a hub in section 4 (it imports names of another module only to pass them on, the import line carrying `noqa` and `F401`, or it has a class whose base is an underscore-named class defined in another module), or one that imports ten or more modules anywhere. **leaf**: imports two or fewer modules anywhere and is imported by three or more anywhere.
- **To find the file for a thing**: look for the thing's word among the families of section 3; read the family's own words; if the module you land in stands in section 4, its row lists the parts read from the source; if it is a part, section 5 names the module it came out of.
- **To see what a change reaches**: the module's `in` (section 7), and section 6 for the modules most of the package stands on.

## 2. The layers (each file belongs to the first layer of the rules file whose pattern matches it)

| Layer | Modules | Lines |
|---|---:|---:|
| `cli` | 39 | 9375 |
| `mcp` | 27 | 6668 |
| `api` | 12 | 3467 |
| `foundation` | 42 | 13403 |
| `check_base` | 12 | 2978 |
| `checks` | 44 | 14550 |
| `engine` | 115 | 28965 |
| `scan` | 45 | 13167 |
| `languages` | 96 | 28640 |

## 3. The families: modules whose names begin alike, with each one's own words

A family is a directory, or the top-level modules that share their first word (and, where five or more share their first two words, those two). A name says where a thing was put, not always what it is: read the words.

### `config` (61 modules, 13153 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `config` | 476 | engine | hub | Config - configuration management: Reads and manages the rules file: when there is none, the built-in default configuration is used, with default rules chosen accordin... |
| `config_class_methods` | 170 | engine | - | Config class methods - the limit of methods per class in effect for a file (the design of 2026-12-04, rules S1, S4 and S5; the lead's rulings L10 and B of 2026-12-04):... |
| `config_deprecated` | 72 | engine | leaf | Config deprecated - the deprecation entries of the table of keys (the lead's ruling on the designer's answers 41 and 32 of 2026-11-27; in the manner of core_result_fie... |
| `config_deviations` | 313 | engine | hub | Config deviations - every key whose value in effect differs from its default, with its value and its source: the list enforcement_status gives under deviations (the le... |
| `config_enforcement` | 582 | engine | hub | Config enforcement - the enforcement section of the rules: where it is read from, its rules, and the go-ahead threshold |
| `config_enforcement_keys` | 230 | engine | - | Config enforcement keys - a rule of the enforcement layer and the safe_write section, read key by key from the table of keys (config_keys; brief cfg of 2026-11-23, ite... |
| `config_exemptions` | 144 | engine | - | Config exemptions - the entries of the top-level exemptions of the rules file, and which checks they exempt a file from |
| `config_fallback` | 115 | engine | hub | Config fallback - what RuleUI shows and starts from where no rules file exists: the rules in effect for the project, found as a check without a rules file finds them (... |
| `config_family` | 824 | engine | hub | Config family - the rules of each language family in the shared rules file (languages), and the effective rules of a language (step D1 of rules per language, CONFIG se... |
| `config_family_files` | 166 | engine | - | Config family files - the family files beside the shared rules file, read into the family rules (step D2 of rules per language, rulings F2 to F4 and M7; the designer's... |
| `config_family_levels` | 144 | engine | - | Config family levels - the level a message of family rules names (the designer's second reply, G8; third reply, D2 point 5 and D3 point 13; R3-12 with the lead's readi... |
| `config_files` | 205 | engine | - | Config files - the set of rules files a configuration reads: the shared file and the family files beside it (step D2 of rules per language, ruling F1; design 0.3, sect... |
| `config_form` | 47 | check_base | leaf | Config form - the shape of the form {append: [...]} of a list of the rules files (the designer's answer 4.2 and his Q1 of 2026-12-01; config_lists says where a list ta... |
| `config_infer` | 877 | engine | hub | Config infer - rule inference: layers from the directory names of a project, naming styles from its names, and the rules file generate_rules writes; and the project la... |
| `config_infer_families` | 276 | engine | hub | Config infer families - the rules generate_rules and headrace init write per language family in a project of several families (step D3 of rules per language; design 0.... |
| `config_infer_sentences` | 97 | engine | - | Config infer sentences - the sentences headrace init and generate_rules write about the layers of the directory names when auto reads the import graph (the proposal ta... |
| `config_keys` | 776 | check_base | hub | Config keys - the one table of the keys of the rules file and of .headrace/enforcement.json (step D0 of rules per language; brief cfg of 2026-11-23) |
| `config_keys_instructions` | 85 | check_base | - | Config keys instructions - the column instructions of the table of keys (config_keys, which re-exports every name): whether the MCP instructions name a key, derived by... |
| `config_layers` | 184 | engine | - | Config layers - the loader of the layers section of a rules file (moved out of config_normalize, which calls it), with the allowances of a layer entry, allowed_depende... |
| `config_lint` | 522 | engine | hub | Config lint - the findings of rules check: the lint of the rules file and the enforcement layer configuration (lint_rules, rules_problems), shared by the command line ... |
| `config_lint_coverage` | 64 | engine | - | Config lint coverage - rules check's warnings on an item that leaves everything out (design K1, line C; the designer's answer 5 (a) of 2026-12-19: "`**` and `*` may be... |
| `config_lint_detection` | 52 | engine | - | headrace rules check on scan.detect_by_files (the designer's answer 31 of 2026-11-27; design-nesting-and-detection-20261128.md section 2, "What the outputs show", with... |
| `config_lint_enforcement` | 59 | engine | - | Config lint enforcement - rules check on the keys of the enforcement layer configuration (brief cfg of 2026-11-23, items 4 and 5): an unknown key at every level of .he... |
| `config_lint_exemptions` | 36 | engine | - | Config lint exemptions - the rules check of the entries of exemptions (W19, ruling D2 of 2026-11-20) |
| `config_lint_families` | 333 | engine | hub | Config lint families - the view per family of headrace rules check (step D3 of rules per language; design 0.3.3, 2.1, 2.2 and section 6, row "rules check") |
| `config_lint_globs` | 82 | engine | leaf | Config lint globs - rules check on the globs of the rules file that name nothing in the project (the lead's ruling of 2026-12-01 18:35 on so-answers, class F/H): every... |
| `config_lint_languages` | 177 | engine | hub | Config lint languages - the rules check of the family rules of the rules file (languages; rulings L3a to L3c of step D1 of rules per language and RW3 of its rework) |
| `config_lint_layers` | 94 | engine | - | Config lint layers - rules check's lint of the layers section (moved out of cli_rules; config_lint calls it): each layer's pattern, and each allowance of allowed_depen... |
| `config_lint_nesting` | 41 | engine | - | Config lint nesting - rules check's warning on a level of nesting that nothing uses (the designer's answer 24; design design-nesting-and-detection section 1, the case ... |
| `config_lint_overrides` | 102 | engine | - | Config lint overrides - the findings of rules check on the per-path lists (the designer's answer 41; design-rules-forms section 2, rulings D4 and D5): the top-level ov... |
| `config_lint_problems` | 103 | engine | - | Config lint problems - the file of each finding of rules check (the designer's answer 11 of 2026-11-27; the lead's rulings of 2026-11-28); config_lint.rules_problems g... |
| `config_lint_schema_copies` | 39 | engine | - | Config lint schema copies - rules check's info on a copy of a schema in the project's .headrace/ (headrace init --schema writes them) that differs from the schema of t... |
| `config_lint_scope` | 86 | engine | - | headrace rules check on the items of scope. Split out of cli_rules (then at its size limit; with it now in config_lint) when scope took `!` entries (the designer's ans... |
| `config_lint_second_opinion` | 76 | engine | - | headrace rules check on the second opinion (the design of 2026-11-28, sections 1.5 and D3.6): one line that names the command of the rules and says whether the host ha... |
| `config_lists` | 150 | engine | - | Config lists - the list modes of family rules (design 0.3, section 2.3; the column list_mode of config_keys) |
| `config_loaded_files` | 351 | engine | hub | Config loaded files - the files Headrace loads as settings, and the one function that says what state such a file is in (stream three-files; the designer's answers 1.3... |
| `config_naming` | 36 | engine | - | Config naming - the style keys of a naming section as the loader reads them (AZL-21; brief cfg of 2026-11-23, item 8) |
| `config_normalize` | 532 | engine | hub | Config normalize - the type validation of each section of a rules file |
| `config_not_read` | 380 | engine | - | Config not read - the notes of the rules' settings that the loader does not read as written, recorded where the loader meets them and said in every result (the designe... |
| `config_override_bases` | 122 | engine | - | Config override bases - naming.override_bases, the base classes whose subclasses override methods named by the base (design A9 of 2026-11-13): the normalization of the... |
| `config_overrides` | 225 | engine | hub | Config overrides - the top-level overrides list (the designer's answer 41 of 2026-11-27; design-rules-forms section 2, rulings D4 to D7) |
| `config_own_keys` | 42 | check_base | leaf | Config own keys - the one answer to "is this key of the rules unknown?": a key the table of keys (config_keys) does not name at its level, unless it is the project's o... |
| `config_path_rules` | 158 | engine | hub | Config path rules - the rules of one file (rules_for_path): the one composition of the four levels, the built-in values of its language, the shared rules as far as the... |
| `config_proposal_cover` | 135 | engine | - | Config proposal cover - from a set of marked files to the short list of globs a path proposal writes (the cover rule, design-init-proposals.md, section 3, the cover ru... |
| `config_proposal_globs` | 55 | engine | - | Config proposal globs - the forms init's path proposals name marked files with (design-init-proposals.md, section 3, step 1 of the cover rule; the refresh's wiring lis... |
| `config_proposal_marks` | 183 | engine | - | Config proposal marks - the marks init's path proposals name files by, in one place (generated code has no proposal: the designer's answer 4.3 of reply 10) (design-ini... |
| `config_proposal_names` | 306 | engine | hub | Config proposal names - the test-file names proposal of headrace init and generate_rules (design-init-proposals.md, the model and its section on several families, H11 ... |
| `config_proposals` | 368 | engine | hub | Config proposals - the frame and the registry of what headrace init and generate_rules propose from the project (design-init-proposals.md, section 3, the model; its re... |
| `config_python_start` | 200 | engine | - | Config python start - what the rules file states of where a Python import loads its file from: `import_roots`, the directories from which Python starts, for the whole ... |
| `config_r` | 186 | check_base | - | Config r - the r section of a rules file (design section 10): the R-specific checks, the side-effect rule and the template requirements, off by default and switched on... |
| `config_reach` | 88 | engine | - | Config reach - the reach of the shared rules file: the language whose family the shared keys of reach primary follow (the designer's answer of 2026-11-28, item 7), rea... |
| `config_renamed` | 114 | engine | leaf | Config renamed - the old names of a renamed section read for one tag (the designer's answer 32; reading Q32 of 2026-11-28): test_coverage, the section, each key in it,... |
| `config_schema` | 265 | engine | - | Config schema - a JSON Schema (draft 2020-12) of the rules file, of each family file and of .headrace/enforcement.json, generated from the rows of the table of keys al... |
| `config_schema_kinds` | 353 | engine | hub | Config schema kinds - the one table from a kind of value of the table of keys (config_keys.KINDS) to the JSON Schema (draft 2020-12) of a value of that kind, as the lo... |
| `config_scope` | 253 | engine | - | The top-level scope of the rules file: how it is read, and the sentence the MCP instructions give of it. Split out of config_normalize (then at its size limit) when sc... |
| `config_second_opinion` | 178 | engine | leaf | The section second_opinion of the shared rules file (the designer's answer 40 of 2026-11-27; the design of 2026-11-28, section 1.2): how it is read. |
| `config_size` | 253 | engine | hub | Config size - the normalizing of size.overrides (CONFIG section 4), called by config_normalize's _normalize_size |
| `config_size_block` | 287 | engine | - | Config size block - the size limits headrace init writes into the project's rules, by language family (design D of the defragmentation, 2026-12-14: the designer's prin... |
| `config_sources` | 117 | engine | leaf | Config sources - where the value of a key is set, in one function (the designer's answer 2; design-finding-source section 1, the lead's rulings S1, S4 and S8) |
| `config_unread_directories` | 127 | engine | - | Config unread directories - the hidden directories at the project root, other than the one the rules are read from, that hold a file that looks like this tool's rules ... |
| `config_version` | 40 | engine | - | Config version - the version key of the rules file: the integer version of the file's format, a key of the shared rules file only (the designer's consolidated reply of... |

### `core` (46 modules, 12597 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `core` | 742 | engine | hub | Core - core checking logic: Holds the main checking methods and data classes: runs the checkers, computes the risk score, and builds the summary. |
| `core_analysis_mode` | 95 | engine | - | The analysis mode of a file (step 5b of the design of the result of a check, section 4.7; the designer's Part B 10): how the check read the file, a field of the result... |
| `core_baseline` | 313 | engine | hub | The baseline part of the core checker (a mixin of CoreChecker): the baseline in effect, read from the working tree at every check (its file's identity is compared, and... |
| `core_class_methods` | 123 | engine | hub | Core class methods - the count of a class-like type's methods against the limit in effect for its family, and the notes of what the reader could not read, for the lang... |
| `core_cycles` | 1087 | engine | hub | Core cycles - the dependency_cycle step of the check of a source (a mixin of CoreChecker): a cycle between files that writing the code would newly close |
| `core_directory` | 388 | engine | hub | Core directory - the directory result of headrace check \<dir>, built below both front ends |
| `core_directory_counts` | 157 | engine | - | Core directory counts - the counted summaries of headrace check \<dir> beside those of core_directory_summary |
| `core_directory_listing` | 105 | engine | - | Core directory listing - the files the directory mode of check and report checks under a directory, and the files pre-commit checks among those Git lists |
| `core_directory_summary` | 264 | engine | hub | Core directory summary - what the summary of headrace check \<dir> holds beside the results of the files, in report's words |
| `core_families` | 235 | engine | hub | The language-family part of the core checker (a mixin of CoreChecker): the dependency checker of a family, the signature of its files on disk that decides when its ind... |
| `core_findings` | 356 | engine | - | Core findings - the kinds of findings (stage S2 of the structure plan): one row per `type` a violation carries, and everything the program says or computes per kind de... |
| `core_findings_facts` | 47 | engine | - | Core findings facts - what the documents and the program's own texts do not say of a kind of finding today (the gaps stage S0 of the structure plan found for the kinds... |
| `core_findings_texts` | 321 | engine | - | Core findings texts - what explain_violation says of each kind of finding (the table of kinds, core_findings): its description and its common fixes, in the order expla... |
| `core_function_shapes` | 397 | engine | hub | Function shapes - whether a JavaScript/TypeScript, Swift or C# file holds a shape of function the function length check does not measure (language_checks.UNMEASURED_SH... |
| `core_language_matrix` | 188 | engine | - | Core language matrix - the language-by-check matrix with the engine of every cell, as docs/LANGUAGES.md shows it (the designer's reply 12, Q3 item 6) |
| `core_language_notes` | 229 | engine | - | Language notes - the skipped_checks notes a file's language decides (ruling Q10 of the designer's reply of 2026-11-24) |
| `core_languages` | 263 | engine | hub | Core languages - the checkers of each language family, built from the effective rules of the language (a mixin of CoreChecker; step D1 of rules per language, rulings M... |
| `core_naming` | 89 | engine | - | The naming part of the core checker (a mixin of CoreChecker): the path of a check_naming call read as a language name (Q6 ruling 2 of 2026-11-25: never refused, the ex... |
| `core_not_checked` | 257 | engine | - | Core not checked - the counts and the verdict words of the files no check ran for, shared by check \<dir>, report and pre-commit (rework RV of 2026-11-13, rulings RV2 t... |
| `core_person_outputs` | 365 | engine | - | The outputs a person reads, once (the sixth table; the designer's Q13, step 7 of the design of the result of a check): which field of the result each output shows, the... |
| `core_report` | 357 | engine | hub | The report part of the core checker (a mixin of CoreChecker): refactoring suggestions, the import edges of a file, file cycles (and the HTML report's list of them), th... |
| `core_result_facts` | 95 | engine | - | The facts of the result table (core_result_fields): what each entry point leaves out of the result, or gives with another value, today. These are the gaps stage S0 of ... |
| `core_result_fields` | 475 | engine | leaf | The result of a check, once (stage S1 of the structure plan): a row per field of the result and a row per entry point that returns one, with what each entry point leav... |
| `core_result_json` | 673 | engine | - | The one serialiser of a check result (stage S1 of the structure plan): answer(layout, source, ...) builds the dictionary of an entry point's answer by its layout (core... |
| `core_result_kinds` | 52 | engine | - | The kinds of the values of a check result (the design of the tools' result schemas, lacks 1 and 2): one closed table from a kind, the type a row of core_result_fields ... |
| `core_result_layouts` | 467 | engine | leaf | The layout of each structured answer that carries a check result (stage S1 of the structure plan): its keys in their order, each a slot of the serialiser (core_result_... |
| `core_result_schema` | 147 | engine | - | The schema of the result of an MCP tool that checks, generated from the result table and nothing else (the design of the tools' result schemas, part 2): the rows (core... |
| `core_result_written` | 57 | engine | - | Core result written - the answer of a write that took place when the pre-write check found findings of the kinds no check of the file on disk alone makes, as a rule (c... |
| `core_road` | 26 | engine | - | Core road - the one opening of every road (line R-C; the lead's ruling A of 2026-12-18, condition 2) |
| `core_rules_file` | 278 | engine | hub | Core rules file - the finding of a rules file that exists and cannot be loaded (the designer's answer 1.3 B of 2026-11-29): while the rules file (.headrace/rules.yaml,... |
| `core_scope` | 413 | engine | hub | The scope part of the core checker (a mixin of CoreChecker): which files a check covers, the files it leaves out (outside the scope, ignored, gitignored or exempt), an... |
| `core_score` | 164 | engine | - | Core score - the points of a check result and its verdict: the weights, the risk score, the verdict, its reason and the counts per severity |
| `core_second_opinion` | 538 | engine | hub | Core second opinion - the second opinion of a project in the result of a check (the designer's answer 40 of 2026-11-27; the design of 2026-11-28, sections 1 to 3) |
| `core_second_opinion_answer` | 163 | engine | - | Core second opinion answer - the request Headrace gives the program of a second opinion and the answer it takes (the design of 2026-11-28, sections 2.1 and 2.2) |
| `core_second_opinion_closed` | 538 | engine | - | Core second opinion closed - what the second opinion closes to the agent's writes, and what rules check says of what its command could run (the designer's answer Q5 of... |
| `core_second_opinion_exports` | 59 | engine | - | Core second opinion exports - the second opinion's closed paths asked by the API's exporters that hold no Headrace instance (RuleUI.export_config, TeamCollaboration.ex... |
| `core_second_opinion_host` | 454 | engine | - | Core second opinion host - what the host says of a second opinion (the designer's answer 40 of 2026-11-27; the design of 2026-11-28, sections 1.4 and 2.3): whether ext... |
| `core_second_opinion_lines` | 163 | engine | - | Core second opinion lines - what rules check says of what the second opinion's command could run (the designer's answer Q5 of 2026-11-30 and the lead's rulings on its ... |
| `core_second_opinion_reasons` | 86 | engine | leaf | Core second opinion reasons - the words Headrace writes when a second opinion gives no answer (core_second_opinion; moved out of it with no change of behaviour by stre... |
| `core_second_opinion_run` | 246 | engine | hub | Core second opinion run - one run of the program a second opinion names (the design of 2026-11-28, sections 2.1 and 2.3): one process per file, started from the argume... |
| `core_second_opinion_run_tree` | 185 | engine | - | Core second opinion run tree - the process tree of a second opinion's program on Windows (the designer's Part 3 of reply 12, 2026-12-01): at a limit the program ends w... |
| `core_shapes_python` | 63 | engine | - | Python shapes - the kinds of Python function the function length check does not measure that a source holds (queue row KN-1; language_checks.UNMEASURED_SHAPES): a lamb... |
| `core_shapes_swift` | 135 | engine | hub | Swift shapes - whether a Swift source holds a shape of function the function length check does not measure (moved out of core_function_shapes, whose module docstring d... |
| `core_skips` | 443 | engine | hub | The skipped-check part of the core checker (a mixin of CoreChecker): the notes of the checks that did not run on a file and why, and the measuring, content and size st... |
| `core_stated_cycles` | 81 | engine | - | Core stated cycles - the entries of `import_roots` and `installed_names` that took an import of a cycle which a change would close without them (ledger row C07-5; the ... |
| `core_unclosed` | 218 | engine | hub | The skipped-check notes of code whose brackets or quoting do not close (queue row AZL-31): in a language read without a parser, each check that runs for the file and r... |

### `checkers/` (37 modules, 11419 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `checkers/base` | 513 | check_base | hub | (no docstring) |
| `checkers/coverage` | 495 | checks | hub | (no docstring) |
| `checkers/coverage_languages` | 363 | checks | hub | Test-file checks per language - the project models the test-file check reads for Rust, PHP, C#, Swift and C++ |
| `checkers/coverage_owner` | 60 | checks | - | Coverage owner - which source file a test file belongs to, under test_presence.patterns (the designer's reply 12, Q2; the lead's ruling of 2026-12-01): a test file tha... |
| `checkers/coverage_r` | 91 | checks | hub | Test files for R - the rules of the R test-file check (coverage_languages._CoverageLanguages._r_check) that read a file's content and its package's test directories (d... |
| `checkers/coverage_rules` | 405 | checks | hub | Test-file rules - the file-name tables and the rules that decide which source files need a test file |
| `checkers/coverage_walk` | 80 | checks | - | The pieces of the test file index walk of checkers/coverage.py (TestCoverageChecker._build_index): the files of a directory by .gitignore, PHP, the path rules of C#, S... |
| `checkers/dependency` | 453 | checks | hub | (no docstring) |
| `checkers/dependency_classify` | 642 | checks | - | The import classification of the dependency checker (a mixin of DependencyChecker): the resolution context of a project (dependency_context), and whether an import is ... |
| `checkers/dependency_context` | 120 | checks | - | The import resolution context of one project map for the dependency checker (dependency_classify; moved out of it with no change of behaviour by stream size-headroom, ... |
| `checkers/dependency_languages` | 365 | checks | hub | The per-language checks of the dependency checker (a mixin of DependencyChecker): the imports of a Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++ or R file... |
| `checkers/dependency_packages` | 277 | checks | - | The package rules of the dependency checker (a mixin of DependencyChecker): the layer and forbidden package an import names, and the violations of the forbidden packag... |
| `checkers/duplication` | 501 | checks | hub | (no docstring) |
| `checkers/duplication_content` | 286 | checks | hub | The duplicate body check of the duplicate checker (a mixin of DuplicationChecker): which functions take part, the test code a file holds, the index of the recorded bod... |
| `checkers/duplication_families` | 488 | checks | hub | The per-family checks of the duplicate checker (a mixin of DuplicationChecker): the JVM, Rust, PHP, C#, Swift, C++ and R name checks and the indexes they read. |
| `checkers/duplication_keys` | 355 | checks | - | The comparison keys of the duplicate checker: the keys of PHP, C# and C++ names, the C++ and Swift entries of the family tables, whether two Swift conditional-compilat... |
| `checkers/duplication_tables` | 317 | checks | hub | The family tables of the duplicate checker (a mixin of DuplicationChecker): the names each file of the scan declares, by family, that the name checks compare, and the ... |
| `checkers/family_test_rules` | 103 | check_base | leaf | The rules by which a directory or a Java, Kotlin, Rust or R file counts as a test (base.is_test_path applies them; moved out of base with no change of behaviour by str... |
| `checkers/js_source` | 159 | check_base | leaf | JS/TS declarations found with regular expressions on masked code: masking of comments and strings, and the function, class and constant declarations with their lines. ... |
| `checkers/layer_pair` | 64 | checks | leaf | The finding of a layer rule with the pair of layers it is about (wish W8, ruling B1): the summary of a directory check counts the layer findings per pair from it, and ... |
| `checkers/naming` | 372 | checks | hub | (no docstring) |
| `checkers/naming_languages` | 518 | checks | hub | Naming rules per language - the naming styles and the checks of the regex-parsed languages |
| `checkers/naming_overrides` | 80 | checks | - | Naming overrides - the Python methods whose names a listed base class fixes (naming.override_bases, design A9 of 2026-11-13) |
| `checkers/naming_r` | 290 | checks | - | Naming rules for R - the mixin of NamingChecker (checkers/naming) that checks the names of R files |
| `checkers/nesting` | 62 | check_base | - | The nesting depth of a Python function (the measure behind size.max_nesting; the grammars' measure is ts_nesting, R's the own reader's): the greatest number of the con... |
| `checkers/package_names` | 388 | checks | - | The names a Python package's __init__.py gives, for the layer of `from pkg import name` (the dependency checker's _classify_choices, step c): the names it binds at mod... |
| `checkers/path_globs` | 416 | check_base | leaf | Project-relative paths and the path globs of the rules file: normalizing paths, matching layer patterns, scopes and ignore patterns. Split out of checkers/base.py, whi... |
| `checkers/patterns` | 245 | checks | hub | Forbidden patterns - dangerous calls and the project's own patterns |
| `checkers/project_tests` | 95 | checks | - | Test files - the one predicate of a test file by its path and by the project's own test locations (the lead's ruling L7 of 2026-11-29 on the refresh of init's proposals) |
| `checkers/python_source` | 144 | check_base | hub | The reasons and remedies of a Python parse_error: the advice for each kind of reason and how a reason is classified. Split out of checkers/base.py, which re-exports ev... |
| `checkers/r_globals` | 293 | checks | - | R globals - check (b) of design section 9: the implicit globals of an R script (r.implicit_globals) |
| `checkers/r_structure` | 466 | checks | hub | R structure - the R-specific checks of design section 9, read from the normalized r section of the rules (config_r.r_settings; without a section nothing is checked and... |
| `checkers/r_targets` | 97 | checks | - | R targets file - the _targets.R rule of design section 9(a) (r.targets_file), split out of checkers/r_structure |
| `checkers/regex_probe` | 903 | checks | - | The custom regexes of forbidden_patterns: their one admission (admit_custom_patterns, called by the rules loader and by ForbiddenPatternChecker given its section direc... |
| `checkers/size` | 445 | check_base | - | (no docstring) |
| `checkers/stated_imports` | 256 | checks | - | Stated imports - the line of an entry of `import_roots` or `installed_names` that took a Python import away from the answer it has without the entry (ledger row C07-5;... |
| `checkers/unused_imports` | 212 | checks | - | Unused imports - names a Python module imports and never references |

### `cli` (35 modules, 8673 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `cli` | 491 | cli | hub | CLI - command-line interface: Provides the headrace command-line tool with these subcommands: - check: check a project or a file - pre-commit: pre-commit check - repor... |
| `cli_base` | 155 | cli | - | CLI base - `headrace check [<path>] --base <ref>`: the files that differ from a git revision (cli_git.changed_since), as the selection of check \<dir> narrows them, and... |
| `cli_baseline` | 528 | cli | hub | CLI baseline - headrace baseline: write the project's known findings to .headrace/baseline.json (design ruling 9) |
| `cli_baseline_moves` | 230 | cli | - | CLI baseline moves - the entries of a path that no longer exists moved to the path the file has now, before headrace baseline --update or --force pairs anything (desig... |
| `cli_baseline_neighbours` | 96 | cli | - | CLI baseline neighbours - rule 2.3 of the design of the identities: an entry is fixed only when everything its finding depends on was read |
| `cli_check_counts` | 30 | cli | hub | CLI check counts - the line of the layer-rule violations per pair of layers (wish W8, rulings B1-B3) that the text and the Markdown output of headrace check \<dir> add,... |
| `cli_check_output` | 397 | cli | hub | CLI check output - the output of check for one file or a directory: text, JSON and Markdown, with the helpers the reports share |
| `cli_check_summary` | 127 | cli | hub | CLI check summary - the lines the text and the Markdown output of headrace check \<dir> add beside the results of the files, written from the directory's summary, and p... |
| `cli_commands` | 521 | cli | hub | CLI Commands - the command-line command implementations: Split out of cli.py: check (check a project or a file), pre-commit (pre-commit check), report (generate a repo... |
| `cli_cycles` | 760 | cli | hub | CLI cycles - the dependency_cycle finding of a commit (pre-commit, staged or not, and the pre-commit hook: base HEAD) and of the changes since a revision (check --base... |
| `cli_git` | 382 | cli | hub | CLI git - how the command line calls git: run_git, a thin name over the one runner (git_runs), and what pre-commit and check --base ask of it (the repository root, the... |
| `cli_git_revision` | 276 | cli | - | CLI git revision - what the commit-time cycle check (cli_cycles) asks of git: the base commit of pre-commit, the differences between a revision and the index or the wo... |
| `cli_graph` | 86 | cli | - | CLI graph - headrace graph validate \<file>: whether the file is graph.json format 1 (graph_validate), for a program that writes graph.json for Headrace to read |
| `cli_init` | 554 | cli | hub | CLI init - create the rules file and the enforcement layer configuration (headrace init, headrace init --template) |
| `cli_init_families` | 400 | cli | hub | CLI init families - what headrace init writes per language family in a project of several (step D3 of rules per language; design 0.3.3, section 6, row "init and genera... |
| `cli_init_header` | 94 | cli | - | CLI init header - the header headrace init writes into .headrace/rules.yaml: one row per top-level key of the table of keys (config_keys), in the table's order (brief ... |
| `cli_init_notes` | 159 | cli | hub | CLI init notes - the notes headrace init prints around the framework layout templates (design A10, ruling 13 and P3), for the pairs and circles of layers proposed from... |
| `cli_init_parser` | 27 | cli | - | CLI init parser - the arguments of headrace init (moved out of cli.py, which was then at its size limit, for --no-proposals: the refresh of the design of init's propos... |
| `cli_init_proposals` | 219 | cli | - | CLI init proposals - what headrace init writes and prints for the path proposals of config_proposals (the refresh of the design of init's proposals, 2026-11-29, sectio... |
| `cli_init_schema` | 53 | cli | - | CLI init schema - headrace init --schema: the copies of the schemas of the rules files it writes, in .headrace/ beside them, and the editor's comment naming its copy a... |
| `cli_not_checked` | 22 | cli | hub, leaf | CLI not checked - the closing line of a pre-commit check that passes (ruling RV4), with the counts and the verdict words of the files no check ran for, which moved to ... |
| `cli_options` | 42 | cli | - | CLI options - the options several commands of the command line share: --plain and --no-plain, given to the program and to every command (cli_plain), and --external-com... |
| `cli_output_file` | 201 | cli | - | CLI output file - the file a command's --output names (report, visualize): written, or refused with one line that says why; a directory on its way whose contents canno... |
| `cli_pipe_closed` | 102 | cli | - | CLI pipe closed - telling that the reader of a command's standard output has closed it early, apart from any other broken pipe, and quieting the stream so that nothing... |
| `cli_plain` | 116 | cli | hub, leaf | CLI plain - the plain text mode of the command line (G-27): the one table of the symbols the text outputs print and the ASCII form of each, and the streams of a comman... |
| `cli_r_findings` | 42 | cli | hub | CLI R findings - the write-time artifact rule the pre-commit hook applies to the staged paths that are no source files (check_other_staged_paths; decisions Addendum 17... |
| `cli_report` | 488 | cli | hub | CLI report - the output of check and the reports of report: text, JSON, Markdown and HTML, with the wording they share |
| `cli_report_languages` | 74 | cli | hub | CLI report languages - what the reports and the output of check say about several project languages: the Languages line (the languages whose files are checked, the pri... |
| `cli_rules` | 98 | cli | hub | CLI rules - rules check (print the findings of the lint of the rules file and the enforcement layer configuration) and trend; the lint lives in config_lint.py and init... |
| `cli_rules_families` | 6 | cli | hub | CLI rules families - the name a test reads here: the fallback line of rules check, which config_lint_families (where the lint of the families moved, the engine layer) ... |
| `cli_rules_fold` | 146 | cli | - | CLI rules fold - the outputs for a person of a directory result while a file of the rules cannot be loaded (the lead's ruling on milestone 9 of stream rules-unloadable... |
| `cli_rules_schema` | 68 | cli | - | CLI rules schema - the parser of headrace rules (check, schema) and headrace rules schema, which prints the JSON Schema of the rules file, of a family file or of .head... |
| `cli_sarif` | 119 | cli | - | CLI SARIF - `headrace check --format sarif`: the result of a check as one SARIF 2.1.0 log, the format code hosts read |
| `cli_side_objects` | 291 | cli | - | CLI side objects - git's objects and the index's listing, read for the view of a side of git; nothing is written |
| `cli_side_view` | 1273 | cli | - | CLI side view - the view of a side of git (a revision, or the index): the four questions answered from git's objects |

### `cpp` (17 modules, 4210 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `cpp_commands` | 216 | languages | - | The compile commands of the C++ project model (cpp_projects.py): a command line split by the POSIX or the Windows rules (split_command), and the include directories an... |
| `cpp_cycles` | 199 | languages | - | The include cycles of the C++ project model (cpp_projects.py): the file pairs whose includes are exclusive by their #if gates (R20) and the cycles that remain without ... |
| `cpp_declarators` | 147 | languages | leaf | Declarator helpers of the C++ recognizer (cpp_symbols.py) that read the token list without the walk: qualified names, constant declarators, glued tokens, template brac... |
| `cpp_files` | 265 | languages | - | What the C++ recognizer (cpp_symbols.py) decides from a file's path and text alone: test code (design 2.7), the functions and types that take part in duplicates (desig... |
| `cpp_gates` | 215 | languages | leaf | The #if gates of the C++ recognizer (cpp_symbols.py): conditions in their normal form, and whether two gate lists can never hold in one build (cpp_gates_exclusive, des... |
| `cpp_index` | 436 | languages | - | The include resolution of the C++ project model (cpp_projects.py): includes as the scan records them (parse_include), the C and C++ standard headers, and CppProjectInd... |
| `cpp_measure` | 186 | languages | - | What the C++ recognizer (cpp_symbols.py) gives tree-sitter: the functions it measures (design 2.10, R38), the names of function-like macros, and the pre-parse rewrite ... |
| `cpp_projects` | 428 | languages | hub | C++ projects - the project model of a project's C++ files and the index the checks resolve #include lines through |
| `cpp_records` | 113 | languages | leaf | The records of the C++ recognizer (cpp_symbols.py): the types, functions, constants, includes and directives it returns, the gate type they carry, and the token its wa... |
| `cpp_symbols` | 277 | languages | hub | C++ symbols - the regex recognizer of C++ types, functions, constants, macros, includes and namespaces |
| `cpp_walk` | 88 | languages | hub | The declaration walker of the C++ recognizer (cpp_symbols.py): one walk over the tokens of the masked source (_Walk.run), which records the types, functions, constants... |
| `cpp_walk_directives` | 297 | languages | hub | The preprocessor directives of the C++ declaration walk (cpp_walk.py): reading one directive from its span, and the part of the walk that meets them (_Directives): the... |
| `cpp_walk_functions` | 386 | languages | hub | Functions and variables in the C++ declaration walk (cpp_walk.py): a declaration from its first token after the specifiers to its name and parameter list, the function... |
| `cpp_walk_heads` | 281 | languages | hub | Statement heads in the C++ declaration walk (cpp_walk.py): the head of a statement at declaration level, from its access label or test head through its specifiers (_Pr... |
| `cpp_walk_scan` | 190 | languages | hub | Passing over code in the C++ declaration walk (cpp_walk.py): balanced brackets, template arguments and whole statements (_Scan), and the readers of an argument list (i... |
| `cpp_walk_state` | 143 | languages | - | The state of the C++ declaration walk (cpp_walk.py): the tokens of the masked source, the frames (a persistent linked stack), the records the walk makes, and _State, t... |
| `cpp_walk_types` | 343 | languages | hub | Namespaces, aliases and types in the C++ declaration walk (cpp_walk.py): what a namespace, using, typedef, class, struct, union or enum head records and which frame it... |

### `checkers/dangerous_calls/` (14 modules, 4973 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `checkers/dangerous_calls/common` | 237 | checks | leaf | What the dangerous-call families of the forbidden-pattern checker share: the one table of which program and flag run a shell command (shell_command), the shells and sh... |
| `checkers/dangerous_calls/cpp` | 265 | checks | hub | The dangerous C++ calls of the forbidden-pattern checker (checkers/patterns.py), found on the masked source: shell and process starts, dynamic loading, raw SQL, unboun... |
| `checkers/dangerous_calls/cpp_values` | 341 | checks | - | The argument, literal and format readers of the dangerous C++ calls (checkers/dangerous_calls/cpp.py): the arguments of a call, string literals and the formats they ho... |
| `checkers/dangerous_calls/csharp` | 390 | checks | hub | The dangerous C# calls of the forbidden-pattern checker (checkers/patterns.py), found on the masked source with the names each file's usings bind (global usings of its... |
| `checkers/dangerous_calls/csharp_values` | 156 | checks | - | The value readers of the dangerous C# calls (checkers/dangerous_calls/csharp.py): the program and arguments of a process start and whether they run a shell, whether an... |
| `checkers/dangerous_calls/go_jvm` | 252 | checks | - | The dangerous Go, Java and Kotlin calls of the forbidden-pattern checker (checkers/patterns.py), found on the masked source: exec.Command with a shell, the html/templa... |
| `checkers/dangerous_calls/js` | 151 | checks | - | The dangerous JS/TS calls of the forbidden-pattern checker (checkers/patterns.py), found on the masked source: eval and its relatives, definitions named eval, the chil... |
| `checkers/dangerous_calls/local_values` | 558 | checks | - | The one reader of what a local name holds where a dangerous call reads it (design K10, section 2, fact 2, Shape B): the declarations and assignments that give the name... |
| `checkers/dangerous_calls/php` | 213 | checks | - | The dangerous PHP calls of the forbidden-pattern checker (checkers/patterns.py), found case-insensitively on the masked source: calls of the global functions and the b... |
| `checkers/dangerous_calls/python` | 1219 | checks | - | The dangerous Python calls of the forbidden-pattern checker (checkers/patterns.py), found through the syntax tree: the calls and their suggestions, the names each scop... |
| `checkers/dangerous_calls/r` | 320 | checks | - | The dangerous R calls of the forbidden-pattern checker (checkers/patterns.py), read from the recognizer's records (r_symbols: the calls with their argument spans, the ... |
| `checkers/dangerous_calls/rust` | 289 | checks | - | The dangerous Rust calls of the forbidden-pattern checker (checkers/patterns.py), found on the masked source: the process Command types by each file's use declarations... |
| `checkers/dangerous_calls/swift` | 453 | checks | hub | The dangerous Swift calls of the forbidden-pattern checker (checkers/patterns.py), found on the masked source with the modules each file imports (re-exports included):... |
| `checkers/dangerous_calls/swift_values` | 129 | checks | - | The argument and literal readers of the dangerous Swift calls (checkers/dangerous_calls/swift.py): the arguments of a call with their labels, string literals and array... |

### `mcp` (14 modules, 3539 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `mcp_answer` | 159 | mcp | - | MCP answer - the keys the server adds to a tool's answer after the serialiser, and the one exit of a tool's answer |
| `mcp_closed_writes` | 39 | mcp | - | MCP closed writes - the second opinion's closed paths asked first by the server (the lead's invariant 3 on the review of 2026-11-30, M3, and on the second look's M1): ... |
| `mcp_deviations` | 215 | mcp | - | MCP instruction lines of the deviations (the designer's ruling Q9 of 2026-11-24: name the deviations, not the defaults). The 1,500 characters are for what an agent can... |
| `mcp_fitting` | 276 | mcp | - | The fitting of the MCP instructions to their budget (the designer's answer 2 of 2026-12-06, "D"): what is sent of the instructions when the whole text does not fit. No... |
| `mcp_input` | 379 | mcp | - | The input side of the MCP server (ruling A8.7 of 2026-11-13): in a roots session (HEADRACE_PROJECT unset, the client declared the roots capability) one reader thread r... |
| `mcp_notes` | 238 | mcp | - | MCP notes - the note of a rules file that cannot be loaded in the answers of the data tools (the designer's answer 1.3 B, the lead's Q2 of 2026-11-30): the tools that ... |
| `mcp_overrides` | 37 | mcp | - | MCP overrides - the line of the MCP instructions that lists the naming overrides (the designer's answer 41; design-rules-forms section 2, "What the outputs show"): aft... |
| `mcp_progress` | 89 | mcp | - | Progress notifications of the MCP server (design A8 of 2026-11-13, rulings 12-16). A tools/call whose params carry _meta.progressToken gets notifications/progress line... |
| `mcp_r_line` | 49 | mcp | - | The r section's line of the MCP instructions (decisions Addendum 11 and 15): each check the section turns on, its directories, entry points, artifacts and requirements... |
| `mcp_retry` | 211 | mcp | - | MCP retry - one rule for the three files Headrace loads as settings in an MCP session (the designer's answer Q2 of 2026-11-30): while a session holds no settings of a ... |
| `mcp_roots` | 542 | mcp | - | The project root of the MCP server (design A8 of 2026-11-13, option B). The root never comes from a tool argument or from anything else the model controls: it is HEADR... |
| `mcp_sections` | 756 | mcp | hub | MCP instruction lines of the rules sections after the core ones (mcp_server._instruction_lines): the switches of the dangerous calls and the unused imports, the check ... |
| `mcp_server` | 504 | mcp | hub | MCP server: exposes the Headrace checks as tools over the MCP protocol, and gives the instructions of the initialize result: a summary of the rules, at most INSTRUCTIO... |
| `mcp_switches` | 45 | mcp | - | MCP switches - the one reader of the server's on/off environment variables |

### `swift` (14 modules, 4829 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `swift_heads` | 355 | languages | - | Swift heads - how the parts of a declaration head read in the tokens of a masked Swift source: the attributes and modifiers before it, the name of a function or a type... |
| `swift_index` | 350 | languages | hub | Swift module index - SwiftModuleIndex, the Swift modules of a model as the checks read them: the module that owns each file, and through its mixins the modules each on... |
| `swift_index_links` | 478 | languages | leaf | Swift index links - the import directives as the scan entries record them (parse_import), the links a file makes to the types and functions it uses (SwiftLink), and th... |
| `swift_index_modules` | 299 | languages | - | Swift index modules - the part of the module index that answers questions about modules: their kinds and names, the modules each one depends on and re-exports (closed ... |
| `swift_manifest` | 461 | languages | - | Swift package manifests - a bounded, literal read of one Package.swift: the package name, its products and its targets with their kinds, paths, dependencies and source... |
| `swift_package_files` | 411 | languages | - | Swift package files - what the module model reads from the file system: the manifests of a package directory, the Xcode project files (read once per path, size and mti... |
| `swift_packages` | 487 | languages | hub | Swift packages - the module model of a project's Swift files and the module index the checks read |
| `swift_pbxproj` | 214 | languages | - | Xcode property lists - the literal reader of a project.pbxproj (the old-style property list Xcode writes): its tokens and the objects dictionary, with the tables the t... |
| `swift_records` | 139 | languages | leaf | Swift records - the records the Swift recognizer returns (types, functions, constants and enum cases, imports, and the generic parameter names of a file) and the table... |
| `swift_references` | 249 | languages | - | Swift references - the names and members a Swift file uses and declares, read from its masked source: the uses of identifiers with their qualifiers, the names a file d... |
| `swift_symbols` | 448 | languages | hub | Swift symbols - the regex recognizer for Swift declarations, enum cases, constants and imports |
| `swift_tokens` | 91 | languages | leaf | Swift tokens - the tokens of a masked Swift source and the pairs of its brackets, as the declaration walker reads them (swift_walk; swift_symbols' module docstring des... |
| `swift_walk` | 454 | languages | hub | Swift walk - the declaration walker of the Swift recognizer: one walk over the tokens of a masked source with a stack of frames (swift_symbols' module docstring descri... |
| `swift_xcode` | 393 | languages | hub | Xcode project files - a bounded, literal read of a project.pbxproj for the Swift module model |

### `rust` (13 modules, 3874 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `rust_ancestor_globs` | 430 | languages | - | What a glob use can bring into a Rust module, read name by name for the ancestor rule of file cycle detection (rust_ancestor_names): the scan entries' tables, the use ... |
| `rust_ancestor_names` | 122 | languages | - | The Rust rule of file cycle detection, read name by name (U1b, rule E1): a Rust file F's edge to the file T that holds one of its own ancestor modules counts for no fi... |
| `rust_attributes` | 214 | languages | - | Rust attributes - the attributes written before a Rust item, as the Rust walk (rust_walk) reads them |
| `rust_cfg` | 157 | languages | leaf | Rust cfg predicates - which #[cfg(...)] conditions exclude each other and which require a test build |
| `rust_crates` | 438 | languages | hub | Rust crates - the crate model of a project's Cargo.toml manifests, its module trees, and Rust import resolution |
| `rust_cycles` | 236 | scan | - | The Rust edges that count for no file cycle. A Rust file's edge to the file T that holds one of its own ancestor modules (RustModuleIndex.holds_ancestor) counts for no... |
| `rust_entries` | 108 | languages | leaf | Rust scan entries - what the module index reads from the scan entries of the .rs files |
| `rust_globs` | 382 | languages | leaf | Rust glob re-exports - where a path stops at a file only because the file holds a glob use, the file that defines the name (row F24) |
| `rust_lints` | 399 | languages | - | Rust crate paths and lints - the module path of each Rust file, its crate, and the lints allowed for it |
| `rust_module_index` | 501 | languages | hub | Rust module index - the module file each Rust path names, and the cfg gates of each module |
| `rust_symbols` | 182 | languages | hub | Rust symbols - the regex recognizer for Rust declarations, imports, modules and tests |
| `rust_syntax` | 257 | languages | - | Rust syntax helpers - the records of the Rust recognizer and the readers of one item's head |
| `rust_walk` | 448 | languages | hub | Rust walk - the item walker of the Rust recognizer (rust_symbols) |

### `tools/` (13 modules, 3129 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `tools/argument_kinds` | 290 | mcp | - | What a row of the table of tool arguments is made of (stage S3 of the structure plan): the kinds of argument, the unusable cases of each kind, the forms in which a cas... |
| `tools/argument_resolver` | 444 | mcp | hub | The one resolver of tool arguments (stage S3 of the structure plan), and the input schemas derived from the table (tools.argument_rows). |
| `tools/argument_rows` | 250 | mcp | - | The table of tool arguments (stage S3 of the structure plan): one row per argument of each MCP tool (ROWS) and one per tool (TOOLS). The input schemas are derived from... |
| `tools/base` | 240 | mcp | - | Base MCP Tool - the base class for MCP tools: Also holds two conventions the server applies to every tool: - validate_arguments: validates the arguments against the to... |
| `tools/check_tools` | 364 | mcp | hub | Check Tools - the checking tools |
| `tools/enforcement_tools` | 166 | mcp | hub | MCP tools for the enforcement layer: pre-write check, safe write, and viewing the enforcement layer's status and configuration. |
| `tools/explain_tools` | 120 | mcp | hub | Explain Tools - explains violations |
| `tools/project_tools` | 139 | mcp | hub | Project Tools - the verdict of the project, of a directory or of a file of it (check_project) |
| `tools/refactor_tools` | 94 | mcp | - | Refactor Tools - refactoring suggestions and rule generation |
| `tools/scan_tools` | 445 | mcp | hub | Scan Tools - project scanning and architecture analysis |
| `tools/sync_tools` | 197 | mcp | - | Sync Tools - data synchronization: MCP tools that export scan results to, and import them from, a node-link graph.json. |
| `tools/trend_tools` | 37 | mcp | - | Trend Tools - the size trend snapshots that full scans record |
| `tools/visualization_tools` | 343 | mcp | hub | Visualization Tools - Mermaid diagrams: Mermaid diagrams of dependencies and circular dependencies, drawn from either of two data sources: Headrace scan results or a g... |

### `ts` (13 modules, 3709 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `ts_class_report` | 117 | scan | - | The class walk's report of a file (the design of methods per class, W4): the class records of a JavaScript, TypeScript, Java, Kotlin, C#, Swift, PHP or C++ file by the... |
| `ts_class_walk` | 216 | scan | - | The class walk - one record per declaration of a type that can hold an implementation, read from the tree-sitter tree of a JavaScript, TypeScript, Java, Kotlin, C#, Sw... |
| `ts_cpp_names` | 111 | scan | - | How the tree walk of the tree-sitter parser names a C++ function (ts_visit; moved out of it with no change of behaviour by stream size-headroom, queue row SZ-1): the n... |
| `ts_directives` | 202 | scan | - | The second parse of a C# file with its preprocessor directive lines blanked (used by tree_sitter_parser.declared_function_report). |
| `ts_extract` | 327 | scan | - | The extraction methods of the tree-sitter parser (a mixin of TreeSitterParser): the functions, classes, imports and calls each language's nodes give, and the JS/TS fun... |
| `ts_kinds` | 342 | scan | - | Tree-sitter kinds - the kinds of function that function length does not measure, read from the syntax tree of the parse that measures a file (queue row KN-1; the lead'... |
| `ts_kinds_js` | 254 | scan | - | Tree-sitter kinds of JavaScript and TypeScript - the twelve kinds of function that function length does not measure, read from the syntax tree of the parse that measur... |
| `ts_languages` | 430 | scan | - | The language tables of the tree-sitter parser: the parse result records, the rules and node types of each grammar, the keys a function record keeps while the tree is w... |
| `ts_nesting` | 178 | scan | leaf | The nesting depth of a function, measured by the tree-sitter walk (the measure behind size.max_nesting): one table of node types per grammar and the chain rule. The de... |
| `ts_report` | 247 | scan | - | Matching the function records of a tree-sitter parse to the functions the regex rules declare (used by tree_sitter_parser.declared_function_report): the details of the... |
| `ts_visit` | 470 | scan | - | The tree walk of the tree-sitter parser (a mixin of TreeSitterParser): the visit of each node, the function records with their lengths and nesting, the local error rul... |
| `ts_worker` | 521 | scan | hub | The tree-sitter worker process: tree-sitter parsing under a time limit and a memory limit. |
| `ts_worker_io` | 294 | scan | hub | The settings and the pipe of the tree-sitter worker handle (a mixin of TreeSitterWorker): the limits read from the environment, the reasons a request fails, the worker... |

### `csharp` (9 modules, 2534 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `csharp_index` | 178 | languages | hub | C# project index - the project that owns each C# file, its test view, and the projects each project sees |
| `csharp_projects` | 482 | languages | hub | C# projects - the project index of the C# files: which project file owns each file, which projects are test projects, and which projects see each other |
| `csharp_records` | 99 | languages | - | C# records - the records the C# recognizer (csharp_symbols) returns |
| `csharp_references` | 83 | languages | - | C# references - the type names a C# file uses outside its declarations, and the line of each first use |
| `csharp_resolve` | 460 | languages | - | C# resolution - how the C# project index links each file's type names to the files that declare them |
| `csharp_suppressions` | 72 | languages | - | C# suppressions - the naming suppressions the C# walk (csharp_walk) attaches to each record |
| `csharp_symbols` | 197 | languages | hub | C# symbols - the regex recognizer for C# declarations, using directives and namespaces |
| `csharp_syntax` | 477 | languages | hub, leaf | C# syntax helpers - the tables of the C# recognizer and the readers of one statement's text |
| `csharp_walk` | 486 | languages | hub | C# walk - the statement walker of the C# recognizer (csharp_symbols) |

### `r` (9 modules, 3099 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `r_calls` | 391 | languages | - | The call records of the R recognizer (a mixin of r_reader._Reader): what a finished call gives - sources and the directory loaders (M2), packages, saves and loads (M1)... |
| `r_frames` | 366 | languages | - | The frames of the R recognizer's statement pass (mixins of r_reader._Reader): the brackets (_Brackets: calls, heads, arguments, the closing rules of ] and ]]) and the ... |
| `r_manifests` | 599 | languages | hub | R manifests - the bounded readers of DESCRIPTION, renv.lock, NAMESPACE and .Rbuildignore, and the package model |
| `r_names` | 298 | languages | leaf | R names - the bounded name lists the R checks ship (design section 11) |
| `r_packages` | 453 | languages | hub | R packages - the package model of a project's R manifests, and the resolution of its source() and pkg::name references |
| `r_reader` | 291 | languages | hub | The passes of the R recognizer (r_symbols): the token pass over the masked text, then one statement pass per range with an explicit bracket stack (frames), a function ... |
| `r_records` | 169 | languages | leaf | The records and tables of the R recognizer: the RSymbols records (the contract the scan entry, the family index and the R checks read; see r_symbols.r_symbols), the ca... |
| `r_resolve` | 363 | languages | - | The resolution of the R recognizer (a mixin of r_reader._Reader), after the statement pass: the kind of each top-level statement and the top-level assignments, the fre... |
| `r_symbols` | 169 | languages | hub | R symbols - the R recognizer: a token pass and a statement pass with an explicit bracket stack over the masked text (masking_r), per range (the whole script, or each R... |

### `scan_entries/` (8 modules, 802 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `scan_entries/cpp` | 95 | scan | - | The C++ part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a C++ file gives, and the C++ parse of a single file. |
| `scan_entries/csharp` | 70 | scan | - | The C# part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a C# file gives, and the C# parse of a single file. |
| `scan_entries/go` | 209 | scan | - | The Go part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a Go file gives, and the Go parse of a single file. |
| `scan_entries/jvm` | 69 | scan | - | The Java and Kotlin part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a Java and Kotlin file gives, and the Java and Kotlin par... |
| `scan_entries/php` | 68 | scan | - | The PHP part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a PHP file gives, and the PHP parse of a single file. |
| `scan_entries/r` | 83 | scan | - | The R part of the project scanner (a mixin of ProjectScanner): the symbols, imports, lengths and R fields an R file gives, from Headrace's own reader (r_symbols) with ... |
| `scan_entries/rust` | 139 | scan | - | The Rust part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a Rust file gives, and the Rust parse of a single file. |
| `scan_entries/swift` | 69 | scan | - | The Swift part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a Swift file gives, and the Swift parse of a single file. |

### `masking` (7 modules, 2323 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `masking_cpp` | 379 | languages | - | Masking of C++ preprocessor text - where a // comment ends (line continuations included), where a directive ends, where an #if 0 group ends, and whether a ' is a digit... |
| `masking_csharp` | 357 | languages | - | Masking of C# strings - where a C# string literal ends: regular, verbatim and raw strings, interpolated or not, with their holes, format clauses and nested strings fol... |
| `masking_jvm_php` | 505 | languages | - | Masking of Kotlin and PHP strings - where a Kotlin string literal ends, its templates ${...} followed, and where a PHP double-quoted string ends, its interpolations {$... |
| `masking_lexicon` | 446 | languages | leaf | Masking lexicon - the small lexical helpers the maskers and the regex recognizers share: the keyword fragment, the blanking that keeps offsets and line breaks, the end... |
| `masking_r` | 240 | languages | leaf | R masking - blanks the comments and the contents of the string literals of R code, keeping offsets and line breaks, and reads the R chunks of R Markdown and Quarto doc... |
| `masking_swift` | 296 | languages | - | Masking of Swift literals - where a Swift string, raw string or regex literal ends, with the holes \(...) of a string followed, and whether a / opens a bare regex lite... |
| `masking_translation` | 100 | languages | leaf | Masking translation - what a language translates before it forms any token: Java's Unicode escapes |

### `php` (7 modules, 1895 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `php_composer` | 399 | languages | - | Composer reader - PHP packages from composer.json files, and the file an import or include names |
| `php_guards` | 103 | languages | - | PHP guards - the function_exists guards of the helper idiom and the alternative-syntax ifs, as the PHP walk meets them |
| `php_packages` | 375 | languages | hub | PHP packages - the Composer package model of a project's composer.json manifests, and PHP import resolution |
| `php_symbols` | 137 | languages | hub | PHP symbols - the regex recognizer for PHP declarations, imports, includes and namespaces |
| `php_syntax` | 331 | languages | hub, leaf | PHP syntax helpers - the records of the PHP recognizer and the readers of one statement's text |
| `php_visibility` | 126 | languages | - | PHP visibility - which Composer packages a PHP file sees (a mixin of php_packages.PhpPackageIndex) |
| `php_walk` | 424 | languages | hub | PHP walk - the statement walker of the PHP recognizer (php_symbols) |

### `source` (7 modules, 1900 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `source_closure` | 214 | languages | - | Source closure - where the structure of code read without a parser does not close (queue row AZL-31) |
| `source_decoding` | 436 | languages | - | Source decoding - the one place where the bytes of a source file become text (line R-F, part D, finding C05a-1) |
| `source_extensions` | 93 | languages | - | Source extensions - the extensions of source files, for the count of the files a scan walks past (follow-up ruling S1): the extensions the languages of Headrace read, ... |
| `source_links` | 153 | foundation | leaf | Source links - the symbolic links the scan's walk does not enter, and the words that name them (queue row AZ14-2, the designer's entry 2 B of 2026-12-04: "a silence ne... |
| `source_masking` | 346 | languages | hub | Source masking - blanks out the comments and the contents of string and character literals of the languages parsed with regexes, keeping offsets and line breaks, plus ... |
| `source_walk` | 608 | foundation | hub | Source walk - directory exclusion rules and the walk that lists a project's files |
| `source_walk_r` | 50 | foundation | - | Source walk of R projects - the R manifests, and the output of the R toolchain that a walk skips |

### `js` (5 modules, 1614 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `js_aliases` | 494 | languages | - | JS aliases - the import aliases a JavaScript/TypeScript project declares in its tsconfig.json or jsconfig.json (paths and baseUrl) and in its package.json (imports), a... |
| `js_closure` | 146 | languages | - | JS/TS closure - where the quoting or the brackets of JavaScript/TypeScript code do not close (queue row AZL-31; read by source_closure) |
| `js_masking` | 374 | languages | leaf | JS/TS lexical masking: blanks out comments and finds string, template and regex literal spans. |
| `js_scan` | 156 | scan | - | The JS/TS part of the scan: the imports and re-exports of a JavaScript or TypeScript source (type-only ones told apart) and its symbols. The scanner re-exports parse_j... |
| `js_workspaces` | 444 | languages | hub | JS workspaces - the workspaces a JavaScript/TypeScript repository declares, and the files their package names name |

### `graph` (4 modules, 989 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `graph_json` | 577 | scan | hub | Generic graph.json reading and visualization: Reads graphs in NetworkX node-link format ({"nodes": [...], "links": [...]}; newer NetworkX versions may also use "edges"... |
| `graph_json_format` | 46 | scan | - | The format number of the graph.json Headrace exports (docs/GRAPH_JSON.md): the writer puts it in the graph object beside generator and version, and the reader compares... |
| `graph_json_schema` | 116 | scan | - | Graph JSON schema - the JSON Schema of graph.json format 1, which docs/graph-json/graph-v1.schema.json publishes (tests/test_graph_json_schema.py holds that the two te... |
| `graph_validate` | 250 | scan | - | Graph validate - whether one file is graph.json format 1 (the second-opinion design's section 5 with the designer's answers P5, P6 and A4): the helper of a program tha... |

### `guard` (4 modules, 873 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `guard` | 319 | api | hub | Headrace - a lightweight code architecture checker: main module |
| `guard_analysis` | 338 | api | hub | Guard analysis - the scanning and analysis of the Headrace class: the scan, refactoring suggestions, generated rules, the dependency report, cycles and diagrams, and t... |
| `guard_checks` | 130 | api | - | Guard checks - the checks of the Headrace class: the checks of a file, of new code and of bytes, the path and scope predicates they share, the result builder and the v... |
| `guard_sync` | 86 | api | - | Guard sync - the graph.json sync of the Headrace class: the post-call change sensing and self-healing, the sync export and status, and automatic sync (docs/API.md, "gr... |

### `jvm` (4 modules, 881 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `jvm_builds` | 119 | languages | leaf | JVM builds - tell apart the separate Gradle and Maven builds inside one repository |
| `jvm_detection` | 292 | foundation | - | JVM detection - whether a project with a Kotlin marker is Java: its application code has .java files and no .kt files |
| `jvm_packages` | 228 | scan | - | The package index of the JVM family (Java and Kotlin): the packages the project's files declare, per build, and how an import resolves to the files that declare its pa... |
| `jvm_symbols` | 242 | languages | hub | JVM symbols - the regex recognizer for Java and Kotlin declarations, packages and imports |

### `project` (4 modules, 1088 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `project_map` | 519 | scan | hub | The project map of a scan: the scan result assembled from the file records with the package models of every language family, and the function counts, lengths and sizes... |
| `project_paths` | 124 | foundation | leaf | Project paths - the normal form of the project-relative paths that the project models share |
| `project_place` | 121 | foundation | leaf | Project place - the one judgement of whether a place on disk lies in the project, and of whether two paths are the same file (K2 line 1; the designer's answer 9 of 202... |
| `project_roots` | 324 | foundation | - | Project roots - the project root the command line uses for a path: the nearest directory with a project marker on the way up, else the outermost one with a build file ... |

### `rule` (4 modules, 1119 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `rule_templates_frameworks` | 330 | engine | leaf | The framework templates (design A10, section 3b and rulings 12-13): the layers headrace init --template and generate_rules(template=) write over the inferred ones for ... |
| `rule_templates_r` | 126 | engine | leaf | The R structure templates (design section 10): the rules the framework templates r_package, r_targets and r_pipeline write over the inferred ones (rule_ui.RuleUI.TEMPL... |
| `rule_templates_tables` | 145 | engine | - | Rule templates tables - the rule templates live below config, so that nothing below config imports rule_ui (whose exporters ask ConfigManager: core_second_opinion_expo... |
| `rule_ui` | 518 | engine | hub | RuleUI - rule templates and configuration: Rule templates, a read/write API for a file of the set of rules (.headrace/rules.yaml, or a family file .headrace/rules.\<fam... |

### `enforcement` (3 modules, 966 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `enforcement` | 617 | api | hub | Enforcement layer: a write gate on top of the MCP tools that keeps code written into the project up to standard. |
| `enforcement_policy` | 298 | api | hub | Enforcement policy - the write policy of the enforcement layer: which files safe_write may write (allowed extensions) and which locations it never writes (the Git dire... |
| `enforcement_status` | 51 | api | - | Enforcement status - what enforcement_status, enforcement_config and the Python API report about the enforcement layer: the rules in effect, the configuration file, an... |

### `git` (3 modules, 1102 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `git_config` | 253 | api | - | Git config - minimal parsing of Git config files, only to find their include and includeIf paths and core.hooksPath |
| `git_runs` | 370 | foundation | - | Git runs - the one runner of git for a question that has one answer (design K8 of 2026-12-22, F2), on children.run_once: the answer, or a failure that says why. An end... |
| `git_state` | 479 | api | - | Git state - the locations the enforcement layer protects: the Git directory, every config file Git reads, the hooks directories, and the comparison forms of project-re... |

### `gitignore` (3 modules, 991 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `gitignore` | 477 | foundation | hub | Gitignore - the repository's .gitignore files, read under per-chain caps and matched without regular expressions |
| `gitignore_patterns` | 387 | foundation | hub | Gitignore patterns - one .gitignore file parsed into its patterns, and Git's matching rules for one pattern |
| `gitignore_sets` | 127 | foundation | - | Gitignore character sets - the [...] of a .gitignore pattern, read as Git's wildmatch reads it |

### `hooks` (3 modules, 692 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `hooks` | 560 | cli | hub | Git Hooks - Git hook integration: Provides the pre-commit and post-commit hook scripts, plus installing, uninstalling and showing the status of the hooks |
| `hooks_others` | 51 | cli | - | What the hooks directory holds beside this tool's hooks, as `headrace hooks status` names it: the hooks that are not this tool's and the files ending in -backup, by na... |
| `hooks_unreadable` | 81 | cli | - | What the hooks commands cannot read (AZL-48): A pre-commit or post-commit file that cannot be read, named by `headrace hooks status`, `install` and `uninstall`, and a ... |

### `language` (3 modules, 1218 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `language_checks` | 344 | foundation | leaf | Language checks - per language and check: whether the check runs, with which engine, and what the result says where it does not (part of the table of languages, langua... |
| `language_suffixes` | 61 | foundation | leaf | Language suffixes - the source file extensions of each language (part of the language table) |
| `language_table` | 813 | foundation | leaf | Language table - one row per language and one per language family (stage S5 of the structure plan: its spine) |

### `layer` (3 modules, 834 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `layer_graph_infer` | 381 | engine | hub | Layer graph inference - the layers headrace init and generate_rules propose from the import graph (design A7 of 2026-11-13, option 2: one-way pins over the top-level u... |
| `layer_graph_units` | 273 | engine | - | Layer graph units - the candidate layers of the graph inference (layer_graph_infer): the files it reads, the source root, and the units below it (moved out of layer_gr... |
| `layer_subprojects` | 180 | engine | - | Layer sub-projects - the sub-projects of other language families that layer inference leaves alone |

### `python` (3 modules, 1132 lines)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `python_places` | 382 | languages | - | Python places - where the file of a Python absolute import is looked for. The one place that asks which directories hold an __init__.py, which first names are the stan... |
| `python_scan` | 224 | scan | - | The Python part of the scan: the module-level functions of a module, the symbols of a Python source (functions, classes, imports, nesting and lengths), the imports und... |
| `python_syntax` | 526 | foundation | leaf | Python syntax - the one lexer of Python's comments, strings, f-strings and t-strings and the fields of the last two, pinned to the grammar of Python 3.14 (PEP 701 and ... |

### Modules in no family of three or more (62)

| Module | Lines | Layer | Role | Its own words |
|---|---:|---|---|---|
| `__main__` | 10 | cli | - | python -m headrace: the headrace command (headrace.cli.main), exiting with its return value |
| `_version` | 4 | foundation | leaf | The version of Headrace, defined once: a leaf module that imports nothing, so a module that reads the version does not import the package's __init__.py (the package re... |
| `baseline` | 742 | engine | hub | Baseline - the known findings of a project, kept in .headrace/baseline.json (written by headrace baseline) |
| `baseline_file` | 302 | engine | - | The baseline file (.headrace/baseline.json): its formats, the entries as they are read, and the text headrace baseline writes (split out of baseline.py, which re-expor... |
| `benchmark` | 283 | api | - | Benchmark - performance benchmarks: Measures the time taken and the peak memory of scans and checks. |
| `bracket_pairs` | 45 | languages | - | Bracket pairs - the pairs of one kind of bracket in a text, found in one pass |
| `budgets` | 601 | foundation | leaf | Budgets - what may be BUILT from a text of the repository that was read: the one table of the expansion budgets and of the weight of a name (repair line R-E, design-re... |
| `build_file_patterns` | 81 | foundation | leaf | Build-file patterns - how an entry of a list of build files (a name, a *.suffix or a glob) matches a file name |
| `c_family` | 263 | languages | hub | The declaration-level statement walker shared by Java, C# and C++ |
| `c_family_syntax` | 257 | languages | - | What one statement says to the declaration-level statement walker (c_family) |
| `cache_keys` | 178 | foundation | - | Cache keys - the local key that signs disk cache entries: Cache entries are signed with HMAC-SHA256 using a random key that exists only in this machine's user cache di... |
| `cargo_toml` | 345 | languages | - | Cargo.toml reader - the TOML subset Cargo manifests use, read without a TOML library |
| `checker` | 15 | engine | - | Checkers - the collection of checkers: Each checker is a separate module in the checkers/ package; this module re-exports them so they can be imported from one place. |
| `children` | 590 | foundation | leaf | Children - how every child process of Headrace is started, fed, read, waited on and ended, and what came of it (the design K8 of 2026-12-22, F1). Every engine that sta... |
| `content_hash` | 536 | scan | hub | Content hash - the normalised body hash of each function with a measured range, for the duplicate body check |
| `content_keywords` | 76 | languages | - | Content keywords - the keywords of each language family that the normalisation of content_hash keeps literal, and the primitive type words it renumbers like every othe... |
| `cycle_search` | 221 | foundation | leaf | The cycle search over a directed graph of files: one shortest cycle per strongly connected component. Split out of graph_json.py unchanged (graph_json re-exports find_... |
| `dep_graph` | 286 | engine | hub | DepGraph - dependency graph visualization: Builds the project's dependency graph and renders it as Mermaid or JSON. |
| `derived` | 145 | foundation | leaf | Derived - what a fact kept on disk was derived by: the program and the interpreter |
| `detected_by_files` | 105 | foundation | - | Detected by files - scan.detect_by_files, the detection of a language by its own files (the designer's answer 31 of 2026-11-27; design-nesting-and-detection-20261128.m... |
| `detected_languages` | 340 | foundation | - | Detected languages - every language of a repository: today's primary, and the languages confirmed below the root |
| `detection` | 547 | foundation | - | Detection - the project language from the markers in the project root |
| `file_info` | 526 | scan | leaf | The scan record of one file: FileInfo and its scan-result entry, the line count and digest of a file, the text of a parse error, and the content ranges the duplicate b... |
| `file_view` | 114 | foundation | - | File view - the four questions a loader asks about files, of one object: the interface and its records |
| `globs` | 387 | foundation | leaf | Globs - the glob matchers without regular expressions: one name against *, ? and [...] (the component matcher), and one path against the tokens of a manifest's glob (P... |
| `go_modules` | 345 | languages | leaf | Go modules - map Go import paths to project directories through go.mod |
| `go_symbols` | 143 | scan | - | Go symbols - the regex recognizer for Go declarations and imports, for the single-file checks |
| `host` | 566 | foundation | - | Host - this machine as every rule set of a run finds it: where a path enters the repository, and the platform's facts |
| `host_programs` | 81 | foundation | leaf | Host programs - the one lookup of a program Headrace starts by its name: the absolute directories of PATH, in order |
| `incremental` | 394 | scan | - | IncrementalScanner - incremental scanner: Scans only the files that changed, for speed: changes are detected by first comparing file state such as the modification tim... |
| `json_schema_subset` | 166 | foundation | - | A small JSON Schema (draft 2020-12) validator for exactly the keywords the schemas Headrace publishes for data it exchanges use: the schema of graph.json (docs/graph-j... |
| `kotlin_symbols` | 541 | languages | leaf | Kotlin symbols - the Kotlin half of the JVM-family recognizer (jvm_symbols), and the records both halves return |
| `languages` | 283 | foundation | hub | Languages - source file extensions per language: The registry of the languages shared by the scanner (which files are collected and how each is parsed) and the checker... |
| `log` | 222 | foundation | leaf | Log - the headrace logger: Kept apart from utils and depending on nothing else in Headrace but visible (which depends on nothing), so that any module can log without a... |
| `msbuild` | 265 | languages | - | MSBuild reader - the facts of one C# project file or Directory.Build.props, read by expat as a stream |
| `parallel` | 335 | scan | - | ParallelScanner - parallel scanner: Scans files in parallel on a thread pool and provides a per-file scan result cache with an expiry time to speed up scanning; also t... |
| `parse_isolation` | 391 | foundation | hub | Pre-screening and isolation before parsing (option HEADRACE_PARSE_ISOLATION): source is rejected outright, with no subprocess (except at the off level), when the dot c... |
| `plain_symbols` | 44 | languages | - | Plain symbols - the one table of the symbols the text outputs of Headrace print and the ASCII form of each (G-27), and its use: plain_text. The command line's plain mo... |
| `prescreen` | 276 | foundation | hub | The pre-screen of Python parsing: the linear measures that tell, before any parse, whether a source holds a long dotted import name, a heavy import statement or a heav... |
| `repository_files` | 677 | foundation | - | Repository files - the one reader of a file whose path the repository can shape (line R-C of 2026-12-12) |
| `repository_regex` | 641 | languages | - | Repository regex - the one place where a regular expression the repository writes is admitted and run |
| `resolution` | 680 | scan | hub | Import resolution: the context an import is resolved in (the project's package models and indexes of every language family, built from the scan), the disk-index famili... |
| `result_notes` | 329 | foundation | leaf | Result notes - what a check did not use of the project, named in its result (the designer's sentences of 2026-12-12: "non-regular non-source files refused with a warni... |
| `safe_io` | 589 | foundation | leaf | Safe I/O - writes inside the project that never go through a symlink, and the reads the one reader is built on |
| `scan_cache` | 423 | scan | hub | The cache side of scan scheduling (a mixin of ProjectScanning): the warm start from the incremental cache, change detection and incremental scans, the parallel scan an... |
| `scan_links` | 61 | scan | - | Scan links - what the scan's walk did not enter, as the scan results and the checks read it: the directories it could not read and the symbolic links it did not enter ... |
| `scanner` | 519 | scan | hub | ProjectScanner - project scanner: Scans the project structure and extracts files, functions, classes, imports and more; also holds the directory exclusion rules and th... |
| `scanning` | 443 | scan | hub | Scanning - project scanning module: Handles project scanning and caching: language detection, plus three ways of scanning: full, incremental and parallel. |
| `skip_notes` | 507 | engine | hub | The skipped-check notes of the core checker: the function length notes by language label and by the reason tree-sitter cannot measure a file, the notes of a file outsi... |
| `subprojects` | 379 | scan | hub | Sub-projects - the sub-projects of each language family, read from the family models a scan builds |
| `sync` | 547 | scan | hub | graph.json data sync: Exports the scan result as a generic node-link graph.json, or imports a graph.json produced by a third-party graph tool. |
| `sync_graph` | 298 | scan | - | The graph.json conversion of the data sync (a mixin of DataSync): the scan written as a node-link graph, and an external node-link graph read back into nodes and impor... |
| `team` | 497 | api | hub | TeamCollaboration - team collaboration: Supports sharing team rules, versioning them and resolving rule conflicts, and records the authors of each rule. |
| `team_records` | 116 | api | - | Team records - the records of the team rules (RuleVersion, TeamRule) and their reading from and writing to JSON |
| `thread_mask` | 28 | foundation | leaf | Threads that start no process are born with SIGINT blocked (ruling F21 of 2026-11-15). With a second thread that does not block SIGINT, the kernel may hand an interrup... |
| `tree_sitter_parser` | 530 | scan | hub | TreeSitterParser - tree-sitter based code parser: Uses tree-sitter for more precise code parsing, extracting functions, classes, imports and similar information; requi... |
| `trend` | 546 | engine | - | Trend - size trend snapshots of the scan results: Each full scan appends one snapshot to .headrace/cache/history.jsonl unless it equals the last one in every field but... |
| `unsearchable` | 597 | foundation | - | The sentence for a file that cannot be read because a directory on its way cannot be searched (item 1 of stream tail-5: a `.headrace` directory at mode 0 or 0o644 stop... |
| `utils` | 497 | foundation | hub | Utils - shared helper functions: Helpers reused across modules: unified logging, generic serialization, language detection, safe file writes, etc. |
| `visible` | 421 | foundation | leaf | Visible - a text taken from the project (a file or directory name, a name from the code, a key or a value of a configuration file) as Headrace writes it for a person |
| `visualization` | 490 | scan | leaf | Visualization - circular dependency diagrams: Generates Mermaid diagrams that show dependencies and circular dependencies. |
| `yaml_reading` | 190 | foundation | leaf | YAML reading - the one place the package reads a YAML document, with a bound on what its aliases expand it to (repair line R-E, design-repair-re-20261212.md, its secti... |

## 4. The tree of the splits: each hub and its parts (103 hubs, 318 parts, read from the source)

A hub is read here as a module that imports names of another module only to pass them on (the import line carries `noqa` and `F401`), or whose class has an underscore-named base class defined in another module (a mixin, marked *). A name looked for in the hub is defined in one of its parts.

| Hub | Lines | Parts |
|---|---:|---|
| `scanner` | 519 | `c_family`, `file_info`, `js_masking`, `js_scan`, `jvm_symbols`, `languages`, `php_symbols`, `project_map`, `python_scan`, `scan_entries/cpp`*, `scan_entries/csharp`*, `scan_entries/go`*, `scan_entries/go`, `scan_entries/jvm`*, `scan_entries/jvm`, `scan_entries/php`*, `scan_entries/php`, `scan_entries/r`*, `scan_entries/rust`*, `scan_entries/rust`, `scan_entries/swift`*, `source_masking`, `source_walk`, `swift_symbols`, `tree_sitter_parser` |
| `checkers/patterns` | 245 | `checkers/base`, `checkers/dangerous_calls/common`, `checkers/dangerous_calls/cpp`*, `checkers/dangerous_calls/cpp`, `checkers/dangerous_calls/csharp`*, `checkers/dangerous_calls/csharp`, `checkers/dangerous_calls/go_jvm`*, `checkers/dangerous_calls/go_jvm`, `checkers/dangerous_calls/js`*, `checkers/dangerous_calls/js`, `checkers/dangerous_calls/php`*, `checkers/dangerous_calls/php`, `checkers/dangerous_calls/python`*, `checkers/dangerous_calls/python`, `checkers/dangerous_calls/r`*, `checkers/dangerous_calls/rust`*, `checkers/dangerous_calls/rust`, `checkers/dangerous_calls/swift`*, `checkers/dangerous_calls/swift`, `checkers/regex_probe`, `js_masking`, `languages`, `python_syntax` |
| `core` | 742 | `baseline`, `checkers/base`, `core_baseline`*, `core_cycles`*, `core_families`*, `core_languages`*, `core_naming`*, `core_report`*, `core_scope`*, `core_scope`, `core_score`, `core_second_opinion`*, `core_skips`*, `core_skips`, `skip_notes` |
| `cpp_symbols` | 277 | `cpp_declarators`, `cpp_files`, `cpp_gates`, `cpp_measure`, `cpp_records`, `cpp_walk`, `cpp_walk_directives`, `cpp_walk_functions`, `cpp_walk_heads`, `cpp_walk_scan`, `cpp_walk_state`, `cpp_walk_types` |
| `cli_commands` | 521 | `checkers/base`, `cli_check_summary`, `cli_git`, `cli_r_findings`, `cli_report`, `cli_rules`, `core`, `core_directory_listing`, `project_roots`, `scanner`, `source_walk` |
| `config` | 476 | `checkers/base`, `config_enforcement`, `config_family`*, `config_family_files`*, `config_files`, `config_infer`*, `config_infer`, `config_normalize`*, `config_normalize`, `utils` |
| `swift_packages` | 487 | `languages`, `log`, `source_masking`, `swift_index`, `swift_index_links`, `swift_manifest`, `swift_package_files`, `swift_symbols`, `swift_xcode` |
| `utils` | 497 | `cache_keys`, `detected_languages`, `detection`, `jvm_detection`, `languages`, `log`, `safe_io`, `source_walk`, `visible` |
| `checkers/base` | 513 | `checkers/js_source`, `checkers/path_globs`, `checkers/python_source`, `globs`, `js_masking`, `parse_isolation`, `source_masking`, `utils` |
| `enforcement` | 617 | `checkers/base`, `config`, `enforcement_policy`*, `enforcement_policy`, `enforcement_status`*, `git_config`, `git_state`, `utils` |
| `checkers/dependency` | 453 | `checkers/dependency_classify`*, `checkers/dependency_classify`, `checkers/dependency_languages`*, `checkers/dependency_languages`, `checkers/dependency_packages`*, `checkers/dependency_packages`, `languages` |
| `cpp_walk` | 88 | `cpp_walk_directives`, `cpp_walk_functions`, `cpp_walk_heads`*, `cpp_walk_heads`, `cpp_walk_scan`, `cpp_walk_state`, `cpp_walk_types` |
| `csharp_symbols` | 197 | `csharp_records`, `csharp_references`, `csharp_suppressions`, `csharp_syntax`, `csharp_walk`, `source_masking` |
| `rust_symbols` | 182 | `rust_attributes`, `rust_cfg`, `rust_lints`, `rust_syntax`, `rust_walk`, `source_masking` |
| `source_masking` | 346 | `masking_cpp`, `masking_csharp`, `masking_jvm_php`, `masking_lexicon`, `masking_r`, `masking_swift` |
| `checkers/duplication` | 501 | `checkers/duplication_content`*, `checkers/duplication_content`, `checkers/duplication_families`*, `checkers/duplication_keys`, `checkers/duplication_tables`* |
| `cli_report` | 488 | `cli_check_output`, `cli_output_file`, `cli_report_languages`, `core_directory`, `core_directory_counts` |
| `cpp_projects` | 428 | `cpp_commands`, `cpp_cycles`, `cpp_index`, `languages`, `source_walk` |
| `csharp_projects` | 482 | `csharp_index`, `csharp_resolve`, `csharp_symbols`, `languages`, `msbuild` |
| `guard` | 319 | `benchmark`, `guard_analysis`*, `guard_checks`*, `guard_sync`*, `layer_graph_infer` |
| `swift_symbols` | 448 | `swift_heads`, `swift_records`, `swift_references`, `swift_tokens`, `swift_walk` |
| `sync` | 547 | `graph_json`, `jvm_packages`, `resolution`, `sync_graph`*, `sync_graph` |
| `checkers/coverage` | 495 | `checkers/coverage_languages`*, `checkers/coverage_languages`, `checkers/coverage_rules`, `checkers/coverage_walk` |
| `checkers/naming` | 372 | `checkers/base`, `checkers/naming_languages`*, `checkers/naming_languages`, `checkers/naming_r`* |
| `php_symbols` | 137 | `php_guards`, `php_syntax`, `php_walk`, `source_masking` |
| `swift_walk` | 454 | `swift_heads`*, `swift_heads`, `swift_records`, `swift_tokens` |
| `tree_sitter_parser` | 530 | `ts_extract`*, `ts_languages`, `ts_visit`*, `ts_visit` |
| `php_packages` | 375 | `log`, `php_composer`, `php_visibility`* |
| `r_reader` | 291 | `r_calls`*, `r_frames`*, `r_resolve`* |
| `rust_crates` | 438 | `cargo_toml`, `rust_module_index`, `rust_symbols` |
| `scanning` | 443 | `scan_cache`*, `scan_links`, `utils` |
| `checkers/duplication_tables` | 317 | `checkers/base`, `languages` |
| `cli_baseline` | 528 | `baseline`, `cli_baseline_neighbours` |
| `cli_check_summary` | 127 | `core_directory`, `core_directory_summary` |
| `cli_rules` | 98 | `cli_init`, `config_lint` |
| `config_lint` | 522 | `config_lint_layers`, `config_lint_problems` |
| `content_hash` | 536 | `content_keywords`, `r_records` |
| `core_function_shapes` | 397 | `core_shapes_swift`, `csharp_walk`* |
| `cpp_walk_heads` | 281 | `cpp_walk_functions`*, `cpp_walk_types`* |
| `gitignore` | 477 | `gitignore_patterns`, `globs` |
| `graph_json` | 577 | `cycle_search`, `graph_json_format` |
| `jvm_symbols` | 242 | `kotlin_symbols`, `source_masking` |
| `layer_graph_infer` | 381 | `config_infer_sentences`, `layer_graph_units` |
| `mcp_server` | 504 | `mcp_roots`, `mcp_sections` |
| `rust_module_index` | 501 | `rust_entries`, `rust_globs`* |
| `swift_index` | 350 | `swift_index_links`*, `swift_index_modules`* |
| `tools/explain_tools` | 120 | `checkers/base`, `utils` |
| `ts_worker` | 521 | `ts_worker_io`*, `ts_worker_io` |
| `baseline` | 742 | `baseline_file` |
| `c_family` | 263 | `c_family_syntax` |
| `checkers/coverage_r` | 91 | `checkers/naming_r` |
| `checkers/coverage_rules` | 405 | `language_table` |
| `checkers/dangerous_calls/cpp` | 265 | `checkers/dangerous_calls/cpp_values` |
| `checkers/dangerous_calls/csharp` | 390 | `checkers/dangerous_calls/csharp_values` |
| `checkers/dangerous_calls/swift` | 453 | `checkers/dangerous_calls/swift_values` |
| `checkers/python_source` | 144 | `source_decoding` |
| `cli_check_counts` | 30 | `core_directory_counts` |
| `cli_check_output` | 397 | `core_directory` |
| `cli_git` | 382 | `git_runs` |
| `cli_not_checked` | 22 | `core_not_checked` |
| `cli_plain` | 116 | `plain_symbols` |
| `cli_r_findings` | 42 | `core_directory` |
| `cli_report_languages` | 74 | `core_directory_summary` |
| `cli_rules_families` | 6 | `config_lint_families` |
| `config_enforcement` | 582 | `config_loaded_files` |
| `config_family` | 824 | `config_family_levels` |
| `config_infer_families` | 276 | `config_reach` |
| `config_keys` | 776 | `config_keys_instructions` |
| `config_loaded_files` | 351 | `unsearchable` |
| `config_overrides` | 225 | `checkers/size` |
| `config_size` | 253 | `checkers/size` |
| `core_rules_file` | 278 | `config_loaded_files` |
| `core_second_opinion_run` | 246 | `core_second_opinion_run_tree` |
| `core_shapes_swift` | 135 | `swift_walk`* |
| `cpp_walk_directives` | 297 | `cpp_walk_state`* |
| `cpp_walk_functions` | 386 | `cpp_walk_scan`* |
| `cpp_walk_scan` | 190 | `cpp_walk_directives`* |
| `cpp_walk_types` | 343 | `cpp_walk_scan`* |
| `csharp_index` | 178 | `csharp_resolve`* |
| `csharp_syntax` | 477 | `csharp_records` |
| `csharp_walk` | 486 | `csharp_suppressions` |
| `dep_graph` | 286 | `utils` |
| `gitignore_patterns` | 387 | `gitignore_sets` |
| `js_workspaces` | 444 | `js_aliases` |
| `languages` | 283 | `language_suffixes` |
| `mcp_sections` | 756 | `visible` |
| `parse_isolation` | 391 | `prescreen` |
| `php_syntax` | 331 | `source_masking` |
| `php_walk` | 424 | `php_guards` |
| `prescreen` | 276 | `budgets` |
| `r_packages` | 453 | `r_manifests` |
| `r_symbols` | 169 | `r_records` |
| `resolution` | 680 | `project_paths` |
| `rule_ui` | 518 | `rule_templates_tables` |
| `rust_walk` | 448 | `rust_attributes` |
| `skip_notes` | 507 | `checkers/base` |
| `source_walk` | 608 | `source_walk_r` |
| `subprojects` | 379 | `language_table` |
| `swift_xcode` | 393 | `swift_pbxproj` |
| `team` | 497 | `team_records` |
| `tools/scan_tools` | 445 | `utils` |
| `tools/visualization_tools` | 343 | `tools/argument_rows` |
| `ts_worker_io` | 294 | `children` |

Cross-check against the test ledgers that are written as tuples (`tests/test_split_a.py`, `_c.py`, `_e.py`): 95 pairs of hub and part stand there, 89 of them are also read from the source above. `_b.py` and `_d.py` are written in other forms and were not read.

## 5. From a part back to its hub

| Part | Lines | Came out of |
|---|---:|---|
| `baseline` | 742 | `cli_baseline`, `core` |
| `baseline_file` | 302 | `baseline` |
| `benchmark` | 283 | `guard` |
| `budgets` | 601 | `prescreen` |
| `c_family` | 263 | `scanner` |
| `c_family_syntax` | 257 | `c_family` |
| `cache_keys` | 178 | `utils` |
| `cargo_toml` | 345 | `rust_crates` |
| `checkers/base` | 513 | `checkers/duplication_tables`, `checkers/naming`, `checkers/patterns`, `cli_commands`, `config`, `core`, `enforcement`, `skip_notes`, `tools/explain_tools` |
| `checkers/coverage_languages` | 363 | `checkers/coverage` |
| `checkers/coverage_rules` | 405 | `checkers/coverage` |
| `checkers/coverage_walk` | 80 | `checkers/coverage` |
| `checkers/dangerous_calls/common` | 237 | `checkers/patterns` |
| `checkers/dangerous_calls/cpp` | 265 | `checkers/patterns` |
| `checkers/dangerous_calls/cpp_values` | 341 | `checkers/dangerous_calls/cpp` |
| `checkers/dangerous_calls/csharp` | 390 | `checkers/patterns` |
| `checkers/dangerous_calls/csharp_values` | 156 | `checkers/dangerous_calls/csharp` |
| `checkers/dangerous_calls/go_jvm` | 252 | `checkers/patterns` |
| `checkers/dangerous_calls/js` | 151 | `checkers/patterns` |
| `checkers/dangerous_calls/php` | 213 | `checkers/patterns` |
| `checkers/dangerous_calls/python` | 1219 | `checkers/patterns` |
| `checkers/dangerous_calls/r` | 320 | `checkers/patterns` |
| `checkers/dangerous_calls/rust` | 289 | `checkers/patterns` |
| `checkers/dangerous_calls/swift` | 453 | `checkers/patterns` |
| `checkers/dangerous_calls/swift_values` | 129 | `checkers/dangerous_calls/swift` |
| `checkers/dependency_classify` | 642 | `checkers/dependency` |
| `checkers/dependency_languages` | 365 | `checkers/dependency` |
| `checkers/dependency_packages` | 277 | `checkers/dependency` |
| `checkers/duplication_content` | 286 | `checkers/duplication` |
| `checkers/duplication_families` | 488 | `checkers/duplication` |
| `checkers/duplication_keys` | 355 | `checkers/duplication` |
| `checkers/duplication_tables` | 317 | `checkers/duplication` |
| `checkers/js_source` | 159 | `checkers/base` |
| `checkers/naming_languages` | 518 | `checkers/naming` |
| `checkers/naming_r` | 290 | `checkers/coverage_r`, `checkers/naming` |
| `checkers/path_globs` | 416 | `checkers/base` |
| `checkers/python_source` | 144 | `checkers/base` |
| `checkers/regex_probe` | 903 | `checkers/patterns` |
| `checkers/size` | 445 | `config_overrides`, `config_size` |
| `children` | 590 | `ts_worker_io` |
| `cli_baseline_neighbours` | 96 | `cli_baseline` |
| `cli_check_output` | 397 | `cli_report` |
| `cli_check_summary` | 127 | `cli_commands` |
| `cli_git` | 382 | `cli_commands` |
| `cli_init` | 554 | `cli_rules` |
| `cli_output_file` | 201 | `cli_report` |
| `cli_r_findings` | 42 | `cli_commands` |
| `cli_report` | 488 | `cli_commands` |
| `cli_report_languages` | 74 | `cli_report` |
| `cli_rules` | 98 | `cli_commands` |
| `config` | 476 | `enforcement` |
| `config_enforcement` | 582 | `config` |
| `config_family` | 824 | `config` |
| `config_family_files` | 166 | `config` |
| `config_family_levels` | 144 | `config_family` |
| `config_files` | 205 | `config` |
| `config_infer` | 877 | `config` |
| `config_infer_sentences` | 97 | `layer_graph_infer` |
| `config_keys_instructions` | 85 | `config_keys` |
| `config_lint` | 522 | `cli_rules` |
| `config_lint_families` | 333 | `cli_rules_families` |
| `config_lint_layers` | 94 | `config_lint` |
| `config_lint_problems` | 103 | `config_lint` |
| `config_loaded_files` | 351 | `config_enforcement`, `core_rules_file` |
| `config_normalize` | 532 | `config` |
| `config_reach` | 88 | `config_infer_families` |
| `content_keywords` | 76 | `content_hash` |
| `core` | 742 | `cli_commands` |
| `core_baseline` | 313 | `core` |
| `core_cycles` | 1087 | `core` |
| `core_directory` | 388 | `cli_check_output`, `cli_check_summary`, `cli_r_findings`, `cli_report` |
| `core_directory_counts` | 157 | `cli_check_counts`, `cli_report` |
| `core_directory_listing` | 105 | `cli_commands` |
| `core_directory_summary` | 264 | `cli_check_summary`, `cli_report_languages` |
| `core_families` | 235 | `core` |
| `core_languages` | 263 | `core` |
| `core_naming` | 89 | `core` |
| `core_not_checked` | 257 | `cli_not_checked` |
| `core_report` | 357 | `core` |
| `core_scope` | 413 | `core` |
| `core_score` | 164 | `core` |
| `core_second_opinion` | 538 | `core` |
| `core_second_opinion_run_tree` | 185 | `core_second_opinion_run` |
| `core_shapes_swift` | 135 | `core_function_shapes` |
| `core_skips` | 443 | `core` |
| `cpp_commands` | 216 | `cpp_projects` |
| `cpp_cycles` | 199 | `cpp_projects` |
| `cpp_declarators` | 147 | `cpp_symbols` |
| `cpp_files` | 265 | `cpp_symbols` |
| `cpp_gates` | 215 | `cpp_symbols` |
| `cpp_index` | 436 | `cpp_projects` |
| `cpp_measure` | 186 | `cpp_symbols` |
| `cpp_records` | 113 | `cpp_symbols` |
| `cpp_walk` | 88 | `cpp_symbols` |
| `cpp_walk_directives` | 297 | `cpp_symbols`, `cpp_walk`, `cpp_walk_scan` |
| `cpp_walk_functions` | 386 | `cpp_symbols`, `cpp_walk`, `cpp_walk_heads` |
| `cpp_walk_heads` | 281 | `cpp_symbols`, `cpp_walk` |
| `cpp_walk_scan` | 190 | `cpp_symbols`, `cpp_walk`, `cpp_walk_functions`, `cpp_walk_types` |
| `cpp_walk_state` | 143 | `cpp_symbols`, `cpp_walk`, `cpp_walk_directives` |
| `cpp_walk_types` | 343 | `cpp_symbols`, `cpp_walk`, `cpp_walk_heads` |
| `csharp_index` | 178 | `csharp_projects` |
| `csharp_records` | 99 | `csharp_symbols`, `csharp_syntax` |
| `csharp_references` | 83 | `csharp_symbols` |
| `csharp_resolve` | 460 | `csharp_index`, `csharp_projects` |
| `csharp_suppressions` | 72 | `csharp_symbols`, `csharp_walk` |
| `csharp_symbols` | 197 | `csharp_projects` |
| `csharp_syntax` | 477 | `csharp_symbols` |
| `csharp_walk` | 486 | `core_function_shapes`, `csharp_symbols` |
| `cycle_search` | 221 | `graph_json` |
| `detected_languages` | 340 | `utils` |
| `detection` | 547 | `utils` |
| `enforcement_policy` | 298 | `enforcement` |
| `enforcement_status` | 51 | `enforcement` |
| `file_info` | 526 | `scanner` |
| `git_config` | 253 | `enforcement` |
| `git_runs` | 370 | `cli_git` |
| `git_state` | 479 | `enforcement` |
| `gitignore_patterns` | 387 | `gitignore` |
| `gitignore_sets` | 127 | `gitignore_patterns` |
| `globs` | 387 | `checkers/base`, `gitignore` |
| `graph_json` | 577 | `sync` |
| `graph_json_format` | 46 | `graph_json` |
| `guard_analysis` | 338 | `guard` |
| `guard_checks` | 130 | `guard` |
| `guard_sync` | 86 | `guard` |
| `js_aliases` | 494 | `js_workspaces` |
| `js_masking` | 374 | `checkers/base`, `checkers/patterns`, `scanner` |
| `js_scan` | 156 | `scanner` |
| `jvm_detection` | 292 | `utils` |
| `jvm_packages` | 228 | `sync` |
| `jvm_symbols` | 242 | `scanner` |
| `kotlin_symbols` | 541 | `jvm_symbols` |
| `language_suffixes` | 61 | `languages` |
| `language_table` | 813 | `checkers/coverage_rules`, `subprojects` |
| `languages` | 283 | `checkers/dependency`, `checkers/duplication_tables`, `checkers/patterns`, `cpp_projects`, `csharp_projects`, `scanner`, `swift_packages`, `utils` |
| `layer_graph_infer` | 381 | `guard` |
| `layer_graph_units` | 273 | `layer_graph_infer` |
| `log` | 222 | `php_packages`, `swift_packages`, `utils` |
| `masking_cpp` | 379 | `source_masking` |
| `masking_csharp` | 357 | `source_masking` |
| `masking_jvm_php` | 505 | `source_masking` |
| `masking_lexicon` | 446 | `source_masking` |
| `masking_r` | 240 | `source_masking` |
| `masking_swift` | 296 | `source_masking` |
| `mcp_roots` | 542 | `mcp_server` |
| `mcp_sections` | 756 | `mcp_server` |
| `msbuild` | 265 | `csharp_projects` |
| `parse_isolation` | 391 | `checkers/base` |
| `php_composer` | 399 | `php_packages` |
| `php_guards` | 103 | `php_symbols`, `php_walk` |
| `php_symbols` | 137 | `scanner` |
| `php_syntax` | 331 | `php_symbols` |
| `php_visibility` | 126 | `php_packages` |
| `php_walk` | 424 | `php_symbols` |
| `plain_symbols` | 44 | `cli_plain` |
| `prescreen` | 276 | `parse_isolation` |
| `project_map` | 519 | `scanner` |
| `project_paths` | 124 | `resolution` |
| `project_roots` | 324 | `cli_commands` |
| `python_scan` | 224 | `scanner` |
| `python_syntax` | 526 | `checkers/patterns` |
| `r_calls` | 391 | `r_reader` |
| `r_frames` | 366 | `r_reader` |
| `r_manifests` | 599 | `r_packages` |
| `r_records` | 169 | `content_hash`, `r_symbols` |
| `r_resolve` | 363 | `r_reader` |
| `resolution` | 680 | `sync` |
| `rule_templates_tables` | 145 | `rule_ui` |
| `rust_attributes` | 214 | `rust_symbols`, `rust_walk` |
| `rust_cfg` | 157 | `rust_symbols` |
| `rust_entries` | 108 | `rust_module_index` |
| `rust_globs` | 382 | `rust_module_index` |
| `rust_lints` | 399 | `rust_symbols` |
| `rust_module_index` | 501 | `rust_crates` |
| `rust_symbols` | 182 | `rust_crates` |
| `rust_syntax` | 257 | `rust_symbols` |
| `rust_walk` | 448 | `rust_symbols` |
| `safe_io` | 589 | `utils` |
| `scan_cache` | 423 | `scanning` |
| `scan_entries/cpp` | 95 | `scanner` |
| `scan_entries/csharp` | 70 | `scanner` |
| `scan_entries/go` | 209 | `scanner` |
| `scan_entries/jvm` | 69 | `scanner` |
| `scan_entries/php` | 68 | `scanner` |
| `scan_entries/r` | 83 | `scanner` |
| `scan_entries/rust` | 139 | `scanner` |
| `scan_entries/swift` | 69 | `scanner` |
| `scan_links` | 61 | `scanning` |
| `scanner` | 519 | `cli_commands` |
| `skip_notes` | 507 | `core` |
| `source_decoding` | 436 | `checkers/python_source` |
| `source_masking` | 346 | `checkers/base`, `csharp_symbols`, `jvm_symbols`, `php_symbols`, `php_syntax`, `rust_symbols`, `scanner`, `swift_packages` |
| `source_walk` | 608 | `cli_commands`, `cpp_projects`, `scanner`, `utils` |
| `source_walk_r` | 50 | `source_walk` |
| `swift_heads` | 355 | `swift_symbols`, `swift_walk` |
| `swift_index` | 350 | `swift_packages` |
| `swift_index_links` | 478 | `swift_index`, `swift_packages` |
| `swift_index_modules` | 299 | `swift_index` |
| `swift_manifest` | 461 | `swift_packages` |
| `swift_package_files` | 411 | `swift_packages` |
| `swift_pbxproj` | 214 | `swift_xcode` |
| `swift_records` | 139 | `swift_symbols`, `swift_walk` |
| `swift_references` | 249 | `swift_symbols` |
| `swift_symbols` | 448 | `scanner`, `swift_packages` |
| `swift_tokens` | 91 | `swift_symbols`, `swift_walk` |
| `swift_walk` | 454 | `core_shapes_swift`, `swift_symbols` |
| `swift_xcode` | 393 | `swift_packages` |
| `sync_graph` | 298 | `sync` |
| `team_records` | 116 | `team` |
| `tools/argument_rows` | 250 | `tools/visualization_tools` |
| `tree_sitter_parser` | 530 | `scanner` |
| `ts_extract` | 327 | `tree_sitter_parser` |
| `ts_languages` | 430 | `tree_sitter_parser` |
| `ts_visit` | 470 | `tree_sitter_parser` |
| `ts_worker_io` | 294 | `ts_worker` |
| `unsearchable` | 597 | `config_loaded_files` |
| `utils` | 497 | `checkers/base`, `config`, `dep_graph`, `enforcement`, `scanning`, `tools/explain_tools`, `tools/scan_tools` |
| `visible` | 421 | `mcp_sections`, `utils` |

## 6. What most of the package stands on (imported by twenty or more modules, anywhere)

| Module | in (module level / anywhere) | Lines | Layer | Its own words |
|---|---:|---:|---|---|
| `languages` | 73 / 98 | 283 | foundation | Languages - source file extensions per language: The registry of the languages shared by the scanner (which files are collected and how each is parsed) and the checker... |
| `visible` | 68 / 95 | 421 | foundation | Visible - a text taken from the project (a file or directory name, a name from the code, a key or a value of a configuration file) as Headrace writes it for a person |
| `checkers/base` | 72 / 91 | 513 | check_base | (no docstring) |
| `utils` | 65 / 77 | 497 | foundation | Utils - shared helper functions: Helpers reused across modules: unified logging, generic serialization, language detection, safe file writes, etc. |
| `language_table` | 56 / 65 | 813 | foundation | Language table - one row per language and one per language family (stage S5 of the structure plan: its spine) |
| `config_keys` | 46 / 57 | 776 | check_base | Config keys - the one table of the keys of the rules file and of .headrace/enforcement.json (step D0 of rules per language; brief cfg of 2026-11-23) |
| `unsearchable` | 27 / 52 | 597 | foundation | The sentence for a file that cannot be read because a directory on its way cannot be searched (item 1 of stream tail-5: a `.headrace` directory at mode 0 or 0o644 stop... |
| `repository_files` | 42 / 51 | 677 | foundation | Repository files - the one reader of a file whose path the repository can shape (line R-C of 2026-12-12) |
| `source_masking` | 36 / 46 | 346 | languages | Source masking - blanks out the comments and the contents of string and character literals of the languages parsed with regexes, keeping offsets and line breaks, plus ... |
| `source_walk` | 23 / 46 | 608 | foundation | Source walk - directory exclusion rules and the walk that lists a project's files |
| `log` | 23 / 38 | 222 | foundation | Log - the headrace logger: Kept apart from utils and depending on nothing else in Headrace but visible (which depends on nothing), so that any module can log without a... |
| `safe_io` | 32 / 34 | 589 | foundation | Safe I/O - writes inside the project that never go through a symlink, and the reads the one reader is built on |
| `budgets` | 27 / 32 | 601 | foundation | Budgets - what may be BUILT from a text of the repository that was read: the one table of the expansion budgets and of the weight of a name (repair line R-E, design-re... |
| `core_findings` | 25 / 28 | 356 | engine | Core findings - the kinds of findings (stage S2 of the structure plan): one row per `type` a violation carries, and everything the program says or computes per kind de... |
| `result_notes` | 24 / 28 | 329 | foundation | Result notes - what a check did not use of the project, named in its result (the designer's sentences of 2026-12-12: "non-regular non-source files refused with a warni... |
| `project_paths` | 23 / 23 | 124 | foundation | Project paths - the normal form of the project-relative paths that the project models share |
| `baseline` | 15 / 22 | 742 | engine | Baseline - the known findings of a project, kept in .headrace/baseline.json (written by headrace baseline) |
| `config_files` | 6 / 21 | 205 | engine | Config files - the set of rules files a configuration reads: the shared file and the family files beside it (step D2 of rules per language, ruling F1; design 0.3, sect... |
| `scanner` | 10 / 21 | 519 | scan | ProjectScanner - project scanner: Scans the project structure and extracts files, functions, classes, imports and more; also holds the directory exclusion rules and th... |
| `config_not_read` | 7 / 20 | 380 | engine | Config not read - the notes of the rules' settings that the loader does not read as written, recorded where the loader meets them and said in every result (the designe... |

## 7. Every module, by layer

### cli (39)

| Module | in | out | Lines | Role |
|---|---:|---:|---:|---|
| `__main__` | 0 / 0 | 1 / 1 | 10 | - |
| `cli` | 1 / 1 | 20 / 26 | 491 | hub |
| `cli_base` | 2 / 2 | 4 / 6 | 155 | - |
| `cli_baseline` | 0 / 1 | 11 / 24 | 528 | hub |
| `cli_baseline_moves` | 1 / 1 | 7 / 9 | 230 | - |
| `cli_baseline_neighbours` | 1 / 1 | 4 / 5 | 96 | - |
| `cli_check_counts` | 1 / 3 | 2 / 3 | 30 | hub |
| `cli_check_output` | 1 / 3 | 9 / 17 | 397 | hub |
| `cli_check_summary` | 1 / 2 | 6 / 15 | 127 | hub |
| `cli_commands` | 1 / 2 | 30 / 34 | 521 | hub |
| `cli_cycles` | 2 / 2 | 21 / 25 | 760 | hub |
| `cli_git` | 6 / 8 | 7 / 7 | 382 | hub |
| `cli_git_revision` | 4 / 4 | 4 / 4 | 276 | - |
| `cli_graph` | 1 / 1 | 5 / 5 | 86 | - |
| `cli_init` | 1 / 2 | 5 / 22 | 554 | hub |
| `cli_init_families` | 0 / 1 | 1 / 13 | 400 | hub |
| `cli_init_header` | 0 / 1 | 2 / 2 | 94 | - |
| `cli_init_notes` | 0 / 2 | 0 / 11 | 159 | hub |
| `cli_init_parser` | 1 / 1 | 1 / 1 | 27 | - |
| `cli_init_proposals` | 0 / 2 | 1 / 6 | 219 | - |
| `cli_init_schema` | 1 / 1 | 0 / 2 | 53 | - |
| `cli_not_checked` | 2 / 4 | 2 / 2 | 22 | hub, leaf |
| `cli_options` | 1 / 1 | 2 / 2 | 42 | - |
| `cli_output_file` | 1 / 1 | 5 / 6 | 201 | - |
| `cli_pipe_closed` | 1 / 1 | 0 / 0 | 102 | - |
| `cli_plain` | 2 / 4 | 1 / 1 | 116 | hub, leaf |
| `cli_r_findings` | 1 / 1 | 4 / 5 | 42 | hub |
| `cli_report` | 2 / 2 | 11 / 21 | 488 | hub |
| `cli_report_languages` | 1 / 2 | 3 / 3 | 74 | hub |
| `cli_rules` | 1 / 1 | 5 / 12 | 98 | hub |
| `cli_rules_families` | 0 / 0 | 1 / 1 | 6 | hub |
| `cli_rules_fold` | 1 / 3 | 1 / 4 | 146 | - |
| `cli_rules_schema` | 1 / 1 | 3 / 3 | 68 | - |
| `cli_sarif` | 1 / 1 | 6 / 7 | 119 | - |
| `cli_side_objects` | 1 / 1 | 4 / 4 | 291 | - |
| `cli_side_view` | 0 / 0 | 7 / 7 | 1273 | - |
| `hooks` | 0 / 1 | 10 / 10 | 560 | hub |
| `hooks_others` | 1 / 1 | 2 / 2 | 51 | - |
| `hooks_unreadable` | 1 / 1 | 2 / 3 | 81 | - |

### mcp (27)

| Module | in | out | Lines | Role |
|---|---:|---:|---:|---|
| `mcp_answer` | 5 / 5 | 3 / 6 | 159 | - |
| `mcp_closed_writes` | 1 / 1 | 4 / 4 | 39 | - |
| `mcp_deviations` | 2 / 2 | 5 / 8 | 215 | - |
| `mcp_fitting` | 1 / 1 | 6 / 6 | 276 | - |
| `mcp_input` | 1 / 1 | 2 / 2 | 379 | - |
| `mcp_notes` | 3 / 3 | 4 / 7 | 238 | - |
| `mcp_overrides` | 0 / 1 | 2 / 3 | 37 | - |
| `mcp_progress` | 1 / 1 | 0 / 0 | 89 | - |
| `mcp_r_line` | 1 / 1 | 0 / 1 | 49 | - |
| `mcp_retry` | 1 / 2 | 3 / 6 | 211 | - |
| `mcp_roots` | 2 / 2 | 9 / 9 | 542 | - |
| `mcp_sections` | 4 / 4 | 8 / 22 | 756 | hub |
| `mcp_server` | 0 / 0 | 20 / 22 | 504 | hub |
| `mcp_switches` | 2 / 2 | 0 / 2 | 45 | - |
| `tools/argument_kinds` | 5 / 5 | 1 / 3 | 290 | - |
| `tools/argument_resolver` | 10 / 11 | 11 / 13 | 444 | hub |
| `tools/argument_rows` | 8 / 8 | 7 / 7 | 250 | - |
| `tools/base` | 10 / 11 | 5 / 6 | 240 | - |
| `tools/check_tools` | 0 / 0 | 18 / 20 | 364 | hub |
| `tools/enforcement_tools` | 0 / 0 | 5 / 10 | 166 | hub |
| `tools/explain_tools` | 0 / 0 | 8 / 11 | 120 | hub |
| `tools/project_tools` | 0 / 0 | 12 / 14 | 139 | hub |
| `tools/refactor_tools` | 0 / 0 | 6 / 8 | 94 | - |
| `tools/scan_tools` | 3 / 3 | 9 / 11 | 445 | hub |
| `tools/sync_tools` | 1 / 1 | 7 / 7 | 197 | - |
| `tools/trend_tools` | 0 / 0 | 4 / 4 | 37 | - |
| `tools/visualization_tools` | 0 / 0 | 11 / 11 | 343 | hub |

### api (12)

| Module | in | out | Lines | Role |
|---|---:|---:|---:|---|
| `benchmark` | 3 / 3 | 2 / 3 | 283 | - |
| `enforcement` | 1 / 3 | 17 / 18 | 617 | hub |
| `enforcement_policy` | 1 / 1 | 5 / 10 | 298 | hub |
| `enforcement_status` | 1 / 1 | 1 / 1 | 51 | - |
| `git_config` | 2 / 2 | 2 / 2 | 253 | - |
| `git_state` | 3 / 3 | 7 / 7 | 479 | - |
| `guard` | 14 / 17 | 23 / 30 | 319 | hub |
| `guard_analysis` | 2 / 6 | 3 / 20 | 338 | hub |
| `guard_checks` | 3 / 3 | 4 / 4 | 130 | - |
| `guard_sync` | 1 / 1 | 1 / 2 | 86 | - |
| `team` | 0 / 0 | 4 / 5 | 497 | hub |
| `team_records` | 1 / 1 | 0 / 0 | 116 | - |

### foundation (42)

| Module | in | out | Lines | Role |
|---|---:|---:|---:|---|
| `_version` | 3 / 6 | 0 / 0 | 4 | leaf |
| `budgets` | 27 / 32 | 2 / 2 | 601 | leaf |
| `build_file_patterns` | 7 / 9 | 0 / 0 | 81 | leaf |
| `cache_keys` | 1 / 1 | 2 / 2 | 178 | - |
| `children` | 13 / 14 | 1 / 1 | 590 | leaf |
| `cycle_search` | 5 / 8 | 0 / 0 | 221 | leaf |
| `derived` | 3 / 3 | 0 / 1 | 145 | leaf |
| `detected_by_files` | 1 / 1 | 5 / 5 | 105 | - |
| `detected_languages` | 3 / 6 | 6 / 6 | 340 | - |
| `detection` | 3 / 5 | 5 / 5 | 547 | - |
| `file_view` | 2 / 2 | 0 / 0 | 114 | - |
| `git_runs` | 8 / 9 | 3 / 3 | 370 | - |
| `gitignore` | 3 / 11 | 4 / 4 | 477 | hub |
| `gitignore_patterns` | 1 / 1 | 2 / 2 | 387 | hub |
| `gitignore_sets` | 1 / 1 | 1 / 1 | 127 | - |
| `globs` | 9 / 9 | 0 / 0 | 387 | leaf |
| `host` | 1 / 1 | 1 / 2 | 566 | - |
| `host_programs` | 3 / 4 | 0 / 0 | 81 | leaf |
| `json_schema_subset` | 2 / 2 | 0 / 0 | 166 | - |
| `jvm_detection` | 3 / 3 | 4 / 4 | 292 | - |
| `language_checks` | 15 / 18 | 1 / 1 | 344 | leaf |
| `language_suffixes` | 6 / 6 | 0 / 0 | 61 | leaf |
| `language_table` | 56 / 65 | 1 / 1 | 813 | leaf |
| `languages` | 73 / 98 | 2 / 3 | 283 | hub |
| `log` | 23 / 38 | 1 / 1 | 222 | leaf |
| `parse_isolation` | 3 / 6 | 4 / 5 | 391 | hub |
| `prescreen` | 1 / 1 | 2 / 2 | 276 | hub |
| `project_paths` | 23 / 23 | 0 / 0 | 124 | leaf |
| `project_place` | 15 / 19 | 1 / 1 | 121 | leaf |
| `project_roots` | 5 / 7 | 7 / 7 | 324 | - |
| `python_syntax` | 6 / 6 | 2 / 2 | 526 | leaf |
| `repository_files` | 42 / 51 | 4 / 4 | 677 | - |
| `result_notes` | 24 / 28 | 1 / 1 | 329 | leaf |
| `safe_io` | 32 / 34 | 0 / 0 | 589 | leaf |
| `source_links` | 5 / 8 | 2 / 2 | 153 | leaf |
| `source_walk` | 23 / 46 | 8 / 8 | 608 | hub |
| `source_walk_r` | 1 / 1 | 0 / 0 | 50 | - |
| `thread_mask` | 5 / 6 | 0 / 0 | 28 | leaf |
| `unsearchable` | 27 / 52 | 2 / 3 | 597 | - |
| `utils` | 65 / 77 | 11 / 12 | 497 | hub |
| `visible` | 68 / 95 | 0 / 0 | 421 | leaf |
| `yaml_reading` | 1 / 6 | 2 / 2 | 190 | leaf |

### check_base (12)

| Module | in | out | Lines | Role |
|---|---:|---:|---:|---|
| `checkers/base` | 72 / 91 | 13 / 20 | 513 | hub |
| `checkers/family_test_rules` | 3 / 3 | 1 / 2 | 103 | leaf |
| `checkers/js_source` | 2 / 4 | 2 / 2 | 159 | leaf |
| `checkers/nesting` | 0 / 1 | 0 / 0 | 62 | - |
| `checkers/path_globs` | 9 / 16 | 1 / 2 | 416 | leaf |
| `checkers/python_source` | 1 / 1 | 3 / 3 | 144 | hub |
| `checkers/size` | 9 / 18 | 4 / 5 | 445 | - |
| `config_form` | 6 / 8 | 1 / 1 | 47 | leaf |
| `config_keys` | 46 / 57 | 3 / 4 | 776 | hub |
| `config_keys_instructions` | 1 / 1 | 0 / 0 | 85 | - |
| `config_own_keys` | 13 / 15 | 0 / 0 | 42 | leaf |
| `config_r` | 1 / 6 | 2 / 3 | 186 | - |

### checks (44)

| Module | in | out | Lines | Role |
|---|---:|---:|---:|---|
| `checkers/coverage` | 2 / 3 | 14 / 16 | 495 | hub |
| `checkers/coverage_languages` | 1 / 1 | 8 / 17 | 363 | hub |
| `checkers/coverage_owner` | 1 / 1 | 4 / 4 | 60 | - |
| `checkers/coverage_r` | 1 / 1 | 1 / 1 | 91 | hub |
| `checkers/coverage_rules` | 4 / 5 | 4 / 9 | 405 | hub |
| `checkers/coverage_walk` | 1 / 1 | 8 / 8 | 80 | - |
| `checkers/dangerous_calls/common` | 8 / 9 | 0 / 0 | 237 | leaf |
| `checkers/dangerous_calls/cpp` | 1 / 1 | 4 / 8 | 265 | hub |
| `checkers/dangerous_calls/cpp_values` | 1 / 1 | 0 / 0 | 341 | - |
| `checkers/dangerous_calls/csharp` | 1 / 1 | 3 / 7 | 390 | hub |
| `checkers/dangerous_calls/csharp_values` | 1 / 1 | 0 / 0 | 156 | - |
| `checkers/dangerous_calls/go_jvm` | 1 / 1 | 3 / 7 | 252 | - |
| `checkers/dangerous_calls/js` | 1 / 1 | 2 / 2 | 151 | - |
| `checkers/dangerous_calls/local_values` | 0 / 0 | 1 / 1 | 558 | - |
| `checkers/dangerous_calls/php` | 1 / 1 | 2 / 4 | 213 | - |
| `checkers/dangerous_calls/python` | 1 / 1 | 2 / 2 | 1219 | - |
| `checkers/dangerous_calls/r` | 1 / 1 | 2 / 5 | 320 | - |
| `checkers/dangerous_calls/rust` | 1 / 1 | 2 / 5 | 289 | - |
| `checkers/dangerous_calls/swift` | 1 / 1 | 3 / 6 | 453 | hub |
| `checkers/dangerous_calls/swift_values` | 1 / 1 | 0 / 0 | 129 | - |
| `checkers/dependency` | 3 / 9 | 9 / 12 | 453 | hub |
| `checkers/dependency_classify` | 1 / 1 | 6 / 8 | 642 | - |
| `checkers/dependency_context` | 2 / 2 | 2 / 3 | 120 | - |
| `checkers/dependency_languages` | 1 / 1 | 1 / 13 | 365 | hub |
| `checkers/dependency_packages` | 1 / 1 | 2 / 4 | 277 | - |
| `checkers/duplication` | 5 / 5 | 11 / 15 | 501 | hub |
| `checkers/duplication_content` | 1 / 1 | 4 / 17 | 286 | hub |
| `checkers/duplication_families` | 1 / 2 | 2 / 16 | 488 | hub |
| `checkers/duplication_keys` | 3 / 3 | 1 / 5 | 355 | - |
| `checkers/duplication_tables` | 1 / 1 | 5 / 7 | 317 | hub |
| `checkers/layer_pair` | 3 / 4 | 2 / 2 | 64 | leaf |
| `checkers/naming` | 1 / 14 | 7 / 8 | 372 | hub |
| `checkers/naming_languages` | 3 / 4 | 1 / 10 | 518 | hub |
| `checkers/naming_overrides` | 1 / 1 | 1 / 1 | 80 | - |
| `checkers/naming_r` | 2 / 4 | 3 / 7 | 290 | - |
| `checkers/package_names` | 6 / 8 | 4 / 4 | 388 | - |
| `checkers/patterns` | 2 / 6 | 18 / 18 | 245 | hub |
| `checkers/project_tests` | 0 / 3 | 2 / 5 | 95 | - |
| `checkers/r_globals` | 0 / 1 | 2 / 6 | 293 | - |
| `checkers/r_structure` | 0 / 4 | 3 / 14 | 466 | hub |
| `checkers/r_targets` | 0 / 1 | 1 / 1 | 97 | - |
| `checkers/regex_probe` | 1 / 3 | 1 / 5 | 903 | - |
| `checkers/stated_imports` | 1 / 7 | 6 / 8 | 256 | - |
| `checkers/unused_imports` | 1 / 1 | 3 / 3 | 212 | - |

### engine (115)

| Module | in | out | Lines | Role |
|---|---:|---:|---:|---|
| `baseline` | 15 / 22 | 7 / 18 | 742 | hub |
| `baseline_file` | 2 / 2 | 1 / 6 | 302 | - |
| `checker` | 4 / 4 | 6 / 6 | 15 | - |
| `config` | 7 / 14 | 12 / 18 | 476 | hub |
| `config_class_methods` | 1 / 9 | 2 / 6 | 170 | - |
| `config_deprecated` | 0 / 3 | 1 / 1 | 72 | leaf |
| `config_deviations` | 2 / 4 | 8 / 22 | 313 | hub |
| `config_enforcement` | 8 / 18 | 3 / 9 | 582 | hub |
| `config_enforcement_keys` | 1 / 4 | 3 / 8 | 230 | - |
| `config_exemptions` | 2 / 7 | 5 / 6 | 144 | - |
| `config_fallback` | 1 / 1 | 0 / 16 | 115 | hub |
| `config_family` | 4 / 18 | 6 / 15 | 824 | hub |
| `config_family_files` | 1 / 3 | 6 / 6 | 166 | - |
| `config_family_levels` | 3 / 7 | 3 / 4 | 144 | - |
| `config_files` | 6 / 21 | 3 / 7 | 205 | - |
| `config_infer` | 1 / 4 | 6 / 24 | 877 | hub |
| `config_infer_families` | 0 / 8 | 3 / 12 | 276 | hub |
| `config_infer_sentences` | 1 / 2 | 0 / 0 | 97 | - |
| `config_layers` | 1 / 3 | 4 / 5 | 184 | - |
| `config_lint` | 2 / 3 | 7 / 33 | 522 | hub |
| `config_lint_coverage` | 0 / 1 | 1 / 3 | 64 | - |
| `config_lint_detection` | 0 / 1 | 3 / 3 | 52 | - |
| `config_lint_enforcement` | 0 / 1 | 2 / 5 | 59 | - |
| `config_lint_exemptions` | 0 / 1 | 2 / 5 | 36 | - |
| `config_lint_families` | 1 / 2 | 1 / 14 | 333 | hub |
| `config_lint_globs` | 4 / 4 | 2 / 2 | 82 | leaf |
| `config_lint_languages` | 0 / 1 | 5 / 10 | 177 | hub |
| `config_lint_layers` | 2 / 2 | 4 / 6 | 94 | - |
| `config_lint_nesting` | 0 / 1 | 1 / 1 | 41 | - |
| `config_lint_overrides` | 0 / 1 | 7 / 8 | 102 | - |
| `config_lint_problems` | 2 / 3 | 1 / 4 | 103 | - |
| `config_lint_schema_copies` | 0 / 1 | 3 / 3 | 39 | - |
| `config_lint_scope` | 0 / 1 | 2 / 4 | 86 | - |
| `config_lint_second_opinion` | 0 / 1 | 2 / 3 | 76 | - |
| `config_lists` | 4 / 4 | 3 / 3 | 150 | - |
| `config_loaded_files` | 5 / 11 | 5 / 6 | 351 | hub |
| `config_naming` | 0 / 2 | 1 / 2 | 36 | - |
| `config_normalize` | 1 / 3 | 6 / 22 | 532 | hub |
| `config_not_read` | 7 / 20 | 2 / 6 | 380 | - |
| `config_override_bases` | 1 / 3 | 2 / 5 | 122 | - |
| `config_overrides` | 3 / 11 | 4 / 8 | 225 | hub |
| `config_path_rules` | 1 / 5 | 4 / 11 | 158 | hub |
| `config_proposal_cover` | 1 / 1 | 1 / 1 | 135 | - |
| `config_proposal_globs` | 1 / 1 | 2 / 2 | 55 | - |
| `config_proposal_marks` | 1 / 1 | 1 / 6 | 183 | - |
| `config_proposal_names` | 0 / 2 | 7 / 14 | 306 | hub |
| `config_proposals` | 0 / 3 | 5 / 12 | 368 | hub |
| `config_python_start` | 0 / 6 | 4 / 7 | 200 | - |
| `config_reach` | 3 / 5 | 1 / 5 | 88 | - |
| `config_renamed` | 0 / 7 | 1 / 2 | 114 | leaf |
| `config_schema` | 2 / 3 | 5 / 9 | 265 | - |
| `config_schema_kinds` | 1 / 1 | 2 / 12 | 353 | hub |
| `config_scope` | 3 / 8 | 1 / 4 | 253 | - |
| `config_second_opinion` | 2 / 9 | 1 / 2 | 178 | leaf |
| `config_size` | 1 / 5 | 4 / 5 | 253 | hub |
| `config_size_block` | 1 / 6 | 2 / 3 | 287 | - |
| `config_sources` | 4 / 5 | 1 / 2 | 117 | leaf |
| `config_unread_directories` | 0 / 1 | 1 / 7 | 127 | - |
| `config_version` | 1 / 1 | 2 / 3 | 40 | - |
| `core` | 6 / 7 | 29 / 35 | 742 | hub |
| `core_analysis_mode` | 0 / 6 | 1 / 6 | 95 | - |
| `core_baseline` | 1 / 2 | 3 / 15 | 313 | hub |
| `core_class_methods` | 0 / 5 | 6 / 11 | 123 | hub |
| `core_cycles` | 3 / 5 | 13 / 15 | 1087 | hub |
| `core_directory` | 6 / 9 | 7 / 17 | 388 | hub |
| `core_directory_counts` | 5 / 5 | 4 / 8 | 157 | - |
| `core_directory_listing` | 2 / 6 | 5 / 5 | 105 | - |
| `core_directory_summary` | 4 / 4 | 4 / 14 | 264 | hub |
| `core_families` | 1 / 1 | 7 / 17 | 235 | hub |
| `core_findings` | 25 / 28 | 1 / 4 | 356 | - |
| `core_findings_facts` | 0 / 0 | 1 / 1 | 47 | - |
| `core_findings_texts` | 3 / 3 | 4 / 4 | 321 | - |
| `core_function_shapes` | 0 / 2 | 9 / 12 | 397 | hub |
| `core_language_matrix` | 0 / 0 | 4 / 4 | 188 | - |
| `core_language_notes` | 0 / 5 | 3 / 6 | 229 | - |
| `core_languages` | 1 / 1 | 11 / 16 | 263 | hub |
| `core_naming` | 1 / 1 | 5 / 6 | 89 | - |
| `core_not_checked` | 7 / 11 | 2 / 9 | 257 | - |
| `core_person_outputs` | 0 / 0 | 1 / 1 | 365 | - |
| `core_report` | 5 / 6 | 7 / 14 | 357 | hub |
| `core_result_facts` | 0 / 0 | 1 / 1 | 95 | - |
| `core_result_fields` | 5 / 6 | 1 / 1 | 475 | leaf |
| `core_result_json` | 10 / 13 | 3 / 8 | 673 | - |
| `core_result_kinds` | 1 / 2 | 0 / 0 | 52 | - |
| `core_result_layouts` | 3 / 3 | 0 / 0 | 467 | leaf |
| `core_result_schema` | 2 / 2 | 3 / 3 | 147 | - |
| `core_result_written` | 0 / 1 | 3 / 3 | 57 | - |
| `core_road` | 4 / 4 | 3 / 3 | 26 | - |
| `core_rules_file` | 9 / 14 | 3 / 8 | 278 | hub |
| `core_scope` | 4 / 9 | 9 / 10 | 413 | hub |
| `core_score` | 4 / 7 | 4 / 4 | 164 | - |
| `core_second_opinion` | 7 / 16 | 4 / 12 | 538 | hub |
| `core_second_opinion_answer` | 0 / 1 | 2 / 2 | 163 | - |
| `core_second_opinion_closed` | 3 / 7 | 2 / 4 | 538 | - |
| `core_second_opinion_exports` | 0 / 2 | 7 / 8 | 59 | - |
| `core_second_opinion_host` | 5 / 6 | 1 / 8 | 454 | - |
| `core_second_opinion_lines` | 0 / 1 | 3 / 5 | 163 | - |
| `core_second_opinion_reasons` | 1 / 4 | 1 / 1 | 86 | leaf |
| `core_second_opinion_run` | 0 / 3 | 4 / 6 | 246 | hub |
| `core_second_opinion_run_tree` | 1 / 1 | 1 / 1 | 185 | - |
| `core_shapes_python` | 1 / 1 | 0 / 1 | 63 | - |
| `core_shapes_swift` | 1 / 1 | 3 / 3 | 135 | hub |
| `core_skips` | 2 / 2 | 15 / 25 | 443 | hub |
| `core_stated_cycles` | 1 / 2 | 4 / 4 | 81 | - |
| `core_unclosed` | 2 / 2 | 8 / 11 | 218 | hub |
| `dep_graph` | 0 / 1 | 8 / 10 | 286 | hub |
| `layer_graph_infer` | 5 / 8 | 6 / 10 | 381 | hub |
| `layer_graph_units` | 1 / 3 | 0 / 8 | 273 | - |
| `layer_subprojects` | 0 / 4 | 1 / 6 | 180 | - |
| `rule_templates_frameworks` | 1 / 3 | 0 / 2 | 330 | leaf |
| `rule_templates_r` | 1 / 3 | 0 / 1 | 126 | leaf |
| `rule_templates_tables` | 3 / 3 | 3 / 5 | 145 | - |
| `rule_ui` | 1 / 6 | 8 / 17 | 518 | hub |
| `skip_notes` | 8 / 16 | 6 / 6 | 507 | hub |
| `trend` | 4 / 5 | 6 / 8 | 546 | - |

### scan (45)

| Module | in | out | Lines | Role |
|---|---:|---:|---:|---|
| `content_hash` | 2 / 5 | 8 / 11 | 536 | hub |
| `file_info` | 16 / 16 | 2 / 2 | 526 | leaf |
| `go_symbols` | 0 / 6 | 4 / 4 | 143 | - |
| `graph_json` | 8 / 9 | 8 / 10 | 577 | hub |
| `graph_json_format` | 2 / 2 | 0 / 0 | 46 | - |
| `graph_json_schema` | 1 / 1 | 0 / 0 | 116 | - |
| `graph_validate` | 1 / 1 | 8 / 8 | 250 | - |
| `incremental` | 1 / 1 | 6 / 6 | 394 | - |
| `js_scan` | 1 / 2 | 1 / 2 | 156 | - |
| `jvm_packages` | 2 / 2 | 3 / 3 | 228 | - |
| `parallel` | 2 / 2 | 4 / 5 | 335 | - |
| `project_map` | 1 / 1 | 19 / 24 | 519 | hub |
| `python_scan` | 2 / 2 | 4 / 4 | 224 | - |
| `resolution` | 7 / 15 | 15 / 18 | 680 | hub |
| `rust_cycles` | 1 / 3 | 2 / 3 | 236 | - |
| `scan_cache` | 2 / 2 | 6 / 10 | 423 | hub |
| `scan_entries/cpp` | 1 / 1 | 5 / 5 | 95 | - |
| `scan_entries/csharp` | 1 / 1 | 3 / 3 | 70 | - |
| `scan_entries/go` | 1 / 1 | 6 / 6 | 209 | - |
| `scan_entries/jvm` | 1 / 1 | 3 / 3 | 69 | - |
| `scan_entries/php` | 1 / 1 | 2 / 2 | 68 | - |
| `scan_entries/r` | 1 / 1 | 4 / 4 | 83 | - |
| `scan_entries/rust` | 1 / 1 | 2 / 2 | 139 | - |
| `scan_entries/swift` | 1 / 1 | 2 / 2 | 69 | - |
| `scan_links` | 2 / 3 | 3 / 3 | 61 | - |
| `scanner` | 10 / 21 | 30 / 31 | 519 | hub |
| `scanning` | 1 / 5 | 13 / 15 | 443 | hub |
| `subprojects` | 2 / 3 | 5 / 6 | 379 | hub |
| `sync` | 8 / 15 | 9 / 10 | 547 | hub |
| `sync_graph` | 1 / 2 | 3 / 6 | 298 | - |
| `tree_sitter_parser` | 6 / 14 | 11 / 12 | 530 | hub |
| `ts_class_report` | 0 / 2 | 6 / 6 | 117 | - |
| `ts_class_walk` | 2 / 2 | 2 / 3 | 216 | - |
| `ts_cpp_names` | 1 / 1 | 1 / 2 | 111 | - |
| `ts_directives` | 2 / 2 | 5 / 5 | 202 | - |
| `ts_extract` | 2 / 2 | 2 / 3 | 327 | - |
| `ts_kinds` | 3 / 3 | 3 / 3 | 342 | - |
| `ts_kinds_js` | 1 / 1 | 1 / 1 | 254 | - |
| `ts_languages` | 10 / 10 | 1 / 4 | 430 | - |
| `ts_nesting` | 4 / 4 | 1 / 1 | 178 | leaf |
| `ts_report` | 2 / 2 | 4 / 6 | 247 | - |
| `ts_visit` | 2 / 2 | 5 / 6 | 470 | - |
| `ts_worker` | 3 / 4 | 5 / 6 | 521 | hub |
| `ts_worker_io` | 2 / 6 | 2 / 3 | 294 | hub |
| `visualization` | 5 / 8 | 1 / 1 | 490 | leaf |

### languages (96)

| Module | in | out | Lines | Role |
|---|---:|---:|---:|---|
| `bracket_pairs` | 2 / 2 | 0 / 0 | 45 | - |
| `c_family` | 4 / 5 | 3 / 3 | 263 | hub |
| `c_family_syntax` | 1 / 1 | 1 / 1 | 257 | - |
| `cargo_toml` | 1 / 1 | 1 / 1 | 345 | - |
| `content_keywords` | 1 / 1 | 2 / 2 | 76 | - |
| `cpp_commands` | 1 / 1 | 1 / 1 | 216 | - |
| `cpp_cycles` | 1 / 3 | 2 / 4 | 199 | - |
| `cpp_declarators` | 5 / 5 | 2 / 2 | 147 | leaf |
| `cpp_files` | 2 / 3 | 3 / 4 | 265 | - |
| `cpp_gates` | 4 / 5 | 1 / 1 | 215 | leaf |
| `cpp_index` | 3 / 3 | 2 / 4 | 436 | - |
| `cpp_measure` | 4 / 4 | 3 / 3 | 186 | - |
| `cpp_projects` | 4 / 9 | 11 / 12 | 428 | hub |
| `cpp_records` | 8 / 8 | 0 / 0 | 113 | leaf |
| `cpp_symbols` | 5 / 18 | 13 / 13 | 277 | hub |
| `cpp_walk` | 1 / 1 | 6 / 6 | 88 | hub |
| `cpp_walk_directives` | 3 / 3 | 4 / 4 | 297 | hub |
| `cpp_walk_functions` | 3 / 3 | 4 / 4 | 386 | hub |
| `cpp_walk_heads` | 2 / 2 | 6 / 6 | 281 | hub |
| `cpp_walk_scan` | 5 / 5 | 3 / 3 | 190 | hub |
| `cpp_walk_state` | 6 / 6 | 3 / 3 | 143 | - |
| `cpp_walk_types` | 3 / 3 | 6 / 6 | 343 | hub |
| `csharp_index` | 1 / 1 | 4 / 4 | 178 | hub |
| `csharp_projects` | 3 / 8 | 7 / 7 | 482 | hub |
| `csharp_records` | 2 / 2 | 0 / 0 | 99 | - |
| `csharp_references` | 1 / 1 | 3 / 3 | 83 | - |
| `csharp_resolve` | 2 / 2 | 1 / 1 | 460 | - |
| `csharp_suppressions` | 2 / 2 | 2 / 2 | 72 | - |
| `csharp_symbols` | 4 / 12 | 7 / 7 | 197 | hub |
| `csharp_syntax` | 5 / 5 | 2 / 2 | 477 | hub, leaf |
| `csharp_walk` | 3 / 3 | 4 / 4 | 486 | hub |
| `go_modules` | 4 / 5 | 2 / 2 | 345 | leaf |
| `js_aliases` | 1 / 3 | 4 / 4 | 494 | - |
| `js_closure` | 1 / 1 | 1 / 1 | 146 | - |
| `js_masking` | 9 / 14 | 0 / 0 | 374 | leaf |
| `js_workspaces` | 1 / 3 | 6 / 8 | 444 | hub |
| `jvm_builds` | 3 / 3 | 1 / 1 | 119 | leaf |
| `jvm_symbols` | 2 / 9 | 4 / 4 | 242 | hub |
| `kotlin_symbols` | 1 / 3 | 1 / 1 | 541 | leaf |
| `masking_cpp` | 1 / 1 | 1 / 1 | 379 | - |
| `masking_csharp` | 1 / 1 | 1 / 1 | 357 | - |
| `masking_jvm_php` | 1 / 1 | 1 / 1 | 505 | - |
| `masking_lexicon` | 9 / 9 | 0 / 0 | 446 | leaf |
| `masking_r` | 5 / 10 | 2 / 2 | 240 | leaf |
| `masking_swift` | 1 / 1 | 1 / 1 | 296 | - |
| `masking_translation` | 4 / 5 | 0 / 0 | 100 | leaf |
| `msbuild` | 1 / 1 | 1 / 1 | 265 | - |
| `php_composer` | 2 / 2 | 3 / 3 | 399 | - |
| `php_guards` | 2 / 2 | 1 / 1 | 103 | - |
| `php_packages` | 2 / 5 | 5 / 5 | 375 | hub |
| `php_symbols` | 4 / 12 | 5 / 5 | 137 | hub |
| `php_syntax` | 4 / 7 | 1 / 1 | 331 | hub, leaf |
| `php_visibility` | 1 / 1 | 2 / 2 | 126 | - |
| `php_walk` | 1 / 1 | 4 / 4 | 424 | hub |
| `plain_symbols` | 2 / 2 | 0 / 0 | 44 | - |
| `python_places` | 1 / 2 | 0 / 0 | 382 | - |
| `r_calls` | 1 / 1 | 1 / 1 | 391 | - |
| `r_frames` | 1 / 1 | 1 / 1 | 366 | - |
| `r_manifests` | 1 / 1 | 8 / 10 | 599 | hub |
| `r_names` | 0 / 3 | 0 / 0 | 298 | leaf |
| `r_packages` | 4 / 13 | 3 / 3 | 453 | hub |
| `r_reader` | 1 / 1 | 4 / 4 | 291 | hub |
| `r_records` | 7 / 7 | 0 / 0 | 169 | leaf |
| `r_resolve` | 1 / 1 | 1 / 1 | 363 | - |
| `r_symbols` | 1 / 13 | 3 / 3 | 169 | hub |
| `repository_regex` | 1 / 2 | 2 / 4 | 641 | - |
| `rust_ancestor_globs` | 1 / 1 | 3 / 3 | 430 | - |
| `rust_ancestor_names` | 1 / 1 | 1 / 1 | 122 | - |
| `rust_attributes` | 2 / 2 | 2 / 2 | 214 | - |
| `rust_cfg` | 3 / 3 | 1 / 1 | 157 | leaf |
| `rust_crates` | 2 / 5 | 6 / 6 | 438 | hub |
| `rust_entries` | 3 / 3 | 0 / 0 | 108 | leaf |
| `rust_globs` | 1 / 3 | 1 / 1 | 382 | leaf |
| `rust_lints` | 1 / 1 | 5 / 5 | 399 | - |
| `rust_module_index` | 3 / 3 | 4 / 4 | 501 | hub |
| `rust_symbols` | 6 / 15 | 6 / 6 | 182 | hub |
| `rust_syntax` | 2 / 2 | 1 / 1 | 257 | - |
| `rust_walk` | 2 / 2 | 5 / 5 | 448 | hub |
| `source_closure` | 1 / 1 | 6 / 6 | 214 | - |
| `source_decoding` | 12 / 14 | 3 / 6 | 436 | - |
| `source_extensions` | 2 / 5 | 3 / 3 | 93 | - |
| `source_masking` | 36 / 46 | 7 / 7 | 346 | hub |
| `swift_heads` | 2 / 2 | 2 / 2 | 355 | - |
| `swift_index` | 1 / 1 | 4 / 4 | 350 | hub |
| `swift_index_links` | 3 / 3 | 1 / 1 | 478 | leaf |
| `swift_index_modules` | 1 / 1 | 3 / 3 | 299 | - |
| `swift_manifest` | 2 / 2 | 3 / 3 | 461 | - |
| `swift_package_files` | 4 / 4 | 8 / 8 | 411 | - |
| `swift_packages` | 2 / 7 | 10 / 10 | 487 | hub |
| `swift_pbxproj` | 1 / 1 | 0 / 0 | 214 | - |
| `swift_records` | 5 / 5 | 1 / 1 | 139 | leaf |
| `swift_references` | 1 / 1 | 1 / 1 | 249 | - |
| `swift_symbols` | 6 / 15 | 7 / 7 | 448 | hub |
| `swift_tokens` | 3 / 3 | 0 / 0 | 91 | leaf |
| `swift_walk` | 2 / 2 | 4 / 4 | 454 | hub |
| `swift_xcode` | 2 / 2 | 3 / 3 | 393 | hub |

