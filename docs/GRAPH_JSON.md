# graph.json: the exported dependency graph

Headrace writes its scan of a project as a graph in NetworkX node-link JSON, `.headrace/graph.json` by default, so that other tools can read the files, functions, and imports Headrace found. Headrace also reads node-link graph.json files written by other tools, for cycle detection, Mermaid diagrams, and a size summary. This document describes format 1 of the export: its structure and attributes, the format number and the rule that governs it, and what Headrace's reader accepts.

A JSON Schema of the format and sample files are published beside this document:

- [`graph-json/graph-v1.schema.json`](graph-json/graph-v1.schema.json): a JSON Schema (draft 2020-12) of an export of format 1. It uses only the keywords `$schema`, `$id`, `title`, `description`, `type`, `properties`, `required`, `additionalProperties`, `items`, `enum`, `const`, `minimum`, `minLength`, `maxLength`, `pattern`, `$defs`, and local `$ref`, so a small validator can check a file against it; `headrace graph validate` checks a file against it (see "Checking a file" below).
- [`graph-json/samples/export/`](graph-json/samples/export/): real exports of three small projects (Python, Rust, and C++; the version is replaced by the fixed text `<version>`). Together they hold every node kind, both relations, and every cycles mark. The test suite rebuilds each project, exports it, and compares the result with the sample, so the samples always show what Headrace writes.
- [`graph-json/samples/reader/`](graph-json/samples/reader/): one file for each form the reader accepts, and `index.json`, which gives for each file the number of nodes and of links, the cycles, and whether a format note is due. A tool that reads or writes graph.json can run its own reader against these files and compare with the index.

## Where the file is written

`sync_export`, `headrace sync export`, `sync_auto`, `headrace sync auto`, and the post-commit hook export the scan results to `.headrace/graph.json`; `sync_export` can write another `.json` file under `.headrace/` with `output_path`, other than `.headrace/external-graph.json` (or the file a link there points to), the place the external graph.json is read from; a reading without a path refuses a default that a link leads to `.headrace/graph.json`, Headrace's own export, and says why. The readers compare by the identity of the file: a hard link at the default place is refused while it is Headrace's own export, and once the export is written anew (each export replaces the file) it is a file of its own and is read as the external graph, a copy of the earlier export. The file is written atomically, as UTF-8 JSON with an indent of two spaces. Headrace overwrites the file at the default location only when it exported that file itself (its `graph.generator` is `headrace`).

The format number and the schema describe this export. The JSON of the dependency diagram in the Python API (`visualize_project_deps(output_format="json")`, `DepGraph.to_json()`) is the diagram's own data, in a shape of its own: its nodes, its `edges` with `type`, its cycles, and its statistics, without a format number. Headrace's reader reads it too, as it reads any node-link file.

## Structure

The file is one JSON object. Its nodes are the scanned files and their functions; its links are the functions each file contains and the imports of each file. Node ids are project-relative POSIX paths, so the same project gives the same ids on every system.

### Top level

| Attribute | Type | Meaning |
|---|---|---|
| `directed` | boolean | Always true: a link goes from its source to its target. |
| `multigraph` | boolean | Always false. |
| `graph` | object | What wrote the file and in which format (see below). |
| `nodes` | array of objects | One file node for each scanned file, then one function node for each function of each file. |
| `links` | array of objects | The `contains` links of the functions, then the `imports` links. |

### The graph object

| Attribute | Type | Meaning |
|---|---|---|
| `generator` | string | The name of the tool that wrote the file, 1 to 100 characters without a control character: Headrace writes `headrace`, and another tool that writes graph.json writes its own name. Headrace's reader honours the cycles marks only in a file whose generator is `headrace`. |
| `version` | string | The version of Headrace that wrote the file. |
| `format` | integer | The format number of the file: 1 for the format this document describes. |
| `notes` | list of strings | Written by Headrace only when a cut leaves an edge out of the file (a search through Rust glob uses stopped at its limit, a Rust `use` statement past its limit, a source file that is a link to outside the project; section 2 of CONFIG.md): one note, however many files are cut, which says that an edge, and a cycle through it, may be missing from the file. A file that an earlier version wrote may hold a note for each cut. Absent otherwise. |
| `edges_cut` | object | Written by Headrace only beside `notes`: the whole of the cut (see below). |

