"""Library location."""

import os
from pathlib import Path

LIBRARY_ENV = "YTLEARN_LIBRARY"
DEFAULT_LIBRARY = Path("Documents/YTTranscript/library")


def library_root() -> Path:
    """Return the library root: $YTLEARN_LIBRARY if set, else the default path.

    Never the current directory.
    """
    value = os.environ.get(LIBRARY_ENV, "").strip()
    if value:
        return Path(value).expanduser()
    return Path.home() / DEFAULT_LIBRARY
