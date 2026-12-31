"""Sample sources and helpers shared by tests/test_content_duplication.py and
tests/test_content_duplication_exclusions.py: function bodies in several languages, scan entries and a run of the
body check."""
import ast

from headrace.checkers.duplication import DuplicationChecker
from headrace.content_hash import function_hashes, python_ranges

PY = '''def {name}(items, limit):
    total = 0
    seen = set()
    for item in items:
        if item.key in seen:
            continue
        seen.add(item.key)
        total += item.size * 2
        if total > limit:
            return total
    return total
'''
# The same body under other local names: it hashes alike
PY_RENAMED = '''def {name}(things, cap):
    acc = 0
    known = set()
    for thing in things:
        if thing.key in known:
            continue
        known.add(thing.key)
        acc += thing.size * 3
        if acc > cap:
            return acc
    return acc
'''
PY_OTHER = '''def {name}(items, limit):
    total = 1
    for item in items:
        total *= item.size
        if total > limit:
            break
        print(item.name, total)
        log.debug("seen %s", item)
        total -= limit
    return total + len(items)
'''
JS = '''function {name}(items, limit) {{
  let total = 0;
  const seen = new Set();
  for (const item of items) {{
    if (seen.has(item.key)) {{ continue; }}
    seen.add(item.key);
    total += item.size * 2;
    if (total > limit) {{ return total; }}
  }}
  return total;
}}
'''
GO = '''func {name}(items []Item, limit int) int {{
	total := 0
	seen := map[string]bool{{}}
	for _, item := range items {{
		if seen[item.Key] {{
			continue
		}}
		seen[item.Key] = true
		total += item.Size * 2
		if total > limit {{
			return total
		}}
	}}
	return total
}}
'''
SUGGESTION = ("extract the shared body into one function and call it from each place, or add the name to "
              "duplication.content.ignore when the copies are intended")


def py_code(*names, template=PY):
    return "\n".join(template.format(name=name) for name in names)


def py_entry(path, code, **extra):
    ranges, docstrings = python_ranges(ast.parse(code))
    return {"path": path, "language": "python",
            "content_hashes": function_hashes(code, "python", ranges, docstrings).records, **extra}


def ranges_of(code, names, line_count):
    """(name, line, lines) of each function written by a template of line_count lines, joined by one blank line"""
    return [(name, 1 + index * (line_count + 1), line_count) for index, name in enumerate(names)]


def entry(path, code, language, ranges, tests=frozenset(), **extra):
    return {"path": path, "language": language,
            "content_hashes": function_hashes(code, language, ranges, tests=tests).records, **extra}


def check(path, code, files, content=None, language="python", section=None, **kwargs):
    config = dict(section or {})
    config["content"] = content or {}
    return DuplicationChecker(language, config).check_content(code, {"files": files}, path, **kwargs)


def messages(violations):
    return [violation.message for violation in violations]


CPP = '''void {name}() {{
    int total = 0;
    for (auto& item : items_) {{
        if (item.hidden()) {{
            continue;
        }}
        total += item.size() * 2;
        canvas_.paint(item, total);
    }}
    canvas_.flush(total);
}}
'''
