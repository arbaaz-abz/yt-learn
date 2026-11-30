"""Outlet notes: who runs and funds a domain, and its leaning.

One ``outlets/<slug>.md`` per domain. A source belongs to the outlet whose
``domain`` equals its URL host or is a parent of it (``yale.edu`` covers
``news.yale.edu``); the most specific domain wins. Outlet notes are for the
agent's own weighing of sources and never a reason to drop one.
"""

import re
from urllib.parse import urlparse

from ytlearn.library import Doc, Library, relative

REQUIRED_FIELDS = ("domain", "name", "ownership", "funder", "leaning", "reliability", "updated")
OWNERSHIP_TYPES = ("state-controlled", "public-broadcaster", "government", "party", "private", "nonprofit",
                   "academic", "community", "individual", "unknown")
RELIABILITY_LEVELS = ("trusted", "usable-with-caveat", "unconfirmed", "refuted")
EVIDENCE_HEADING = "Evidence"
_EVIDENCE_RE = re.compile(rf"^## {EVIDENCE_HEADING}\s*$", re.IGNORECASE | re.MULTILINE)
_NEXT_SECTION_RE = re.compile(r"^## ", re.MULTILINE)
_CITATION_RE = re.compile(r"\[([a-z0-9]+(?:-[a-z0-9]+)+)\](?!\()")
_NON_SLUG_RE = re.compile(r"[^a-z0-9]+")
WWW_PREFIX = "www."


def host_of(url: str) -> str:
    """Lowercase host of ``url`` without ``www.``; empty when there is none."""
    host = (urlparse(str(url or "")).hostname or "").lower()
    return host.removeprefix(WWW_PREFIX)


def outlet_slug(domain: str) -> str:
    return _NON_SLUG_RE.sub("-", domain.lower()).strip("-")


def _domain(doc: Doc) -> str:
    return str(doc.meta.get("domain") or "").strip().lower().removeprefix(WWW_PREFIX)


def outlet_for(host: str, outlets: tuple[Doc, ...]) -> Doc | None:
    """The outlet note covering ``host``: exact domain, else the closest parent domain."""
    if not host:
        return None
    covering = tuple(o for o in outlets if _domain(o) and (host == _domain(o) or host.endswith("." + _domain(o))))
    return max(covering, key=lambda o: len(_domain(o)), default=None)


def _evidence_section(body: str) -> str:
    match = _EVIDENCE_RE.search(body)
    if not match:
        return ""
    rest = body[match.end():]
    end = _NEXT_SECTION_RE.search(rest)
    return rest[: end.start()] if end else rest


def _enum_warning(doc: Doc, field: str, allowed: tuple[str, ...]) -> tuple[str, ...]:
    value = str(doc.meta.get(field) or "").strip()
    if not value or value in allowed:
        return ()
    return (f"{field} '{value}' is not one of: {', '.join(allowed)}",)


def _note_problems(doc: Doc) -> tuple[str, ...]:
    missing = tuple(f"missing '{f}'" for f in REQUIRED_FIELDS if not str(doc.meta.get(f) or "").strip())
    enums = _enum_warning(doc, "ownership", OWNERSHIP_TYPES) + _enum_warning(doc, "reliability", RELIABILITY_LEVELS)
    uncited = () if _CITATION_RE.search(_evidence_section(doc.body)) else (f"'## {EVIDENCE_HEADING}' cites no source",)
    return missing + enums + uncited


def _note_warnings(lib: Library) -> tuple[str, ...]:
    owners: dict[str, str] = {}
    found: list[str] = []
    for doc in sorted(lib.outlets, key=lambda d: d.path.stem):
        rel, domain = relative(lib.root, doc.path), _domain(doc)
        found.extend(f"{rel}: {problem}" for problem in _note_problems(doc))
        if domain and domain in owners:
            found.append(f"{rel}: domain {domain} is also used by {owners[domain]}")
        elif domain:
            owners = {**owners, domain: rel}
    return tuple(found)


def _coverage_warnings(lib: Library) -> tuple[str, ...]:
    found: list[str] = []
    for doc in sorted(lib.sources, key=lambda d: d.path.stem):
        host = host_of(doc.meta.get("url"))
        if host and outlet_for(host, lib.outlets) is None:
            found.append(f"{relative(lib.root, doc.path)}: no outlet note for {host}; "
                         f"add outlets/{outlet_slug(host)}.md")
    return tuple(found)


def outlet_warnings(lib: Library) -> tuple[str, ...]:
    """Incomplete or duplicate outlet notes, and sources whose domain has no outlet note."""
    return _note_warnings(lib) + _coverage_warnings(lib)
