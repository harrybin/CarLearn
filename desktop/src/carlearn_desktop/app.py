"""Launch the installed local UI; never load a remote page into the privileged webview."""

import argparse
import json
import sys
from importlib.resources import files
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="CarLearn Studio desktop")
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--auth", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--smoke", action="store_true", help="Check bundled pipeline and UI imports, then exit")
    args = parser.parse_args()
    if args.worker or args.auth:
        from carlearn_desktop.worker import run_worker

        sys.exit(run_worker(args.worker, auth_only=args.auth))

    import webview

    from carlearn_desktop.controller import Bridge, Controller

    page = Path(str(files("carlearn_desktop").joinpath("web", "index.html")))
    if not page.is_file():
        raise RuntimeError("UI fehlt. Bitte in desktop zuerst npm ci und npm run build ausführen.")
    if args.smoke:
        import lameenc
        import onnxruntime  # noqa: F401
        import sherpa_onnx
        from carlearn_studio.builder import run_build
        from copilot import CopilotClient

        print(
            json.dumps(
                {
                    "ui": page.is_file(),
                    "pipeline": callable(run_build),
                    "sdk": callable(CopilotClient),
                    "tts": bool(sherpa_onnx.__version__),
                    "mp3": callable(lameenc.Encoder),
                }
            )
        )
        return
    from filelock import FileLock, Timeout

    from carlearn_desktop.controller import desktop_home

    root = desktop_home()
    root.mkdir(parents=True, exist_ok=True)
    instance = FileLock(root / "desktop.lock", timeout=0)
    controller: Controller | None = None
    try:
        instance.acquire()
        controller = Controller(root)
        window = webview.create_window(
            "CarLearn Studio",
            str(page),
            js_api=Bridge(controller),
            width=1280,
            height=900,
            min_size=(960, 720),
            background_color="#0C0E16",
        )
        if window is None:
            raise RuntimeError("WebView2 window could not be created")
        window.events.closed += controller.close
        webview.start(gui="edgechromium", debug=False, private_mode=True)
    except Exception as error:
        from carlearn_desktop.worker import safe_message

        message = "CarLearn Studio läuft bereits." if isinstance(error, Timeout) else safe_message(str(error))
        if sys.platform == "win32":
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, "CarLearn Studio - Startfehler", 0x10)
        else:
            raise
    finally:
        if controller:
            controller.close()
        instance.release()


if __name__ == "__main__":
    main()
