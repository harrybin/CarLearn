"""Command-line entry points for the shared local content pipeline."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from carlearn_studio import PACKAGE_FORMAT_VERSION, __version__
from carlearn_studio.allowlist import is_allowed_url
from carlearn_studio.language import detect_language, validate_language
from carlearn_studio.pipeline import ProgressEvent, build_package, display_title, retitle_package
from carlearn_studio.server import serve

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_FAILURE = 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="carlearn-studio", description="CarLearn Studio - local content pipeline")
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__} (clpkg v{PACKAGE_FORMAT_VERSION})"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="Build a .clpkg course package from a Microsoft Learn URL")
    build.add_argument("url", help="https://learn.microsoft.com/... certification or learning path URL")
    build.add_argument("-o", "--output", default="course.clpkg", help="output package path")
    build.add_argument("--language", choices=["de", "en"], help="speech and source language")
    build.add_argument("--model", default="auto", help="Copilot model ID (default: auto)")
    build.add_argument("--title", help="course title (default: official title from the Learn page)")
    build.add_argument("--exam-code", help='exam code such as GH-200 (default: detected; "" removes it)')
    build.add_argument(
        "--instructions",
        help="optional authoring notes for the AI, e.g. focus on exam questions (max. 2000 characters)",
    )
    build.add_argument(
        "--ui-language",
        choices=["de", "en"],
        help="progress text language (default: CARLEARN_STUDIO_UI_LANGUAGE or de)",
    )

    retitle = sub.add_parser("retitle", help="Change title and exam code of a built package and re-sign it")
    retitle.add_argument("package", help="path to a .clpkg built by this Studio")
    retitle.add_argument("--title", help="new course title")
    retitle.add_argument("--exam-code", help='new exam code such as GH-200 ("" removes it)')
    retitle.add_argument("--source-url", help='original https URL stored as originalUrl ("" removes it)')

    server = sub.add_parser("serve", help="Serve the pairing/job API for the phone app on the local network")
    server.add_argument("--host", default="127.0.0.1", help="specific private LAN IPv4 address")
    server.add_argument("--port", type=int, default=8765)

    sub.add_parser("selfcheck", help="Verify bundled resources (for example in the packaged EXE)")
    return parser


def selfcheck() -> int:
    from carlearn_studio.media import lexicon_entries, normalize_german

    try:
        entries = lexicon_entries()
        sample = normalize_german("50 %")
    except (OSError, ValueError) as error:
        print(f"error: German pronunciation lexicon unavailable: {error}", file=sys.stderr)
        return EXIT_FAILURE
    if entries == 0 or sample != "50 Prozent":
        print("error: German pronunciation lexicon is empty or not applied", file=sys.stderr)
        return EXIT_FAILURE
    print(json.dumps({"version": __version__, "lexiconEntries": entries}))
    return EXIT_OK


def report_progress(event: ProgressEvent) -> None:
    print(f"{event.progress:3d}% {event.stage}: {event.message}", file=sys.stderr, flush=True)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "build":
        if not is_allowed_url(args.url):
            print(f"error: URL not allowed (https://learn.microsoft.com only): {args.url}", file=sys.stderr)
            return EXIT_USAGE
        language = args.language or detect_language(args.url)
        if language is None:
            if not sys.stdin.isatty():
                print("error: language is ambiguous; specify --language de or en", file=sys.stderr)
                return EXIT_USAGE
            language = input("Sprache / language (de/en): ").strip()
        try:
            language = validate_language(language)
            output = Path(args.output).resolve()
            result = build_package(
                args.url,
                language,
                output.parent,
                progress=report_progress,
                model=args.model,
                ui_language=args.ui_language,
                title=args.title,
                exam_code=args.exam_code,
                instructions=args.instructions,
            )
            if result.package_path != output:
                result.package_path.replace(output)
            print(f"{output}\nSHA-256: {result.sha256}")
            return EXIT_OK
        except (ValueError, RuntimeError, OSError) as error:
            print(f"error: {error}", file=sys.stderr)
            return EXIT_FAILURE
    if args.command == "selfcheck":
        return selfcheck()
    if args.command == "retitle":
        if args.title is None and args.exam_code is None and args.source_url is None:
            print("error: specify --title, --exam-code and/or --source-url", file=sys.stderr)
            return EXIT_USAGE
        try:
            result = retitle_package(
                Path(args.package).resolve(), title=args.title, exam_code=args.exam_code, source_url=args.source_url
            )
        except (ValueError, RuntimeError, OSError) as error:
            print(f"error: {error}", file=sys.stderr)
            return EXIT_FAILURE
        print(f"{result.package_path}\n{display_title(result.title, result.exam_code)}\nSHA-256: {result.sha256}")
        return EXIT_OK
    try:
        serve(args.host, args.port)
    except (ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_FAILURE
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