### The cut of the edges

The `edges_cut` object names every file and every recorded cut that `notes` says in short. Headrace gives the same object, in the same form, in `headrace report --format json`, in the size trend's snapshots and in its Python API (`Headrace.edge_cut`). The name is taken: a tool that writes a graph.json of format 1 gives `edges_cut` this shape or does not use it, since `headrace graph validate` asks it of every file; a file that uses the name for something else is not valid, and its tool gives that attribute another name.

| Attribute | Type | Meaning |
|---|---|---|
| `cause` | string | Why an edge is left out, such as `budget` (a limit reached) or `not_read` (a file not read); of several causes, the first in Headrace's order. |
| `rule` | string | The name of the limit reached, or of the kind of file not read; `dependency edges` where cuts of several rules are counted together. |
| `words` | string | What the cut is, or what the cuts are where several are counted. The note is the path of the cut file and a colon (only where `file` or `source` names it and the words do not), then these words, then `consequence`. |
| `consequence` | string | What is not used because of the cut, the last part of the note; empty when the words say it all. |
| `checks` | list of strings | The checks the cut leaves short, by name; empty for every check. |
| `file` | string | The cut file, where the object is of one cut in a file the scan read. Empty where cuts are counted together (`files` names them, also when it is one file), for a search through Rust glob uses, and for a file that was not read (`source`). |
| `source` | string | The file that was not read, where the object is of one such cut; empty otherwise. |
| `covers` | string | Always empty: a cut of the edges switches no directory off. |
| `at` | integer or null | The line of the statement cut, where the object is of one cut statement; null otherwise. |
| `limit` | integer or null | The limit reached; null where there is none or cuts of several rules are counted together. |
| `measure` | integer or null | What was reached, when it was counted; null otherwise. |
| `note` | string | The note, the very string that a file written from now on holds in `notes`. |
| `files` | list of strings | The project-relative POSIX path of every cut file, sorted, also of a cut that has no record, such as a search through Rust glob uses that stopped at its limit. |
| `records` | list of objects | One object per cut the scan recorded (see below). A search through Rust glob uses that stopped at its limit has none. |

### The records of the cut

| Attribute | Type | Meaning |
|---|---|---|
| `file` | string | The cut file, or the file that was not read: its project-relative POSIX path. |
| `line` | integer or null | The line of the statement cut; null for a file that was not read. |
| `rule` | string | The name of the limit reached, or of the kind of file not read. |
| `limit` | integer or null | The limit reached; null where there is none. |

### Nodes

There are two kinds of node. A file node has the project-relative path of the file as its `id`, `label`, and `source_file`. A function node has the id `path::function_name`, the function name as its `label`, and the path of its file as its `source_file`; each function of each file is one node, so functions with the same name in different files are separate nodes. The functions are those the scan records for each language; for Python they include methods and nested functions. Classes and types stay in the scan results and are not nodes of graph.json.

| Attribute | Type | Meaning |
|---|---|---|
| `id` | string | The path for a file node, `path::function_name` for a function node. |
| `label` | string | The path for a file node, the function name for a function node. |
| `file_type` | string | Always `code`. |
| `kind` | string | `file` or `function`. |
| `source_file` | string | The project-relative POSIX path of the file the node belongs to. |
| `community` | integer | Always 0: Headrace computes no communities. |
| `norm_label` | string | The label in lower case. |

### Links

There are two relations. A `contains` link goes from a file node to each of its function nodes. An `imports` link goes from a file node to the file node of each project file one of its imports reaches: an import that reaches several files (a Go package of several files, for example) gives one link to each. An import that reaches no project file keeps a string as its target, which is no node, in these cases: every Python, JavaScript/TypeScript and Go import, an import of the project's own among them (a Python `import pkg.gone` or `from .missing import z`, a Go import under the module path of `go.mod`, a JS/TS import of a workspace package's name whose entry is build output outside the scan, a JS/TS import through an alias whose targets name no scanned file, such as Angular's `dist/my-lib`); every C++ include; every R reference but the two named below; and a Java, Kotlin, Rust, PHP `use`, C# `using` or Swift import that stands for something outside the project. The string is the import as the scan records it, with its prefix for Swift (`testable:UIKit`), C++ (`local:config.h` for a quoted include, `system:vector` for an angle include) and an R `source()` (`source:missing.R`), and `package:<pkg>` for an R `pkg::member` reference. An import of the project's own that reaches no file in Java, Kotlin, Rust, PHP, C# and Swift (a Java or Kotlin import under a package of the project, a Rust path of the project's own, a PHP `use` or C# `using` of the project's own, a Swift import of the project's own module), a PHP include that reaches no file, an R `source()` whose path is built at run time, and an R `source()` that reaches only the file that holds it have no link. A C# file also links to the files that its enclosing namespaces and its project's global usings give.

