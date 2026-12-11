import logging
import shutil
import subprocess
import sys

import pytest

from kb.config import ROOT, Settings, configure_logging, load_env


def test_import_and_from_env_have_no_dotenv_side_effect(tmp_path):
    shutil.copytree(ROOT / "src" / "kb", tmp_path / "src" / "kb", ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / ".env").write_text("KB_SENTINEL=leaked\n")
    import os

    env = {k: v for k, v in os.environ.items() if k != "KB_SENTINEL"}
    env["PYTHONPATH"] = str(tmp_path / "src")
    prog = (
        "import os, kb.config, kb.api, kb.cli, kb.evalrun, kb.ingest\n"
        "kb.config.Settings.from_env()\n"
        "print(os.environ.get('KB_SENTINEL'))\n"
        "kb.config.load_env()\n"
        "print(os.environ.get('KB_SENTINEL'))\n"
    )
    r = subprocess.run([sys.executable, "-c", prog], env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["None", "leaked"]


def test_load_env_sets_missing_never_overrides(tmp_path, monkeypatch):
    for name in ("KB_T_NEW", "KB_T_QUOTED"):
        monkeypatch.setenv(name, "x")
        monkeypatch.delenv(name)
    monkeypatch.setenv("KB_T_EXIST", "keep")
    f = tmp_path / "e.env"
    f.write_text('# comment\n\nKB_T_NEW=1\nKB_T_EXIST=changed\nKB_T_QUOTED="hello"\n')
    load_env(f)
    import os

    assert os.environ["KB_T_NEW"] == "1"
    assert os.environ["KB_T_EXIST"] == "keep"
    assert os.environ["KB_T_QUOTED"] == "hello"


def test_load_env_missing_file_is_noop(tmp_path):
    load_env(tmp_path / "nope.env")


@pytest.mark.parametrize(
    "value,expected",
    [(None, True), ("", True), ("0", False), (" False ", False), ("NO", False), ("off", False),
     ("1", True), ("true", True), ("Yes", True), ("on", True), ("banana", True)],
)  # fmt: skip
def test_auto_ingest_parsing(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv("AUTO_INGEST", raising=False)
    else:
        monkeypatch.setenv("AUTO_INGEST", value)
    assert Settings.from_env().auto_ingest is expected


def test_log_level_setting(monkeypatch):
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    assert Settings.from_env().log_level == "INFO"
    monkeypatch.setenv("LOG_LEVEL", "debug")
    assert Settings.from_env().log_level == "DEBUG"


def test_configure_logging_is_idempotent_and_leaves_root_alone():
    root_handlers = list(logging.getLogger().handlers)
    configure_logging("DEBUG")
    configure_logging("DEBUG")
    kb = logging.getLogger("kb")
    assert [h.name for h in kb.handlers].count("kb-default") == 1
    assert kb.level == logging.DEBUG
    assert logging.getLogger().handlers == root_handlers
    configure_logging("nonsense")
    assert kb.level == logging.INFO
