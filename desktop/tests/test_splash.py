import sys
import threading
import types
from pathlib import Path

import pytest

from learnontheroad_desktop import app, splash


class FakeSplash(types.ModuleType):
    def __init__(self, alive: bool = True, fail: bool = False) -> None:
        super().__init__("pyi_splash")
        self.alive, self.fail = alive, fail
        self.texts: list[str] = []
        self.closed = 0

    def is_alive(self) -> bool:
        return self.alive

    def update_text(self, text: str) -> None:
        if self.fail:
            raise RuntimeError("splash IPC lost")
        self.texts.append(text)

    def close(self) -> None:
        if self.fail:
            raise RuntimeError("splash IPC lost")
        self.closed += 1
        self.alive = False


def test_splash_calls_are_noops_without_a_frozen_splash(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "pyi_splash", None)
    splash.status("Loading")
    splash.close()


def test_splash_updates_and_closes_only_while_alive(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSplash()
    monkeypatch.setitem(sys.modules, "pyi_splash", fake)
    splash.status("Loading")
    splash.close()
    splash.close()
    splash.status("late")
    assert fake.texts == ["Loading"]
    assert fake.closed == 1


def test_splash_errors_never_break_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "pyi_splash", FakeSplash(fail=True))
    splash.status("Loading")
    splash.close()


def test_children_suppress_the_splash_but_relaunches_show_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(splash.SUPPRESS, raising=False)
    splash.suppress_for_children()
    assert splash.SUPPRESS in __import__("os").environ
    assert splash.SUPPRESS not in splash.launch_environment()


def test_reveal_shows_window_and_closes_splash_once(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSplash()
    monkeypatch.setitem(sys.modules, "pyi_splash", fake)
    shown: list[int] = []
    reveal = splash.reveal_once(lambda: shown.append(1))
    threads = [threading.Thread(target=reveal) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    reveal()
    assert shown == [1]
    assert fake.closed == 1


def test_reveal_closes_splash_even_if_showing_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSplash()
    monkeypatch.setitem(sys.modules, "pyi_splash", fake)

    def broken() -> None:
        raise RuntimeError("window gone")

    with pytest.raises(RuntimeError):
        splash.reveal_once(broken)()
    assert fake.closed == 1


def test_non_gui_modes_close_the_splash_immediately(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSplash()
    monkeypatch.setitem(sys.modules, "pyi_splash", fake)
    monkeypatch.setattr(sys, "argv", ["studio", "--selfcheck"])
    monkeypatch.setattr("learnontheroad_studio.cli.selfcheck", lambda: 0)
    with pytest.raises(SystemExit):
        app._main()
    assert fake.closed == 1


def test_startup_error_closes_splash_before_reporting(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeSplash()
    monkeypatch.setitem(sys.modules, "pyi_splash", fake)
    monkeypatch.setattr(sys, "platform", "linux")

    def fail() -> None:
        assert fake.closed == 0
        raise RuntimeError("WebView2 missing")

    monkeypatch.setattr(app, "_main", fail)
    with pytest.raises(SystemExit):
        app.main()
    assert fake.closed == 1
    assert "WebView2 missing" in capsys.readouterr().err
