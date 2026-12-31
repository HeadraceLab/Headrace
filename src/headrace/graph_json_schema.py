"""
Graph JSON schema - the JSON Schema of graph.json format 1, which docs/graph-json/graph-v1.schema.json publishes
(tests/test_graph_json_schema.py holds that the two texts are the same); headrace graph validate (graph_validate)
checks a file against it with the program's small validator (json_schema_subset)
"""
import json
from typing import Any, Dict

TEXT = r"""{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "graph-v1.schema.json",
  "title": "graph.json exported by Headrace, format 1",
  "description": "NetworkX node-link JSON of a Headrace scan (docs/GRAPH_JSON.md). Within format 1 no attribute is removed or renamed and none changes its meaning; attributes may be added, so every object allows attributes this schema does not name, and a reader ignores them.",
  "type": "object",
  "required": ["directed", "multigraph", "graph", "nodes", "links"],
  "additionalProperties": true,
  "properties": {
    "directed": {"description": "Always true: a link goes from its source to its target.", "const": true},
    "multigraph": {"description": "Always false.", "const": false},
    "graph": {"$ref": "#/$defs/graph"},
    "nodes": {"description": "One node per scanned file, then one per function of each file.", "type": "array", "items": {"$ref": "#/$defs/node"}},
    "links": {"description": "The contains links of the functions, then the imports links.", "type": "array", "items": {"$ref": "#/$defs/link"}}
  },
  "$defs": {
    "graph": {
      "description": "What wrote the file and in which format.",
      "type": "object",
      "required": ["generator", "version", "format"],
      "additionalProperties": true,
      "properties": {
        "generator": {"description": "The name of the tool that wrote the file, 1 to 100 characters without a control character: Headrace writes headrace, and another tool writes its own name. Headrace's readers honour the cycles marks only in a file whose generator is headrace.", "type": "string", "minLength": 1, "maxLength": 100, "pattern": "^[^\\u0000-\\u001f\\u007f-\\u009f\\u2028\\u2029\\ud800-\\udfff\\ufffe\\uffff]*$"},
        "version": {"description": "The version of Headrace that wrote the file.", "type": "string"},
        "format": {"description": "The format number of the file.", "type": "integer", "const": 1},
        "notes": {"description": "Written by Headrace only when a cut leaves an edge out of the file (a search through Rust glob uses stopped at its limit, a Rust use statement past its limit, a source file that is a link to outside the project): one note, however many files are cut, which says that an edge, and a cycle through it, may be missing from the file. A file that an earlier version wrote may hold a note for each cut. Absent otherwise.", "type": "array", "items": {"type": "string"}},
        "edges_cut": {"$ref": "#/$defs/edges_cut"}
      }
    },
    "edges_cut": {
      "description": "The whole of the cut that notes says in one sentence, written by Headrace only beside notes. The name edges_cut is taken: a tool that writes a graph.json of format 1 gives it this shape or does not use it.",
      "type": "object",
      "required": ["cause", "rule", "words", "consequence", "checks", "file", "source", "covers", "at", "limit", "measure", "note", "files", "records"],
      "additionalProperties": true,
      "properties": {
        "cause": {"description": "Why an edge is left out, such as budget (a limit reached) or not_read (a file not read); of several causes, the first in Headrace's order.", "type": "string"},
        "rule": {"description": "The name of the limit reached, or of the kind of file not read; dependency edges where cuts of several rules are counted together.", "type": "string"},
        "words": {"description": "What the cut is, or what the cuts are where several are counted. The note is the path of the cut file and a colon (only where file or source names it and the words do not), then these words, then the consequence.", "type": "string"},
        "consequence": {"description": "What is not used because of the cut, the last part of the note; empty when the words say it all.", "type": "string"},
        "checks": {"description": "The checks the cut leaves short, by name; empty for every check.", "type": "array", "items": {"type": "string"}},
        "file": {"description": "The cut file, where the object is of one cut in a file the scan read. Empty where cuts are counted together (files names them, also when it is one file), for a search through Rust glob uses, and for a file that was not read (source).", "type": "string"},
        "source": {"description": "The file that was not read, where the object is of one such cut; empty otherwise.", "type": "string"},
        "covers": {"description": "Always empty: a cut of the edges switches no directory off.", "type": "string"},
        "at": {"description": "The line of the statement cut, where the object is of one cut statement; null otherwise.", "type": ["integer", "null"]},
        "limit": {"description": "The limit reached; null where there is none or cuts of several rules are counted together.", "type": ["integer", "null"]},
        "measure": {"description": "What was reached, when it was counted; null otherwise.", "type": ["integer", "null"]},
        "note": {"description": "The note, the very string that a file written from now on holds in notes.", "type": "string"},
        "files": {"description": "The project-relative POSIX path of every cut file, sorted, also of a cut that has no record, such as a search through Rust glob uses that stopped at its limit.", "type": "array", "items": {"type": "string"}},
        "records": {"description": "One object per cut the scan recorded, as recorded_cut describes it. A search through Rust glob uses that stopped at its limit has none.", "type": "array", "items": {"$ref": "#/$defs/recorded_cut"}}
      }
    },
    "recorded_cut": {
      "description": "One cut the scan recorded.",
      "type": "object",
      "required": ["file", "line", "rule", "limit"],
      "additionalProperties": true,
      "properties": {
        "file": {"description": "The cut file, or the file that was not read: its project-relative POSIX path.", "type": "string"},
        "line": {"description": "The line of the statement cut; null for a file that was not read.", "type": ["integer", "null"]},
        "rule": {"description": "The name of the limit reached, or of the kind of file not read.", "type": "string"},
        "limit": {"description": "The limit reached; null where there is none.", "type": ["integer", "null"]}
      }
    },
    "node": {
      "description": "A file node (id: the project-relative POSIX path) or a function node (id: path::function_name).",
      "type": "object",
      "required": ["id", "label", "file_type", "kind", "source_file", "community", "norm_label"],
      "additionalProperties": true,
      "properties": {
        "id": {"description": "The node's id: the path for a file node, path::function_name for a function node.", "type": "string"},
        "label": {"description": "The path for a file node, the function name for a function node.", "type": "string"},
        "file_type": {"description": "Always code.", "const": "code"},
        "kind": {"description": "file or function.", "enum": ["file", "function"]},
        "source_file": {"description": "The project-relative POSIX path of the file the node belongs to.", "type": "string"},
        "community": {"description": "Always 0: Headrace computes no communities.", "type": "integer", "const": 0},
        "norm_label": {"description": "The label in lower case.", "type": "string"}
      }
    },
    "link": {
      "description": "A contains link (file node to function node) or an imports link (file node to the file it imports, or to the import string when the import reaches no project file and keeps its string, as docs/GRAPH_JSON.md details).",
      "type": "object",
      "required": ["source", "target", "relation", "confidence", "confidence_score", "weight", "source_file"],
      "additionalProperties": true,
      "properties": {
        "source": {"description": "The id of the file node the link starts at.", "type": "string"},
        "target": {"description": "The id of a node, or for an imports link an import string that is no node.", "type": "string"},
        "relation": {"description": "contains or imports.", "enum": ["contains", "imports"]},
        "confidence": {"description": "Always EXTRACTED: read from the source code.", "const": "EXTRACTED"},
        "confidence_score": {"description": "1.0 for a contains link, 0.9 for an imports link.", "type": "number", "enum": [1.0, 0.9]},
        "weight": {"description": "Always 1.0.", "type": "number", "const": 1.0},
        "source_file": {"description": "The path of the file the link starts at (the source).", "type": "string"},
        "cycles": {"$ref": "#/$defs/cycles"}
      }
    },
    "cycles": {
      "description": "On an imports link between two project files that counts for no file cycle: how it is left out (skip) and by which rule.",
      "type": "object",
      "required": ["skip", "rule"],
      "additionalProperties": true,
      "properties": {
        "skip": {"description": "edge: the link counts for no cycle by itself; with_reverse: it counts for none only together with its reverse link, when that carries with_reverse too.", "enum": ["edge", "with_reverse"]},
        "rule": {"description": "The name of the reason; Headrace writes rust_ancestor and rust_test_only (skip edge) and cpp_exclusive_if (skip with_reverse) today, and a later version may write other names within format 1, since a reader goes by skip alone.", "type": "string"}
      }
    }
  }
}
"""
SCHEMA: Dict[str, Any] = json.loads(TEXT)
