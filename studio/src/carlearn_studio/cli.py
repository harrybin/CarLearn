"""Command line entry point. The actual pipeline (crawl → Copilot → visuals → TTS → .clpkg) arrives in M2."""

import argparse
import sys
from collections.abc import Sequence

from carlearn_studio import PACKAGE_FORMAT_VERSION, __version__
from carlearn_studio.allowlist import is_allowed_url

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_NOT_IMPLEMENTED = 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="carlearn-studio", description="CarLearn Studio - local content pipeline")
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__} (clpkg v{PACKAGE_FORMAT_VERSION})"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="Build a .clpkg course package from a Microsoft Learn URL")
    build.add_argument("url", help="https://learn.microsoft.com/... certification or learning path URL")
    build.add_argument("-o", "--output", default="course.clpkg", help="output package path")

    sub.add_parser("serve", help="Serve the pairing/job API for the phone app on the local network")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "build":
        if not is_allowed_url(args.url):
            print(f"error: URL not allowed (https://learn.microsoft.com only): {args.url}", file=sys.stderr)
            return EXIT_USAGE
        print(f"build {args.url} -> {args.output}: pipeline not implemented yet (milestone M2)", file=sys.stderr)
        return EXIT_NOT_IMPLEMENTED
    print("serve: pairing server not implemented yet (milestone M3)", file=sys.stderr)
    return EXIT_NOT_IMPLEMENTED


if __name__ == "__main__":
    raise SystemExit(main())
