import os

import pytest

from core.run_lock import RunLock
import core.run_lock as run_lock


def test_first_lock_creates_pid_file_and_releases(tmp_path):
    path = tmp_path / ".run.lock"

    with RunLock(path):
        assert path.exists()
        assert path.read_text(encoding="utf-8").splitlines()[0] == str(os.getpid())

    assert not path.exists()


def test_second_live_lock_raises_chinese_runtime_error(tmp_path, monkeypatch):
    path = tmp_path / ".run.lock"
    monkeypatch.setattr(run_lock, "pid_exists", lambda pid: True)

    with RunLock(path):
        with pytest.raises(RuntimeError, match="正在运行"):
            RunLock(path).acquire()


def test_stale_pid_lock_is_recovered(tmp_path, monkeypatch):
    path = tmp_path / ".run.lock"
    path.write_text("12345\n", encoding="utf-8")
    monkeypatch.setattr(run_lock, "pid_exists", lambda pid: False)

    with RunLock(path):
        assert path.read_text(encoding="utf-8").splitlines()[0] == str(os.getpid())

    assert not path.exists()


def test_stale_recovery_does_not_unlink_replacement_live_lock(tmp_path, monkeypatch):
    path = tmp_path / ".run.lock"
    path.write_text("12345\n", encoding="utf-8")
    replacement = "99999\nreplacement-token\n"
    monkeypatch.setattr(run_lock, "pid_exists", lambda pid: pid == 99999)

    def create_replacement(_path, _claim):
        path.write_text(replacement, encoding="utf-8")

    monkeypatch.setattr(run_lock, "_after_stale_lock_claimed", create_replacement)

    with pytest.raises(RuntimeError):
        RunLock(path).acquire()

    assert path.read_text(encoding="utf-8") == replacement


def test_lock_releases_when_run_raises(tmp_path):
    path = tmp_path / ".run.lock"

    with pytest.raises(ValueError):
        with RunLock(path):
            raise ValueError("boom")

    assert not path.exists()
