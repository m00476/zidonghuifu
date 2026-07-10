import pytest

import main


@pytest.mark.parametrize(
    ("argv", "auto_send", "expected"),
    [
        (["--api"], False, "api"),
        (["--api"], True, "api"),
        (["--browser"], False, "browser"),
        (["--browser"], True, "browser"),
        ([], False, "browser"),
        ([], True, "api"),
    ],
)
def test_select_run_mode(argv, auto_send, expected):
    assert main.select_run_mode(argv, {"send": {"auto_send": auto_send}}) == expected


def test_select_run_mode_rejects_conflicting_explicit_flags():
    with pytest.raises(RuntimeError, match="不能同时"):
        main.select_run_mode(["--api", "--browser"], {"send": {"auto_send": False}})


def test_main_loads_config_once_and_runs_selected_mode_without_starting_services(monkeypatch, tmp_path):
    cfg = {"send": {"auto_send": False}, "site": {"login_url": "http://erp.example.test"}}
    loaded = []
    calls = []

    monkeypatch.setattr(main, "load_config", lambda path: loaded.append(path) or cfg)
    monkeypatch.setattr(main, "run_loop", lambda config: calls.append(("browser", config)))
    monkeypatch.setattr(main, "run_loop_api", lambda config: calls.append(("api", config)))
    monkeypatch.setattr(main, "RunLock", lambda path: _NoopLock())

    main.main([])

    assert loaded == ["config.yaml"]
    assert calls == [("browser", cfg)]


class _NoopLock:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False
