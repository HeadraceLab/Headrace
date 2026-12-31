"""
CLI init parser - the arguments of headrace init (moved out of cli.py, which was then at its size limit, for
--no-proposals: the refresh of the design of init's proposals, 2026-11-29, section 3, "init")
"""
from .layer_graph_infer import DEFAULT_LAYERS_FROM


def _add_init_args(subparsers):
    p = subparsers.add_parser("init", help="create .headrace/rules.yaml and .headrace/enforcement.json")
    p.add_argument("path", nargs="?", default=".", help="project path")
    p.add_argument("--force", action="store_true", help="overwrite existing files")
    p.add_argument("--template", metavar="NAME", help="write the rules of a template over the inferred ones, naming "
                                                      "as inferred (django, fastapi, laravel, clean_architecture, "
                                                      "go_layout, r_package, ...)")
    p.add_argument("--no-enforcement", action="store_true", help="write only .headrace/rules.yaml, not "
                                                                 ".headrace/enforcement.json")
    p.add_argument("--single-file", action="store_true", help="in a project of several language families, write the "
                                                              "rules of each family as a languages section of "
                                                              ".headrace/rules.yaml instead of a family file")
    p.add_argument("--schema", action="store_true", help="also write the JSON Schema of each rules file into .headrace/")
    p.add_argument("--no-proposals", action="store_true",
                   help="write no proposal from the project: no overrides entry for test files with size findings and no "
                        "exemptions for vendored files with findings")
    p.add_argument("--layers-from", metavar="SOURCE", default=DEFAULT_LAYERS_FROM,
                   help="where the layers come from: auto (the directory names when one of the layers they give "
                        "forbids another, else a proposal from the import graph), names (the directory names only) or "
                        f"graph (the import graph only); default {DEFAULT_LAYERS_FROM}")
