"""Runs the test suite in parts, one per CI machine (ci.yml, issue #274).

A pytest plugin, off unless loaded and asked for:

    python -m pytest -p scripts.ci_split --split-part 1/3 --split-ids-file ran-1.txt

The test ids, sorted, are dealt to the parts in turn, so a module's tests (the
slow ones sit together) spread evenly and nothing has to be recorded or kept up to
date. Which part a test lands in changes as tests are added; only that every test
lands in exactly one matters, and CI's last job proves it from the ids each part
ran:

    python -m pytest -p scripts.ci_split --collect-only -q -m "" \
        --collected-ids-file collected.txt
    python -m scripts.ci_split collected.txt ran-1.txt ran-2.txt ran-3.txt
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

import pytest


def parse_part(text):
    """``"2/3"`` as ``(2, 3)``; ValueError for anything but 1 <= part <= parts."""
    part, slash, parts = text.partition("/")
    if not (slash and part.isdecimal() and parts.isdecimal()):
        raise ValueError(f"expected PART/PARTS, such as 1/3, not {text!r}")
    if not 1 <= int(part) <= int(parts):
        raise ValueError(f"part {part} is not one of 1 to {parts}")
    return int(part), int(parts)


def select(ids, part, parts):
    """The ids of one part (1-based), whatever order they are given in."""
    return set(sorted(ids)[part - 1 :: parts])


def problems(collected, ran):
    """What is wrong with the parts' ids (one list per part); empty if nothing."""
    found = [f"part {n} ran no tests" for n, ids in enumerate(ran, 1) if not ids]
    if not collected:
        found.append("the collected suite is empty")
    counts = Counter(test for ids in ran for test in ids)
    for label, ids in (
        ("never ran", set(collected) - set(counts)),
        ("ran but were not collected", set(counts) - set(collected)),
        ("ran more than once", {test for test, n in counts.items() if n > 1}),
    ):
        if ids:
            shown = "".join(f"\n  {test}" for test in sorted(ids)[:10])
            found.append(f"{len(ids)} tests {label}:{shown}")
    return found


def _write_ids(path, ids):
    Path(path).write_text("".join(f"{test}\n" for test in ids), encoding="utf-8")


def _read_ids(path):
    return Path(path).read_text(encoding="utf-8").splitlines()


class _RanIds:
    """Records the tests that ran. Under pytest-xdist it lives in the controller,
    which gets every worker's reports."""

    def __init__(self, path):
        self.path = path
        self.ids = []

    def pytest_runtest_logreport(self, report):
        if report.when == "setup":  # one per test, skipped ones too
            self.ids.append(report.nodeid)

    def pytest_sessionfinish(self):
        _write_ids(self.path, self.ids)


def pytest_addoption(parser):
    group = parser.getgroup("split", "running the suite in parts (CI)")
    group.addoption("--split-part", metavar="PART/PARTS", help="run only this part")
    group.addoption("--split-ids-file", help="write the ids of the tests that ran")
    group.addoption("--collected-ids-file", help="write the ids of the tests collected")


def pytest_configure(config):
    text = config.getoption("split_part")
    if text is not None:
        try:
            parse_part(text)
        except ValueError as error:
            raise pytest.UsageError(f"--split-part: {error}") from None
    path = config.getoption("split_ids_file")
    if path and not hasattr(config, "workerinput"):
        config.pluginmanager.register(_RanIds(path))


# Last, so the parts share out what -m and -k left.
@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    text = config.getoption("split_part")
    if text is None:
        return
    mine = select([item.nodeid for item in items], *parse_part(text))
    others = [item for item in items if item.nodeid not in mine]
    items[:] = [item for item in items if item.nodeid in mine]
    config.hook.pytest_deselected(items=others)


def pytest_collection_finish(session):
    path = session.config.getoption("collected_ids_file")
    if path:
        _write_ids(path, [item.nodeid for item in session.items])


def main(argv=None):
    """Check that the parts together ran the whole suite, each test once."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("collected", help="ids of the whole suite")
    parser.add_argument("ran", nargs="+", help="ids each part ran, one file per part")
    args = parser.parse_args(argv)
    try:
        collected = _read_ids(args.collected)
        ran = [_read_ids(path) for path in args.ran]
    except FileNotFoundError as error:
        print(f"Missing id file: {error.filename}")
        return 1
    found = problems(collected, ran)
    for problem in found:
        print(problem)
    if not found:
        sizes = " + ".join(str(len(ids)) for ids in ran)
        print(f"All {len(collected)} tests ran once: {sizes}.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
