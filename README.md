<img src="docs/assets/headrace-logo-horizontal.svg" alt="Headrace" width="220">

# Headrace

**An architecture firewall for AI-assisted coding: let the agent write as fast as it likes, and the architecture stays in shape.**

Headrace is a code architecture checker: based on the rules file in your project, it checks layer dependencies, naming, duplicate function names, file size (lines), and whether each source file has a corresponding test file. It provides a command line, an MCP server (stdio), and a Python API. Linters check syntax and style; Headrace checks project-level architecture rules. Headrace checks those rules while the agent writes: through MCP before the file is written, and again with the pre-commit hook and `headrace check` in CI.

## Four core values

- **A pre-write firewall: the agent's brake, not the reviewer's burden.** Through the `safe_write` MCP tool, Headrace checks code before it is written: content that fails the check is not written, and the agent gets back the risk score and the list of violations, each with a message and, where available, a fix suggestion. The agent can fix the code and write again in the same turn, without waiting for a reviewer.

- **Deterministic verdicts.** No LLM calls, no network access, no API keys: every check of Headrace's built-in engine is deterministic static analysis on your machine. A file that passes today does not fail tomorrow because a model changed its mind.

- **Architecture as code: one set of rules for every session.** The architecture boundaries live in one set of rules, `.headrace/rules.yaml`, committed, reviewed and evolved together with the code. The command line, the pre-commit hook, the MCP tools that check a file and the Python API share one risk score and one pass threshold, so a new team member, a long-time maintainer and any number of parallel agents converge on the same standard.

- **Lightweight, and built for untrusted code.** Checking a file takes milliseconds. No Git history needed: works on new projects, shallow clones and exported source trees. Isolated parsing of untrusted source: known pathological Python input is rejected by a linear pre-screen or parsed first in a subprocess with time and memory limits. The only required runtime dependency is PyYAML.

## What Headrace checks

| Check | The incident it stops |
| :--- | :--- |
| **Layer dependencies** | A view imports a repository, a service imports a view: each import is resolved to a file in the project and matched against the `layers` of the rules file |
| **Dependency cycles** | An import that makes two files depend on each other: a check of code about to be written records a `dependency_cycle` finding when the write would close a circular dependency between files that the last scan does not have |
| **Naming** | snake_case drifting into camelCase, a class in lowercase: the convention is written in the rules file instead of being passed on by word of mouth |
| **Duplicate names** | The same function name in two files, and the import that resolves to the wrong one: reported when the second one is written |
| **Duplicate bodies** | Functions whose bodies are the same after comments, literals and local names are set aside are reported with the copies they match: in Python and R always, and in JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift and C++ with the `tree-sitter` extra |
| **Size limits** | File length, function length and methods per class, each with a limit set by the character of the file's language |
| **Test files** | A new module without a matching test file is named at write time; `test_presence.patterns` describes the project's own test conventions |
| **Forbidden patterns** | With `forbidden_patterns.dangerous_calls: true` (off by default): `eval`, `os.system`, `shell=True`, `new Function`, each reported with a safer form; `custom` adds the project's own regular expressions, each with its own message |
| **Unused imports** | Python imports the module never uses, at info level and off by default |
| **R structure** | An analysis script that works only when another ran first, a package function that writes files, an output file left among the sources: with the `r` section of the rules file, whose checks are each off until it turns them on |

## Quick start

### 1. Install

Headrace runs on Python 3.10 or later and is installed from a source checkout:

```bash
git clone https://github.com/HeadraceLab/Headrace.git headrace
cd headrace
```

On macOS, and on any Python managed by the operating system or by Homebrew, pipx or uv tool installs the two commands into an environment of their own:

```bash
pipx install .                   # or: pipx install ".[tree-sitter]"
uv tool install .                # or: uv tool install ".[tree-sitter]"
```

With any Python 3.10 or later, pip installs Headrace into a virtual environment:

```bash
python3 -m venv .venv
. .venv/bin/activate                          # on Windows: .venv\Scripts\activate, and python in place of python3
python3 -m pip install .                      # to use Headrace
```

