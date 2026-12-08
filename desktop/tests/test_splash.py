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


def test_ready_shows_window_and_closes_splash_once(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSplash()
    monkeypatch.setitem(sys.modules, "pyi_splash", fake)
    shown: list[int] = []
    gate = splash.StartupGate(lambda: shown.append(1), lambda: pytest.fail("must not abandon a ready window"))
    threads = [threading.Thread(target=gate.ready) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    gate.ready()
    gate.timeout()
    assert shown == [1]
    assert fake.closed == 1
    assert not gate.timed_out


def test_timeout_never_shows_unready_window(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSplash()
    monkeypatch.setitem(sys.modules, "pyi_splash", fake)
    abandoned: list[int] = []
    gate = splash.StartupGate(lambda: pytest.fail("unready window must stay hidden"), lambda: abandoned.append(1))
    gate.timeout()
    gate.ready()  # a late "loaded" event after the timeout is ignored
    assert gate.timed_out
    assert abandoned == [1]
    assert fake.closed == 1


def test_ready_closes_splash_even_if_showing_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSplash()
    monkeypatch.setitem(sys.modules, "pyi_splash", fake)

    def broken() -> None:
        raise RuntimeError("window gone")

    with pytest.raises(RuntimeError):
        splash.StartupGate(broken, lambda: None).ready()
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


class _Event(list):  # type: ignore[type-arg]
    def __iadd__(self, handler: object) -> "_Event":
        self.append(handler)
        return self


class _NeverLoadedWindow:
    def __init__(self) -> None:
        self.events = types.SimpleNamespace(loaded=_Event(), closing=_Event(), closed=_Event())
        self.shown = False
        self.gone = threading.Event()

    def show(self) -> None:
        self.shown = True

    def destroy(self) -> None:
        self.gone.set()


def test_ui_load_timeout_fails_startup_without_showing_window(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from learnontheroad_desktop import i18n, runtime

    fake = FakeSplash()
    monkeypatch.setitem(sys.modules, "pyi_splash", fake)
    window = _NeverLoadedWindow()

    def start(**_: object) -> None:
        assert window.gone.wait(10), "timeout must close the hidden window"

    monkeypatch.setitem(
        sys.modules,
        "webview",
        types.SimpleNamespace(create_window=lambda *_a, **_k: window, start=start),
    )
    monkeypatch.setattr(runtime, "configure_windows_runtime", lambda: None)
    monkeypatch.setattr(app, "STARTUP_TIMEOUT", 0.05)
    monkeypatch.setenv("CARLEARN_DESKTOP_HOME", str(tmp_path))
    (tmp_path / "settings.json").write_text('{"language": "en"}', encoding="utf-8")
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "index.html").write_text("<!doctype html>", encoding="utf-8")
    monkeypatch.setattr(app, "files", lambda _package: tmp_path)
    monkeypatch.setattr(sys, "argv", ["studio"])
    try:
        with pytest.raises(RuntimeError, match="did not load"):
            app._main()
    finally:
        i18n.set_language("de")
    assert not window.shown
    assert fake.closed >= 1
