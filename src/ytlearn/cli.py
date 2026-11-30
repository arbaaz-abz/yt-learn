"""``ytt`` command line: fetch, find, index, init, verify."""

import argparse
import signal
import sys
from datetime import date
from pathlib import Path

from ytlearn.config import library_root
from ytlearn.errors import YttError
from ytlearn.fetch import DEFAULT_ENGINE, fetch_video
from ytlearn.index import check_library, render_index
from ytlearn.library import find_videos, load_library, video_id_of
from ytlearn.pagefetch import fetch_page_text
from ytlearn.quotecheck import FAILED, UNREACHABLE, VERIFIED, SourceCheck, unreachable_sources, verify_sources
from ytlearn.review import due_lines, review_rows
from ytlearn.storage import AGENTS_BACKUP, agents_is_current, ensure_library, update_agents, write_atomic
from ytlearn.timefmt import parse_ts
from ytlearn.whisper import ENGINES

INDEX_FILE = "index.md"
EXIT_OK = 0
EXIT_ERROR = 1


def _warning_count(count: int) -> str:
    return f"{count} warning" if count == 1 else f"{count} warnings"


def rebuild_index(root: Path) -> tuple[str, ...]:
    """Write ``index.md`` and return the library warnings."""
    ensure_library(root)
    lib = load_library(root)
    write_atomic(root / INDEX_FILE, render_index(lib))
    return check_library(lib)


def _cmd_fetch(args: argparse.Namespace) -> int:
    result = fetch_video(
        args.value, refresh=args.refresh, force_local=args.force_local, fast=args.fast, engine=args.engine,
        until=args.until,
    )
    if not result.created:
        print("Already in the library; use --refresh to fetch it again.", file=sys.stderr)
    if result.notice:
        print(f"ytt: {result.notice}", file=sys.stderr)
    print(result.path)
    rebuild_index(library_root())
    return EXIT_OK


def _cmd_find(args: argparse.Namespace) -> int:
    query = " ".join(args.words)
    matches = find_videos(load_library(library_root()), query)
    if not matches:
        print(f"No saved video matches '{query}'", file=sys.stderr)
        return EXIT_ERROR
    for doc in matches:
        print(f"{video_id_of(doc)}\t{doc.meta.get('title') or ''}\t{doc.path}")
    return EXIT_OK


def _today() -> date:
    return date.today()


def _cmd_index(args: argparse.Namespace) -> int:
    root = library_root()
    warnings = rebuild_index(root)
    for warning in warnings:
        print(f"warning: {warning}")
    lib = load_library(root)
    unreadable = unreachable_sources(lib)
    if unreadable:
        print(f"note: page unreadable, quotes not machine-checked: {', '.join(unreadable)}")
    due = due_lines(review_rows(lib.sessions), _today())
    if due:
        print(f"due for review: {' · '.join(due)}")
    print(_warning_count(len(warnings)))
    return EXIT_OK


STATUS_LABELS = {VERIFIED: "verified", FAILED: "FAILED", UNREACHABLE: "unreachable"}
STATUS_WIDTH = 12


def _print_check(check: SourceCheck) -> None:
    print(f"{STATUS_LABELS[check.status]:<{STATUS_WIDTH}} {check.slug}  {check.reason}")
    for result in check.results:
        if result.problem:
            print(f'  - {result.problem}: "{result.quote}"')
            print(f"    claim: {result.claim}")


def _cmd_verify(args: argparse.Namespace) -> int:
    lib = load_library(library_root())
    checks = verify_sources(lib, tuple(args.slugs), args.all, fetch_page_text, date.today().isoformat())
    if not checks:
        print("Nothing to check: every source's current quotes were checked.")
        return EXIT_OK
    for check in checks:
        _print_check(check)
    counts = {status: sum(1 for c in checks if c.status == status) for status in STATUS_LABELS}
    print(f"{len(checks)} checked: {counts[VERIFIED]} verified, {counts[FAILED]} failed, "
          f"{counts[UNREACHABLE]} unreachable")
    return EXIT_ERROR if counts[FAILED] else EXIT_OK


def _cmd_init(args: argparse.Namespace) -> int:
    root = library_root()
    ensure_library(root)
    print(f"Library ready at {root}")
    if args.update and update_agents(root):
        print(f"Updated AGENTS.md to the current schema (old copy: {AGENTS_BACKUP})")
    elif not agents_is_current(root):
        print("AGENTS.md is out of date; run `ytt init --update` to replace it "
              f"(the old copy is kept as {AGENTS_BACKUP})")
    return EXIT_OK


def _time_arg(text: str) -> float:
    try:
        return parse_ts(text)
    except ValueError as err:
        raise argparse.ArgumentTypeError(str(err)) from err


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ytt", description="Save YouTube transcripts to a local library.")
    commands = parser.add_subparsers(dest="command", required=True)

    fetch = commands.add_parser("fetch", help="save a video's transcript and print its path")
    fetch.add_argument("value", help="YouTube URL or 11-character video ID")
    fetch.add_argument("--refresh", action="store_true", help="fetch again even if already saved")
    fetch.add_argument("--force-local", action="store_true",
                       help="skip YouTube captions and transcribe locally (implies --refresh)")
    fetch.add_argument("--fast", action="store_true",
                       help="use YouTube captions only (manual, else auto); no local model")
    fetch.add_argument("--until", type=_time_arg, metavar="TIME",
                       help="keep only the start of the video, up to TIME (e.g. 30:00, 1:15:00, 30m)")
    fetch.add_argument("--engine", choices=ENGINES, default=DEFAULT_ENGINE,
                       help="local transcription engine (default: parakeet)")
    fetch.set_defaults(handler=_cmd_fetch)

    find = commands.add_parser("find", help="find saved videos by ID, URL or title words")
    find.add_argument("words", nargs="+", help="ID, URL, or words that must all appear in the title")
    find.set_defaults(handler=_cmd_find)

    index = commands.add_parser("index", help="rebuild index.md and check the library")
    index.set_defaults(handler=_cmd_index)

    init = commands.add_parser("init", help="create the library folder and AGENTS.md")
    init.add_argument("--update", action="store_true",
                      help=f"replace an out-of-date AGENTS.md with the current schema (old copy: {AGENTS_BACKUP})")
    init.set_defaults(handler=_cmd_init)

    verify = commands.add_parser(
        "verify", help="check that each source note's quotes are on its page (default: new or changed notes)")
    verify.add_argument("slugs", nargs="*", help="source slugs to check (default: new or changed, and pages unreachable before today)")
    verify.add_argument("--all", action="store_true", help="check every source again")
    verify.set_defaults(handler=_cmd_verify)
    return parser


def _exit_on_signal(signum: int, frame) -> None:
    sys.exit(128 + signum)


def install_signal_handlers() -> None:
    """Turn SIGTERM into SystemExit so ``with`` blocks (temp audio) clean up when a run is killed."""
    signal.signal(signal.SIGTERM, _exit_on_signal)


def main(argv: list[str] | None = None) -> int:
    """Run ``ytt``; YttError prints one message to stderr and returns 1."""
    args = build_parser().parse_args(argv)
    install_signal_handlers()
    try:
        return args.handler(args)
    except YttError as err:
        print(f"ytt: {err}", file=sys.stderr)
        return EXIT_ERROR