| Attribute | Type | Meaning |
|---|---|---|
| `source` | string | The id of the file node the link starts at. |
| `target` | string | The id of a node, or for an `imports` link of an import that reaches no project file and keeps its string, the import string (see above). |
| `relation` | string | `contains` or `imports`. |
| `confidence` | string | Always `EXTRACTED`: read from the source code. |
| `confidence_score` | number | 1.0 for a `contains` link, 0.9 for an `imports` link. |
| `weight` | number | Always 1.0. |
| `source_file` | string | The path of the file the link starts at. |
| `cycles` | object | Only on an `imports` link between two project files that counts for no file cycle (see below). |

### The cycles mark

graph.json holds every import as a link, also the ones that Headrace's cycle detection leaves out. Each `imports` link that counts for no file cycle carries a `cycles` object, so that a reader of the file reports the file cycles `visualize_cycles` reports.

| Attribute | Type | Meaning |
|---|---|---|
| `skip` | string | `edge`: the link counts for no cycle by itself. `with_reverse`: the link counts for no cycle only together with its reverse link, when that link carries `with_reverse` too; a cycle holding both links of the pair is not reported, and any other cycle through one of them is. |
| `rule` | string | The name of the reason. Headrace writes three today: `rust_ancestor` (`skip` `edge`: a Rust file's edge to the file of one of its own ancestor modules), `rust_test_only` (`skip` `edge`: a Rust edge that only test code makes), and `cpp_exclusive_if` (`skip` `with_reverse`: two C++ files that include each other only under exclusive `#if` conditions). A later version may write other names within format 1. |

A reader goes by `skip` alone, whatever the `rule`: an edge counts for no cycle when every link of that edge carries `skip` `edge`, and a pair of edges counts for none together when every link of both carries `with_reverse`. A link with a `skip` the reader does not know counts as any other.

## The format number

The current format number is 1, written as `"format": 1` in the graph object. Within one format number no attribute is removed or renamed and none changes its meaning; attributes may be added, and a reader ignores the ones it does not know; any other change raises the number. The schema therefore allows attributes it does not name on every object.

## Reading graph.json files

Headrace reads node-link graph.json files with `graph_json_cycles`, `graph_json_visualize`, `graph_json_edge_types`, `sync_import`, `sync_auto` (when the external file is newer than the last sync, or with `force`), `headrace visualize --source graph-json`, `headrace sync import`, `headrace sync auto`, and the Python API (`GraphJsonReader`, `create_visualization_from_graph_json`, `DataSync.import_graph_json`). The reader accepts:

- the edge list under `links` or under `edges`;
- a file that starts with a UTF-8 byte-order mark;
- the edge type in `relation`, or in `type` when `relation` is absent; a link with neither counts for no cycle;
- a missing or non-numeric `community`, `weight`, or `confidence_score`, and a non-finite value such as NaN or Infinity, for which the default is used;
- attributes it does not know, on the graph object, on a node, and on a link, which it ignores.

What it does with a file:

- **Cycles**: by default over the `imports` and `imports_from` links; the `relations` parameter of `graph_json_cycles` names others. The cycles marks are honoured in a file whose `graph.generator` is `headrace` and whose `graph.format` is absent (an export written before the format number) or a whole number from 1 to the reader's own number, 1; in any other file every link counts.
- **A diagram**: a Mermaid diagram of the dependencies, of the cycles, or of the number of links of each type.
- **A size summary**: `sync_import` and `sync_auto` report the number of nodes, links, files, functions, and classes.

Reading a graph.json file leaves every check result as it is: the checks always use Headrace's own scan.

A file whose `graph.generator` is `headrace` and whose `graph.format` is above the reader's own number, or is no positive whole number, is read as a file of any other tool is read: every link counts and its marks are not honoured. Every answer built from it then says so in one sentence that names the file's format and the highest format this Headrace reads, `graph.json format <format> is not one this Headrace reads (the highest it reads is <N>), so the file was read as a file of another tool: every link counts and its cycle marks are ignored`. The MCP tools give it as `format_note`, the Python API as `GraphJsonReader.format_note` and as `details["format_note"]` of the sync results, and the command line prints it on standard error as one line starting with `warning:`. A file of another generator is read the same way whatever `format` it carries.

## Checking a file

A tool that writes graph.json for Headrace to read checks its file with `headrace graph validate <file>`. The command reads the one file it is given, at any path, reads no project, and writes nothing. It checks, in this order: the file exists and is a regular file; it is at most 256 MiB (268,435,456 bytes); it is JSON in UTF-8, a byte-order mark accepted as the reader accepts it, nested at most 500 levels deep (arrays and objects counted together, the limit of the MCP server's messages, so that every supported Python gives the same answer); it is valid against the schema of format 1, [`graph-json/graph-v1.schema.json`](graph-json/graph-v1.schema.json); and three rules of this document that a schema cannot state: the node ids are unique, every link's `source` is the id of a file node, and the `target` of a `contains` link is the id of a function node.

| The file | Output | Exit code |
|---|---|---|
| Is graph.json format 1 | `✅ <file> is graph.json format 1: <n> nodes, <m> links` | 0 |
| Is not | `❌ <file> is not graph.json format 1: <n> problems`, then one line per problem, the place and what is wrong, such as `links[14].relation: is 'calls', not one of contains, imports`; the first 50, then `and <k> more` | 1 |
| Does not exist, or is no regular file | `❌ graph.json does not exist: <file>`, as `headrace visualize --source graph-json` says it | 1 |
| Is no JSON, or cannot be read | `❌ graph.json cannot be parsed: <file> (<reason>)`, as `headrace visualize --source graph-json` says it | 1 |
| Lies under a directory whose contents cannot be told (no search permission, a symbolic link that leads nowhere or in a loop) | `graph.json cannot be read: <file> (<the state>)` after `❌`, the state naming the directory, as `headrace visualize --source graph-json` says it | 1 |
| Is larger than 256 MiB | One problem line at the file, `❌ <file>: is <size> bytes, above the limit of 268435456 bytes`, before the file is read | 1 |
| Is nested more than 500 levels deep | One problem line at the file, `❌ <file>: is nested more than 500 levels`, before the JSON is parsed | 1 |

A problem names the value the file holds: a string in single quotes, any other value as JSON writes it, an object or an array by its kind, cut at 40 characters with `...`, with its control characters and bidirectional controls written as escapes, as every name Headrace shows a person; the generator in the note is written the same way. A value outside a list reads `is '<value>', not one of <a>, <b>`; a fixed value `is <value>, not <fixed>` (`directed: is false, not true`); a value of the wrong type `is <kind>, not <kind>` (`graph.format: is a string, not an integer`); a generator of the wrong length `is <value>, <n> characters, fewer than 1` or `is <value>, <n> characters, more than 100`, and one with a control character `is <value>, which holds a control character`; a missing attribute `required property <name> is missing`.

The readers accept more than format 1: the edge list under `edges`, the relation under `type`, missing attributes, missing or non-numeric numbers, and `NaN` and `Infinity`, which are no JSON and which the command refuses. The command checks the format itself, so a file it calls valid is read by every reader.

A valid file whose `graph.generator` is not `headrace` and whose links carry `cycles` marks gets one more line, `note: ` and `generator '<name>': Headrace's readers count every link of this file and ignore its cycles marks`: the marks are honoured only in Headrace's own export, so such a file's cycles are those of all its links.

`--format json` prints one object: `file` (the path as given), `valid`, `format` and `generator` (as the file's graph object holds them, and null when the schema refuses the value, which is then one of the problems), `nodes` and `links` (their numbers), `problems` (the first 50, each with `at`, the place, and `message`; `at` is null for a file that does not exist or is no JSON, and the file for one above the size or the nesting limit), `problems_total`, and `notes`. The text output follows `--plain`, `--no-plain`, and `HEADRACE_PLAIN` as every text output of the command line does (`[OK]` and `[FAIL]` in place of the marks); the JSON output is the same in every mode.
