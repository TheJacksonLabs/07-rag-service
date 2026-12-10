"""Shared test setup.

Assignment tests live in tests/assignments/ and are skipped by default, so
the normal test run is always green. Run one assignment's tests with:

    pytest --assignment a01

Several at once: --assignment a01 --assignment a02. Every one: --assignment all.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ASSIGNMENT_FILE = re.compile(r"test_(a\d\d|boss)\b")


def pytest_addoption(parser):
    parser.addoption(
        "--assignment",
        action="append",
        default=[],
        help="run an assignment's tests, e.g. a03, or 'all'",
    )


def pytest_ignore_collect(collection_path: Path, config):
    """Don't even import assignment test files unless asked to. A missing
    module or function in an unfinished assignment then can't break the
    normal test run."""
    m = ASSIGNMENT_FILE.match(collection_path.name)
    if not m:
        return None
    chosen = config.getoption("--assignment")
    return not ("all" in chosen or m.group(1) in chosen)


def pytest_collection_modifyitems(config, items):
    """With --assignment, run only the chosen assignment tests."""
    if not config.getoption("--assignment"):
        return
    keep = [i for i in items if "assignments" in i.path.parts]
    config.hook.pytest_deselected(items=[i for i in items if i not in keep])
    items[:] = keep