The optional `tree-sitter` extra adds function length (lines), duplicate bodies, and nesting depth for JavaScript, TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++. Everyday use installs Headrace with `python3 -m pip install .`, or with `python3 -m pip install '.[tree-sitter]'` for the optional extra.

### 2. Create the rules file

Run the remaining steps in the root of the project you want to check, not in the Headrace checkout:

```bash
cd /path/to/your/project
headrace init .
headrace rules check .
```

`headrace init` writes `.headrace/rules.yaml` from the project's directories, and `.headrace/enforcement.json` with the default enforcement rules; `headrace rules check` names the files in effect and reports each problem on one line.

### 3. Check the project

```bash
headrace check .
```

`headrace check` exits with code 1 when a file does not pass, so it also works as a step in a CI pipeline. A project with existing findings adopts the gates with a baseline: `headrace baseline` records today's findings in `.headrace/baseline.json`, and from then on every gate reports them as known and counts only the new and worsened ones, so the agent is judged on what it changes.

### 4. Install the Git hooks

```bash
headrace hooks install
```

`headrace hooks install` installs two Git hooks:

- **pre-commit**: checks the staged content about to be committed and blocks the commit if any file does not pass.
- **post-commit**: exports `.headrace/graph.json` after each commit.

## MCP server and AI agents

Headrace ships a stdio MCP server, `headrace-mcp`, for Claude Code, Cursor and other MCP clients. Add the following to your MCP client's configuration, with the absolute path of the `headrace-mcp` command and `HEADRACE_PROJECT` set to the absolute path of the project to check:

```json
{
  "mcpServers": {
    "headrace": {
      "command": "/absolute/path/to/headrace-mcp",
      "env": { "HEADRACE_PROJECT": "/absolute/path/to/your/project" }
    }
  }
}
```

`headrace init` ends with that path for the installation that ran it, together with this configuration filled in for the project.

The server provides 27 tools. Five tools carry the everyday workflow: `pre_flight_check` and `check_new_code` before a write, `safe_write` for the write itself, `explain_violation` when a violation needs context, and `suggest_refactoring` when a file has grown. For the environment variables, the parameters of each tool and the protocol details, see [MCP server](docs/GUIDE.md#mcp-server).

## Rules file

Create `.headrace/rules.yaml` in the project root (optional; when omitted, the built-in default rules are used). A rules file looks like this:

```yaml
layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [repositories]
  - name: services
    pattern: "src/services/**"
    forbidden_dependencies: [views]
  - name: repositories
    pattern: "src/repositories/**"
    forbidden_dependencies: [views, services]

naming:
  files: snake_case
  classes: PascalCase
  functions: snake_case
  constants: UPPER_SNAKE_CASE

size:                            # the limits are each language family's own unless written (CONFIG.md, section 4)
  max_file_lines: 500
  max_function_lines: 50
  severity: warning              # level of size violations: error, warning, or info (or per kind: file, function, class)

forbidden_patterns:
  dangerous_calls: true            # eval, os.system, shell=True, pickle.loads, new Function, and more
```

See [CONFIG.md](CONFIG.md) for all fields of the rules file, glob syntax, and enforcement layer configuration.

`examples/` holds a small project for each of the 20 templates of `headrace init --template`.

## Supported languages

Headrace supports Python, JavaScript/TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R. The table of [docs/LANGUAGES.md](docs/LANGUAGES.md) gives each check and each language family the engine the check reads a file of the family with.

## Other documents

- [docs/GUIDE.md](docs/GUIDE.md): the detailed technical reference
- [CONFIG.md](CONFIG.md): configuration
- [docs/API.md](docs/API.md): Python API
- [docs/AGENTS.md](docs/AGENTS.md): conventions for AI coding agents
- [docs/GRAPH_JSON.md](docs/GRAPH_JSON.md): graph.json interoperability
- [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md): what a project may rely on across versions
- [docs/CHANGELOG.md](docs/CHANGELOG.md)
- [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md)

## License

This project is released under the [Apache License 2.0](LICENSE) (SPDX: Apache-2.0); see [NOTICE](NOTICE) for copyright and attribution notices.
