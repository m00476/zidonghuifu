import errno
import os
from pathlib import Path
from uuid import uuid4


def _after_stale_lock_claimed(path: Path, claim: Path) -> None:
    """Hook for deterministic stale-recovery interleaving tests."""


def pid_exists(pid: int) -> bool:
    """Return whether a PID is still present on Windows and POSIX systems."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError as exc:
        if exc.errno == errno.ESRCH:
            return False
        if exc.errno == errno.EPERM:
            return True
        raise
    return True


class RunLock:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._contents: str | None = None

    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._contents = f"{os.getpid()}\n{uuid4().hex}\n"

        while True:
            try:
                fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            except FileExistsError:
                previous = self._read_contents()
                if self._is_live_lock(previous):
                    raise RuntimeError("已有自动回复任务正在运行，请勿重复启动。")

                if self._read_contents() != previous:
                    continue
                claim = self.path.with_name(
                    f"{self.path.name}.recovering-{uuid4().hex}"
                )
                try:
                    os.replace(self.path, claim)
                except FileNotFoundError:
                    continue
                try:
                    _after_stale_lock_claimed(self.path, claim)
                finally:
                    try:
                        claim.unlink()
                    except FileNotFoundError:
                        pass
            else:
                with os.fdopen(fd, "w", encoding="utf-8") as lock_file:
                    lock_file.write(self._contents)
                return self

    def release(self):
        if self._contents is None:
            return
        try:
            if self._read_contents() == self._contents:
                self.path.unlink()
        except FileNotFoundError:
            pass
        finally:
            self._contents = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False

    def _read_contents(self) -> str:
        try:
            return self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ""

    @staticmethod
    def _is_live_lock(contents: str) -> bool:
        try:
            pid = int(contents.splitlines()[0])
        except (IndexError, ValueError):
            return False
        return pid_exists(pid)
