"""Launch the installed local UI; never load a remote page into the privileged webview."""

import argparse
import json
import multiprocessing
import os
import sys
import threading
from importlib.resources import files
from pathlib import Path

from learnontheroad_desktop import splash

_NATIVE_SUFFIXES = {".dll", ".pyd", ".exe"}
# Seconds the hidden main window may take to report its UI as loaded before startup fails.
STARTUP_TIMEOUT = 60


def unblock_bundle(root: Path) -> int:
    """Remove Mark-of-the-Web streams from bundled native files; best effort, returns the count removed."""
    removed = 0
    for path in root.rglob("*"):
        if path.suffix.lower() not in _NATIVE_SUFFIXES:
            continue
        try:
            Path(f"{path}:Zone.Identifier").unlink()
            removed += 1
        except OSError:
            pass
    return removed


def _main() -> None:
    parser = argparse.ArgumentParser(description="LearnOnTheRoad Studio desktop")
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--auth", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--identity", choices=("detect", "retitle"), help=argparse.SUPPRESS)
    parser.add_argument("--job", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--smoke", action="store_true", help="Check bundled pipeline and UI imports, then exit")
    parser.add_argument("--selfcheck", action="store_true", help="Check bundled studio data files, then exit")
    parser.add_argument("--gui-smoke", action="store_true", help="Initialize the real Windows webview, then exit")
    args = parser.parse_args()
    gui = not (args.selfcheck or args.identity or args.worker or args.auth or args.smoke or args.gui_smoke)
    if not gui:
        splash.close()
    if args.selfcheck:
        from learnontheroad_studio.cli import selfcheck

        sys.exit(selfcheck())
    font_dir = Path(str(files("learnontheroad_desktop").joinpath("fonts")))
    if font_dir.is_dir():
        os.environ.setdefault("CARLEARN_STUDIO_FONT_DIR", str(font_dir))
    if args.identity:
        from learnontheroad_desktop.worker import run_identity_task

        sys.exit(run_identity_task(args.identity, args.job))
    if args.worker or args.auth:
        from learnontheroad_desktop.worker import run_worker

        sys.exit(run_worker(args.worker, auth_only=args.auth))

    if gui:
        from learnontheroad_desktop.i18n import read_setting, resolve, set_language
        from learnontheroad_desktop.i18n import tr as early_tr
        from learnontheroad_desktop.paths import desktop_home

        splash.suppress_for_children()
        set_language(resolve(read_setting(desktop_home())))
        splash.status(early_tr("splash.runtime"))
    bundle = getattr(sys, "_MEIPASS", None)
    if sys.platform == "win32" and bundle:
        unblock_bundle(Path(bundle))
    from learnontheroad_desktop.runtime import configure_windows_runtime

    configure_windows_runtime()
    import webview

    from learnontheroad_desktop.controller import Bridge, Controller, close_allowed
    from learnontheroad_desktop.i18n import tr

    page = Path(str(files("learnontheroad_desktop").joinpath("web", "index.html")))
    if not page.is_file():
        if getattr(sys, "frozen", False):
            raise RuntimeError(tr("runtime.assembly", name="web/index.html"))
        raise RuntimeError(tr("app.uiMissing"))
    if args.gui_smoke:
        window = webview.create_window("Studio startup check", str(page), hidden=True)
        if window is None:
            raise RuntimeError(tr("app.windowFailed"))
        smoke_window = window
        loaded = threading.Event()

        def ready() -> None:
            if smoke_window.evaluate_js("document.getElementById('root') !== null"):
                loaded.set()
            smoke_window.destroy()

        window.events.loaded += ready
        timer = threading.Timer(45, window.destroy)
        timer.start()
        try:
            webview.start(gui="edgechromium", debug=False, private_mode=True)
        finally:
            timer.cancel()
        if not loaded.is_set():
            raise RuntimeError(tr("runtime.gui"))
        print(json.dumps({"gui": True, "renderer": "edgechromium"}))
        return
    if args.smoke:
        import lameenc
        import onnxruntime
        import sherpa_onnx
        import velopack  # noqa: F401  # update hooks and UpdateManager; must be bundled natively
        from copilot import CopilotClient
        from learnontheroad_studio.builder import run_build
        from learnontheroad_studio.media import _piper_phonemizer, lexicon_entries, normalize_german
        from learnontheroad_studio.renderer import _font
        from PIL import ImageFont

        from learnontheroad_desktop.runtime import process_architecture

        clr_loaded = False
        clr_runtime = ""
        if sys.platform == "win32":
            import clr  # type: ignore[import-untyped]  # noqa: F401  # loads Python.Runtime.dll like the webview does
            import pythonnet  # type: ignore[import-untyped]

            clr_loaded = True
            info = pythonnet.get_runtime_info()
            clr_runtime = info.kind if info else ""
        families = []
        for bold in (False, True):
            font = _font(24, bold=bold)
            families.append(font.getname()[0] if isinstance(font, ImageFont.FreeTypeFont) else "fallback")
        if any(name is None or "Atkinson" not in name for name in families):
            raise RuntimeError("Bundled Atkinson fonts could not be loaded")
        entries = lexicon_entries()
        if entries == 0 or normalize_german("50 %") != "50 Prozent":
            raise RuntimeError("Bundled German pronunciation lexicon is empty or not applied")
        phonemes = _piper_phonemizer("de").phonemize(["Lokaler Sprachtest."], strip=True)
        if not phonemes or not any(sentence.strip() for sentence in phonemes):
            raise RuntimeError("Bundled eSpeak frontend produced empty phonemes")
        print(
            json.dumps(
                {
                    "ui": page.is_file(),
                    "pipeline": callable(run_build),
                    "sdk": callable(CopilotClient),
                    "tts": bool(sherpa_onnx.__version__),
                    "phonemizer": True,
                    "mp3": callable(lameenc.Encoder),
                    "fonts": families,
                    "lexiconEntries": entries,
                    "clr": clr_loaded,
                    "clrRuntime": clr_runtime,
                    "architecture": process_architecture(),
                    "onnxruntime": onnxruntime.get_device(),
                }
            )
        )
        return
    from filelock import FileLock, Timeout

    from learnontheroad_desktop.paths import desktop_home

    root = desktop_home()
    root.mkdir(parents=True, exist_ok=True)
    instance = FileLock(root / "desktop.lock", timeout=0)
    controller: Controller | None = None
    fallback: threading.Timer | None = None
    try:
        instance.acquire()
        splash.status(tr("splash.ui"))
        controller = Controller(root)
        window = webview.create_window(
            "LearnOnTheRoad Studio",
            str(page),
            js_api=Bridge(controller),
            width=1280,
            height=900,
            min_size=(960, 720),
            background_color="#0C0E16",
            hidden=True,
        )
        if window is None:
            raise RuntimeError(tr("app.windowFailed"))
        controller.request_exit = window.destroy
        # Stay hidden behind the splash until the UI has loaded; an unready window is never shown.
        gate = splash.StartupGate(window.show, window.destroy)
        window.events.loaded += gate.ready
        fallback = threading.Timer(STARTUP_TIMEOUT, gate.timeout)
        fallback.daemon = True
        fallback.start()

        def ask(message: str) -> bool:
            if sys.platform != "win32":
                return True
            import ctypes

            # MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2 | MB_TOPMOST; IDYES == 6
            return bool(
                ctypes.windll.user32.MessageBoxW(None, message, "LearnOnTheRoad Studio", 0x4 | 0x30 | 0x100 | 0x40000)
                == 6
            )

        def closing() -> bool:
            # Returning False cancels the close; the production keeps running.
            return close_allowed(controller.has_active_job(), ask) if controller else True

        window.events.closing += closing
        window.events.closed += controller.close
        webview.start(gui="edgechromium", debug=False, private_mode=True)
        if gate.timed_out:
            raise RuntimeError(tr("app.startTimeout", seconds=STARTUP_TIMEOUT))
    except Exception as error:
        from learnontheroad_desktop.worker import safe_message

        message = tr("app.running") if isinstance(error, Timeout) else safe_message(str(error))
        raise RuntimeError(message) from error
    finally:
        if fallback:
            fallback.cancel()
        splash.close()
        if controller:
            controller.close()
        instance.release()


def main() -> None:
    multiprocessing.freeze_support()
    try:
        if sys.platform == "win32" and getattr(sys, "frozen", False):
            import velopack

            # Handles install/update/uninstall hooks (and exits for them); downloaded updates wait for confirmation.
            velopack.App().set_auto_apply_on_startup(False).run()
        _main()
    except Exception as error:
        from learnontheroad_desktop.i18n import tr

        splash.close()
        message = str(error)
        if sys.platform == "win32" and not any(flag in sys.argv for flag in ("--smoke", "--gui-smoke", "--selfcheck")):
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, tr("app.startError"), 0x10)
        else:
            print(message, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
