"""scripts/ci_split.py, which shares the suite between CI's machines."""

import importlib.util
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "ci_split_under_test", ROOT / "scripts" / "ci_split.py"
)
ci_split = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ci_split)

IDS = [f"tests/test_{m}.py::test_{n}" for m in "abc" for n in range(11)]


@pytest.mark.parametrize("parts", [1, 2, 3, 7])
def test_the_parts_are_disjoint_complete_and_even(parts):
    split = [ci_split.select(IDS, part, parts) for part in range(1, parts + 1)]
    assert sorted(test for ids in split for test in ids) == sorted(IDS)
    sizes = [len(ids) for ids in split]
    assert max(sizes) - min(sizes) <= 1


def test_the_order_of_collection_does_not_matter():
    assert ci_split.select(IDS, 2, 3) == ci_split.select(IDS[::-1], 2, 3)


@pytest.mark.parametrize("text", ["0/3", "4/3", "1/0", "-1/3", "1", "1/", "a/3", ""])
def test_bad_part_numbers_are_refused(text):
    with pytest.raises(ValueError):
        ci_split.parse_part(text)


@pytest.mark.parametrize(
    "ran, message",
    [
        ([["a"], ["b"], ["c"]], None),
        ([["a"], ["b"], []], "part 3 ran no tests"),
        ([["a"], ["b"]], "1 tests never ran"),
        ([["a", "b"], ["b"], ["c"]], "ran more than once"),
        ([["a"], ["b"], ["c", "d"]], "not collected"),
    ],
)
def test_the_parts_must_add_up_to_the_suite(tmp_path, capsys, ran, message):
    paths = []
    for number, ids in enumerate([["a", "b", "c"], *ran]):
        paths.append(tmp_path / f"{number}.txt")
        ci_split._write_ids(paths[-1], ids)
    assert ci_split.main([str(path) for path in paths]) == (message is not None)
    assert (message or "All 3 tests ran once") in capsys.readouterr().out


def test_a_missing_part_file_fails(tmp_path, capsys):
    ci_split._write_ids(tmp_path / "all.txt", ["a"])
    assert ci_split.main([str(tmp_path / "all.txt"), str(tmp_path / "gone")]) == 1
    assert "Missing id file" in capsys.readouterr().out


@pytest.mark.slow  # starts pytest and an xdist worker
def test_the_plugin_under_xdist(pytester, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", str(ROOT))
    pytester.makepyfile(
        """
        import pytest

        @pytest.fixture(scope="module")
        def shared():
            return []

        @pytest.mark.parametrize("n", range(5))
        def test_n(shared, n):
            pass

        @pytest.mark.skip
        def test_skipped():
            pass
        """
    )
    pytester.runpytest_inprocess(
        "--collect-only", "--collected-ids-file=all.txt", plugins=[ci_split]
    )
    # One part in a real xdist run, as in CI; the other in this process.
    pytester.runpytest_subprocess(
        "-p",
        "scripts.ci_split",
        "-n1",
        "--split-part=1/2",
        "--split-ids-file=1.txt",
    ).assert_outcomes(passed=3)
    pytester.runpytest_inprocess(
        "--split-part=2/2", "--split-ids-file=2.txt", plugins=[ci_split]
    ).assert_outcomes(passed=2, skipped=1)
    paths = [str(pytester.path / name) for name in ("all.txt", "1.txt", "2.txt")]
    assert ci_split.main(paths) == 0
    refused = pytester.runpytest_inprocess("--split-part=3/2", plugins=[ci_split])
    assert refused.ret == pytest.ExitCode.USAGE_ERROR
