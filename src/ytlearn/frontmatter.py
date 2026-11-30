"""Split YAML front matter from a Markdown document."""

import yaml

DELIMITER = "---"


def _yaml_problem(err: yaml.YAMLError) -> str:
    problem = getattr(err, "problem", None) or "syntax error"
    mark = getattr(err, "problem_mark", None)
    return f"{problem} (line {mark.line + 1})" if mark else problem


def split_front_matter(text: str) -> tuple[dict, str]:
    """Return ``(front matter dict, body)``.

    Raises ValueError with a short reason when the front matter is missing,
    unclosed, not valid YAML, or not a mapping.
    """
    lines = text.replace("\r\n", "\n").removeprefix("﻿").split("\n")
    if not lines or lines[0].strip() != DELIMITER:
        raise ValueError("front matter is missing (file must start with '---')")
    end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == DELIMITER), None)
    if end is None:
        raise ValueError("front matter is not closed (no second '---' line)")
    try:
        meta = yaml.safe_load("\n".join(lines[1:end]))
    except yaml.YAMLError as err:
        raise ValueError(f"front matter is not valid YAML: {_yaml_problem(err)}") from err
    if meta is None:
        meta = {}
    if not isinstance(meta, dict):
        raise ValueError("front matter must be a mapping of fields")
    return meta, "\n".join(lines[end + 1:])
