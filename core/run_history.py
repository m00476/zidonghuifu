import os
import tempfile
from datetime import datetime
from pathlib import Path


_ENDED_AT_FORMAT = "%Y-%m-%d %H:%M:%S"


def archive_run_report(report_path, history_dir, ended_at):
    """Copy an existing redacted Markdown report into the run history."""
    ended_datetime = datetime.strptime(ended_at, _ENDED_AT_FORMAT)
    if ended_at != ended_datetime.strftime(_ENDED_AT_FORMAT):
        raise ValueError(f"ended_at must match {_ENDED_AT_FORMAT}")

    report_path = Path(report_path)
    history_dir = Path(history_dir)
    content = report_path.read_text(encoding="utf-8")

    history_dir.mkdir(parents=True, exist_ok=True)
    filename_base = ended_datetime.strftime("%Y-%m-%d_%H%M%S")
    temporary_fd = None
    temporary_path = None
    try:
        temporary_fd, temporary_path_str = tempfile.mkstemp(
            dir=history_dir,
            prefix=f".{filename_base}-",
            suffix=".tmp",
        )
        temporary_path = Path(temporary_path_str)
        with os.fdopen(temporary_fd, "w", encoding="utf-8") as temporary_file:
            temporary_fd = None
            temporary_file.write(content)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())

        suffix = 1
        while True:
            suffix_part = "" if suffix == 1 else f"_{suffix}"
            archived_path = history_dir / f"{filename_base}{suffix_part}.md"
            try:
                os.link(temporary_path, archived_path)
                return archived_path
            except FileExistsError:
                suffix += 1
    finally:
        if temporary_fd is not None:
            os.close(temporary_fd)
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
