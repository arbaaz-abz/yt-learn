"""Errors with one user-readable message each (``str(err)``)."""


class YttError(Exception):
    """Base error; the CLI prints ``str(err)`` and exits 1."""


class InvalidUrlError(YttError):
    """The input is not a YouTube video URL or ID."""


class VideoUnavailableError(YttError):
    """The video is private, removed, live, age-restricted or unplayable."""


class NonEnglishError(YttError):
    """The video is not in English."""


class BlockedError(YttError):
    """YouTube is blocking requests from this machine."""


class TranscriptionError(YttError):
    """Local speech-to-text failed."""
