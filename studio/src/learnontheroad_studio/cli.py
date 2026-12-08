"""Command-line entry points for the shared local content pipeline."""

import argparse
import json
import multiprocessing
import sys
from collections.abc import Sequence
from pathlib import Path

from learnontheroad_studio import PACKAGE_FORMAT_VERSION, __version__
from learnontheroad_studio.allowlist import is_allowed_url
from learnontheroad_studio.language import default_course_language, validate_language
from learnontheroad_studio.messages import localize, resolve_cli_language
from learnontheroad_studio.pipeline import ProgressEvent, build_package, display_title, retitle_package
from learnontheroad_studio.server import serve

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_FAILURE = 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="learnontheroad-studio", description="LearnOnTheRoad Studio - local content pipeline"
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__} (clpkg v{PACKAGE_FORMAT_VERSION})"
    )
    parser.add_argument(
        "--lang",
        choices=["de", "en"],
        help="message language (default: CARLEARN_STUDIO_UI_LANGUAGE, then the OS locale, then de)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="Build a .clpkg course package from a Microsoft Learn URL")
    build.add_argument("url", help="https://learn.microsoft.com/... certification or learning path URL")
    build.add_argument("-o", "--output", default="course.clpkg", help="output package path")
    build.add_argument(
        "--language",
        choices=["de", "en"],
        help="course language for speech and content (default: language of the source page)",
    )
    build.add_argument(
        "--voice",
        choices=["female", "male"],
        help="narrator voice (default: the language's default voice; de: male, en: female)",
    )
    build.add_argument("--model", default="auto", help="Copilot model ID (default: auto)")
    build.add_argument(
        "--chapter-parallelism", type=int, choices=range(2, 6), default=2, help="parallel chapters (default: 2)"
    )
    build.add_argument("--title", help="course title (default: official title from the Learn page)")
    build.add_argument("--exam-code", help='exam code such as GH-200 (default: detected; "" removes it)')
    build.add_argument(
        "--instructions",
        help="optional authoring notes for the AI, e.g. focus on exam questions (max. 2000 characters)",
    )
    build.add_argument(
        "--ui-language",
        choices=["de", "en"],
        help="progress text language (alias of --lang for build)",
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


def _err(lang: str, key: str, **params: str) -> None:
    print(localize(key, lang, params), file=sys.stderr)


def selfcheck(lang: str = "de") -> int:
    from learnontheroad_studio.media import lexicon_entries, normalize_speech

    try:
        entries = {language: lexicon_entries(language) for language in ("de", "en")}
        samples = {language: normalize_speech("50 %", language) for language in ("de", "en")}
    except (OSError, ValueError) as error:
        _err(lang, "cli.lexicon_unavailable", error=str(error))
        return EXIT_FAILURE
    if 0 in entries.values() or samples != {"de": "50 Prozent", "en": "50 percent"}:
        _err(lang, "cli.lexicon_empty")
        return EXIT_FAILURE
    print(json.dumps({"version": __version__, "lexiconEntries": entries["de"], "lexicons": entries}))
    return EXIT_OK


def report_progress(event: ProgressEvent) -> None:
    print(f"{event.progress:3d}% {event.stage}: {event.message}", file=sys.stderr, flush=True)


def main(argv: Sequence[str] | None = None) -> int:
    multiprocessing.freeze_support()
    args = build_parser().parse_args(argv)
    lang = resolve_cli_language(getattr(args, "ui_language", None) or args.lang)
    if args.command == "build":
        if not is_allowed_url(args.url):
            _err(lang, "cli.url_not_allowed", url=args.url)
            return EXIT_USAGE
        try:
            language = validate_language(args.language or default_course_language(args.url))
            _err(lang, "cli.course_language", language=language)
            output = Path(args.output).resolve()
            result = build_package(
                args.url,
                language,
                output.parent,
                progress=report_progress,
                model=args.model,
                ui_language=lang,
                title=args.title,
                exam_code=args.exam_code,
                instructions=args.instructions,
                chapter_parallelism=args.chapter_parallelism,
                voice=args.voice,
            )
            if result.package_path != output:
                result.package_path.replace(output)
            print(f"{output}\nSHA-256: {result.sha256}")
            return EXIT_OK
        except (ValueError, RuntimeError, OSError) as error:
            _err(lang, "cli.error", error=str(error))
            return EXIT_FAILURE
    if args.command == "selfcheck":
        return selfcheck(lang)
    if args.command == "retitle":
        if args.title is None and args.exam_code is None and args.source_url is None:
            _err(lang, "cli.retitle_usage")
            return EXIT_USAGE
        try:
            result = retitle_package(
                Path(args.package).resolve(), title=args.title, exam_code=args.exam_code, source_url=args.source_url
            )
        except (ValueError, RuntimeError, OSError) as error:
            _err(lang, "cli.error", error=str(error))
            return EXIT_FAILURE
        print(f"{result.package_path}\n{display_title(result.title, result.exam_code)}\nSHA-256: {result.sha256}")
        return EXIT_OK
    try:
        serve(args.host, args.port)
    except (ValueError, OSError) as error:
        _err(lang, "cli.error", error=str(error))
        return EXIT_FAILURE
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
