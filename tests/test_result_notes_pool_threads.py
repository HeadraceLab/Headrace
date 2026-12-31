"""A refusal met in a thread of the scan's pool reaches the collector of the call that started the scan (line R-C; the
lead's ruling A of 2026-12-18, condition 3): the pool runs each task in a copy of the starting context, so the
collector in hand is the call's, and the notes come in one order whatever thread was first."""
from headrace.parallel import ParallelScanner
from headrace.repository_files import FILE_KINDS, read_repository_file
from headrace.result_notes import check_in_hand, notes_in_hand


def test_a_refused_file_read_in_a_pool_thread_is_named_in_the_calls_result(tmp_path):
    names = [f"m{index}" for index in range(12)]
    for name in names:
        (tmp_path / name / "composer.json").mkdir(parents=True)
        (tmp_path / f"{name}.py").write_text("X = 1\n", encoding="utf-8")

    def scan(path):
        name = path[:-3].rsplit("/", 1)[-1]
        read_repository_file(tmp_path, f"{name}/composer.json", FILE_KINDS["composer"])
        return {"path": path}

    with check_in_hand():
        ParallelScanner(tmp_path, max_workers=4).scan_files([str(tmp_path / f"{n}.py") for n in names], scan, [".py"])
        found = notes_in_hand()
    expected = tuple(sorted(f"cannot read {n}/composer.json: not a regular file; "
                            f"{FILE_KINDS['composer'].what}" for n in names))
    assert found == expected
