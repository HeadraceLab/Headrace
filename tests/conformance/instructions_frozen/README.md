# Frozen MCP instructions of three real projects that fill the budget

The designer asked on 2026-12-10 for the instructions of at least three real projects whose instructions fill the
budget of 1,500 characters to be frozen outputs, in a plain and a roots session, so that a change in which pieces fit
shows in a reference output. That freeze was not built on 2026-12-10. It is built here on 2026-12-12, together with
the change the designer's answer 1 of 2026-12-12 asks it for: every value from the rules file is quoted in the
instructions, and the texts frozen before that change are kept as superseded.

The current texts were made again on 2026-12-17, on the instructions as they are since the size limits by language
family and the designer's answers of that day (the project directory quoted as a value is, the characters that look
like a single quote written as one, no apostrophe of Headrace's own). They are the final texts of this change: on
2026-12-18 they were made once more after his two answers of 2026-12-17 that followed
(built-in defaults written bare, only a value a rules file wrote quoted; the range above the size limits sent where it
fits, and the pointer due wherever it is not), each project checked again against a copy of its reference copy, and
the six came out byte for byte as they were: none of the three projects holds a built-in default layer, and each of
the six already carries a pointer where the range is not sent. So no set was superseded by those answers.

They were made again on 2026-12-18 for the designer's answer 5 of that day (a
quote "means 'not Headrace's word'") and the lead's ruling on it: the path of a file of the rules is written by its
origin, so the rules file found at Headrace's default place, its own fixed name, is written bare in the first line
(`against the rules in .headrace/rules.yaml.`, `The rules are those in .headrace/rules.yaml.`), two characters shorter
in each of the six; no other line of the six changed. The texts of before are the set `2026-12-18-911fc68e`.

## The projects

Three of the reference copies of the identity harness, each with the rules that `headrace init` wrote for it. With
those rules none of the six texts fits whole in the budget (`tests/test_instructions_frozen.py` holds this):

| project | copy of |
|---|---|
| `Exposed` | JetBrains/Exposed at `82de21cc` |
| `framework` | laravel/framework at `8ea2470a` |
| `MediatR` | jbogard/MediatR at `1fad4c7a` |

Only what is ours to keep is kept: `<project>.rules.yaml` and `<project>.enforcement.json`, the files `headrace init`
wrote for the copy (on 2026-12-12, by the program of that day), and in `projects.json` the names of the empty files
the instructions depend on (found by removing every other file of the copy while the six texts stayed the same). No
source file of a project is kept. A test makes each project again from these files.

The kept files stand for the copy only as long as the instructions read nothing more of a project than they did when
the files were found. They were checked again on 2026-12-17, each project made from its kept files against a copy of
the reference copy at the commit named, with its files' contents and as empty files of the same names: the six texts
of `framework` and `MediatR` were the same, those of `Exposed` were not, because the size sentence has since come to
give the limits of the project's primary language family, which its two kept files no longer decided. Its kept file
is now `build.gradle.kts` alone, which gives the six texts of the copy. A change of what the instructions read from a
project's files needs this check again; the test cannot make it, since the copies are not in the repository.

## The files

- `texts/<project>.<session>.txt`: the current texts, the project directory written as `<project directory>`. Make
  them again with `python tests/conformance/instructions_frozen_texts.py <directory>` (the program on the path).
  `tests/test_instructions_frozen.py` compares them byte for byte with what the program sends.
- `superseded/<date>-<commit>/`: texts that an announced change replaced. They are never edited:
  `superseded.json` holds each one's SHA-256, its date, the commit it was made from, and the reason, and the test
  checks the digests.

## Superseded sets

Four sets, in the order they were made; `superseded.json` holds each text's digest.

- `superseded/2026-12-12-b0c6dc45/`: made on 2026-12-12 from `b0c6dc45`, before the values were quoted. Main
  `5fb29c31` gives the same six texts byte for byte. Superseded the same day because every value from the rules file
  is now quoted (the designer's answer 1 of 2026-12-12). The other change of that day's freeze, the naming style
  written as its known names joined by `|` (already in `b0c6dc45`), changes none of the six texts: none of the three
  projects writes a naming override.
- `superseded/2026-12-12-89efb888/`: the texts of the branch of 2026-12-12 with every value quoted, made from
  `89efb888` on the instructions of before the size limits by language family. They never reached main. Superseded on
  2026-12-17, when that branch was carried to main `e92897a5` and the designer's answers of that day were built.
- `superseded/2026-12-17-e92897a5/`: what main `e92897a5` sent for the three projects on 2026-12-17, no value quoted,
  made with the kept rules and the kept empty files as they are since that day. Main held no frozen instructions; the
  set is the record of the texts this change replaces on main. Against it the current texts show: every value of
  free text, a path or a pattern between single quotes, the project directory too; `the client workspace root` for
  `the client's workspace root`; and, where the quotes made a list start shorter or longer, other pieces sent.
- `superseded/2026-12-18-911fc68e/`: the current texts of 2026-12-17 and of the morning of 2026-12-18 (made on
  `2c68f56f`, the same byte for byte on `911fc68e`), with `'.headrace/rules.yaml'` quoted in the first line.
  Superseded on 2026-12-18, when a path came to be written by its origin (the designer's answer 5 of that day): the
  current texts differ from them in that line alone.
