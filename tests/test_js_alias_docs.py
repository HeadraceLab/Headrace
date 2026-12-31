"""The documents on JS/TS import aliases, each statement held to the program (design of the JS/TS import aliases,
section 5 "Documents"; the lead's rulings of section 8: aliases before workspace names, a generated configuration read
when it is there, referenced configurations together with the first winning, bundler-only aliases not read and the
documents saying where to write them, baseUrl read, the switch scan.js_aliases of answer 38; where the rule departs
from the compiler on purpose, the documents state it as the rule Headrace follows)."""
from pathlib import Path

import _changelog
from headrace import js_aliases
from headrace.config_keys import KEY_PATHS
from headrace.js_aliases import CONFIGURATION_FILES, MAX_CHAIN
from headrace.source_walk import is_configuration_name

ROOT = Path(__file__).resolve().parent.parent


def _text(*parts) -> str:
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


def _step() -> str:
    """The item of CONFIG.md's section 2, step 1, that gives the alias rule"""
    return next(line for line in _text("CONFIG.md").splitlines()
                if line.startswith("   - JS/TS imports through the aliases the project declares resolve"))


def test_config_md_gives_the_configuration_of_a_file_and_its_reading_as_the_reader_does():
    step = _step()
    assert all(f"`{name}`" in step for name in CONFIGURATION_FILES)
    assert "(both in one directory: `tsconfig.json`)" in step and CONFIGURATION_FILES[0] == "tsconfig.json"
    assert "a nearer configuration without aliases ends the search" in step
    assert "a chain reads at most 16 distinct files, each once however many entries name it" in step
    assert "a warning names the first file the limit leaves unread" in step and MAX_CHAIN == 16
    assert "larger than 1 MB" in step and js_aliases._MAX_CONFIGURATION_BYTES == 1 << 20
    assert "with `//` and `/* */` comments, a comma before `}` or `]`, and a byte order mark" in step


def test_config_md_states_the_rulings():
    step = _step()
    # ruling 1, in the workspace item too
    assert "before the workspace names of the next item" in step
    assert "with one exception, the project's own aliases (the previous item), which come first" in _text("CONFIG.md")
    # ruling 2
    assert "is read when it is there" in step and "once the framework's prepare step has run" in step
    assert "a relative `extends` that names no file is logged as a warning" in step
    # ruling 3
    assert "takes the referenced configurations together, in written order" in step and "the first wins" in step
    # ruling 4
    assert "Aliases that only a bundler declares" in step
    assert "write such an alias in `jsconfig.json` or `tsconfig.json` as well" in step
    # ruling 5 and the departures from the compiler, stated as Headrace's own rule
    assert "(c) `baseUrl`: the import below it" in step
    assert "This is the rule Headrace follows, and no compiler is run" in step
    # ruling 6 (no key) is replaced by the designer's answer 38 of 2026-11-27: one key, scan.js_aliases
    assert [path for path in KEY_PATHS if "alias" in path] == ["scan.js_aliases"]


def test_config_md_s_step_2_forbidden_packages_and_section_13_name_what_the_program_does():
    config = _text("CONFIG.md")
    assert "A JS/TS import that an alias reads and that reaches no scanned file is judged the same way" in config
    assert "counts for this only when the import's first segment is a directory or file of that base" in config
    assert "an import that a JS/TS alias reads (`@/lib/db`, `components/Button` below a `baseUrl`) is judged here as " \
           "it is written" in config
    assert "`tsconfig.json`), and `jsconfig.json`." in config and is_configuration_name("jsconfig.json")


def test_the_readme_api_graph_json_and_changelog_name_the_aliases():
    assert "JS/TS import aliases (`tsconfig.json` or `jsconfig.json` `paths` and `baseUrl`, `package.json` " \
           "`imports`)" in _text("docs/GUIDE.md")
    assert "The import aliases a project declares are followed the same way, whatever `scan.js_workspaces` says, before " \
           "the workspace names" in \
        _text("docs/GUIDE.md")
    assert "`js_aliases` is the alias model of the scanned JS/TS files" in _text("docs", "API.md")
    assert "a JS/TS import through an alias whose targets name no scanned file" in _text("docs", "GRAPH_JSON.md")
    changelog = _changelog.section("internal 0.1.3")
    assert "- JavaScript/TypeScript import aliases:" in changelog and "New module `headrace.js_aliases`" in changelog


# AZL-68: the generators' files as the generators write them today (Nuxt 4.7.0, SvelteKit 3.4.1; the fixtures of
# tests/fixtures/js_generators/, reports/js-aliases-generators-report.md), in the four places that name them
NUXT_REFERENCED = tuple(f".nuxt/tsconfig.{name}.json" for name in ("app", "server", "shared", "node"))
OLD_EXAMPLES = (".nuxt/tsconfig.json`", ".svelte-kit/tsconfig.json", "nuxi prepare", "svelte-kit sync",
                "Nuxt and SvelteKit write the file they extend")


def _fixture(generator, name):
    from headrace.js_aliases import parse_lenient_json
    return parse_lenient_json(_text("tests", "fixtures", "js_generators", generator, name))


def test_the_generators_write_what_the_documents_say():
    nuxt = _fixture("nuxt", "tsconfig.json")
    assert nuxt["files"] == [] and tuple(item["path"] for item in nuxt["references"]) == tuple(
        f"./{path}" for path in NUXT_REFERENCED)
    assert _fixture("sveltekit", "tsconfig.json")["extends"] == "$app/tsconfig"
    assert "#lib" in _fixture("sveltekit", "package.json")["imports"]


def test_the_four_places_name_the_generators_files_of_today():
    referenced = ", ".join(f"`{path}`" for path in NUXT_REFERENCED[:3]) + f", and `{NUXT_REFERENCED[3]}`"
    readme, config = _text("docs/GUIDE.md"), _step()
    changelog = _changelog.section("internal 0.1.3")
    assert f"such as the {referenced} that a Nuxt project's `tsconfig.json` references)" in readme
    assert "the `imports` of its `package.json` (`#name`, such as SvelteKit's `#lib`)" in readme
    assert f"for a solution configuration such as `create-vue` and Nuxt write, the configurations its `references` " \
           f"name, together in written order, Nuxt's generated {referenced} among them)" in changelog
    assert "for a `#name`, such as SvelteKit's `#lib`." in changelog
    assert f"such as the {referenced} that a Nuxt project's `tsconfig.json` references (it lists `files: []` and " \
           "these four `references`), is read when it is there" in config
    assert "a reference that names no file gives nothing" in config
    assert "A SvelteKit project's `tsconfig.json` extends the package `$app/tsconfig`, which is not read, and " \
           "SvelteKit declares its `#lib` alias in the `imports` of `package.json`, which step (b) below " \
           "reads." in config
    docstring = " ".join(js_aliases.__doc__.split())
    assert "a reference that names no file gives nothing, without a warning, such as the " \
           ".nuxt/tsconfig.{app,server,shared,node}.json a Nuxt project's tsconfig.json references before Nuxt's " \
           "prepare step has run (read when they are there" in docstring
    assert "a package name is not read (SvelteKit's $app/tsconfig, whose #lib alias is in package.json imports, " \
           "step 2)" in docstring
    for text in (readme, config, changelog, docstring):
        assert [old for old in OLD_EXAMPLES if old in text] == []
