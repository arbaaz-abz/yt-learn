"""Load library documents and find videos."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from ytlearn.errors import InvalidUrlError
from ytlearn.frontmatter import split_front_matter
from ytlearn.video_id import parse_video_id

VIDEO_GLOB = "videos/*/transcript.md"
SESSION_GLOB = "videos/*/sessions/*.md"
TOPIC_GLOB = "topics/*.md"
SOURCE_GLOB = "sources/*.md"
OUTLET_GLOB = "outlets/*.md"


@dataclass(frozen=True)
class Doc:
    path: Path
    meta: Mapping
    body: str


@dataclass(frozen=True)
class Library:
    root: Path
    videos: tuple[Doc, ...]
    topics: tuple[Doc, ...]
    sources: tuple[Doc, ...]
    sessions: tuple[Doc, ...]
    errors: tuple[str, ...]  # "<relative path>: <problem>" for skipped files
    outlets: tuple[Doc, ...] = ()


def relative(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _load_doc(root: Path, path: Path) -> Doc | str:
    """Return a Doc, or an error string for an unreadable/unparsable file."""
    try:
        meta, body = split_front_matter(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as err:
        return f"{relative(root, path)}: cannot read file ({err.__class__.__name__})"
    except ValueError as err:
        return f"{relative(root, path)}: {err}"
    return Doc(path, MappingProxyType(meta), body)


def _load_kind(root: Path, pattern: str) -> tuple[tuple[Doc, ...], tuple[str, ...]]:
    loaded = tuple(_load_doc(root, path) for path in sorted(root.glob(pattern)))
    docs = tuple(item for item in loaded if isinstance(item, Doc))
    errors = tuple(item for item in loaded if isinstance(item, str))
    return docs, errors


def load_library(root: Path) -> Library:
    """Load every document under ``root``; unparsable files go to ``errors``."""
    globs = (VIDEO_GLOB, TOPIC_GLOB, SOURCE_GLOB, SESSION_GLOB, OUTLET_GLOB)
    kinds = tuple(_load_kind(root, p) for p in globs)
    (videos, _), (topics, _), (sources, _), (sessions, _), (outlets, _) = kinds
    errors = tuple(error for _, errs in kinds for error in errs)
    return Library(root, videos, topics, sources, sessions, errors, outlets)


def video_id_of(doc: Doc) -> str:
    """A video's ID is its folder name (``videos/<id>/transcript.md``)."""
    return doc.path.parent.name


def _parsed_id(query: str) -> str | None:
    try:
        return parse_video_id(query)
    except InvalidUrlError:
        return None


def find_videos(lib: Library, query: str) -> tuple[Doc, ...]:
    """Match by exact ID, by a URL that parses to an ID, or by all title words."""
    cleaned = query.strip()
    if not cleaned:
        return ()
    wanted = _parsed_id(cleaned)
    by_id = tuple(doc for doc in lib.videos if video_id_of(doc) == wanted)
    if by_id:
        return by_id
    words = cleaned.lower().split()
    return tuple(
        doc for doc in lib.videos
        if all(word in str(doc.meta.get("title") or "").lower() for word in words)
    )
