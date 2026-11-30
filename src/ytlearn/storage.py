"""Atomic file writes and library creation."""

import os
import tempfile
from importlib.resources import files
from pathlib import Path

LIBRARY_DIRS = ("videos", "topics", "sources", "outlets")
AGENTS_FILE = "AGENTS.md"
AGENTS_BACKUP = "AGENTS.md.bak"


def write_atomic(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` via a sibling temp file and ``os.replace``.

    Readers see either the old file or the new one, never a partial write.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def agents_template() -> str:
    """Return the packaged library schema (AGENTS.md)."""
    return files("ytlearn").joinpath("templates", AGENTS_FILE).read_text(encoding="utf-8")


def ensure_library(root: Path) -> None:
    """Create the library layout and AGENTS.md if missing; never overwrite."""
    for name in LIBRARY_DIRS:
        (root / name).mkdir(parents=True, exist_ok=True)
    agents = root / AGENTS_FILE
    if not agents.exists():
        write_atomic(agents, agents_template())


def agents_is_current(root: Path) -> bool:
    """True when the library's AGENTS.md matches the packaged schema."""
    agents = root / AGENTS_FILE
    return agents.exists() and agents.read_text(encoding="utf-8") == agents_template()


def update_agents(root: Path) -> bool:
    """Replace an out-of-date AGENTS.md with the packaged schema, keeping the old copy.

    Returns True when the file was replaced.
    """
    if agents_is_current(root):
        return False
    agents = root / AGENTS_FILE
    if agents.exists():
        write_atomic(root / AGENTS_BACKUP, agents.read_text(encoding="utf-8"))
    write_atomic(agents, agents_template())
    return True
