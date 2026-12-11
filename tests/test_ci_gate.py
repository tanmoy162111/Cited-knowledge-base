import os
import subprocess
import sys
from pathlib import Path

import pytest

CONFTEST = "from ci_gate import pytest_runtest_makereport  # noqa: F401\n"
PROBE = """import pytest


def test_skipped():
    pytest.skip("probe")


@pytest.mark.xfail
def test_expected_failure():
    assert False
"""


@pytest.mark.parametrize("ci", ["1", "true", None])
def test_skip_fails_only_under_ci(tmp_path, ci):
    (tmp_path / "conftest.py").write_text(CONFTEST)
    (tmp_path / "test_probe.py").write_text(PROBE)
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).parent))
    env.pop("CI", None)
    if ci is not None:
        env["CI"] = ci
    r = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-rs",
            "-p",
            "no:cacheprovider",
            "--rootdir",
            str(tmp_path),
            str(tmp_path),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if ci is None:
        assert r.returncode == 0, r.stdout
        assert "1 skipped" in r.stdout
    else:
        assert r.returncode != 0, r.stdout
        assert "1 failed" in r.stdout
        assert "1 xfailed" in r.stdout
