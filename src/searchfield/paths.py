"""Dotted path resolution for search sources."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .errors import PathResolutionError

_MISSING = object()


def get_value_by_path(obj: Any, path: str, default: Any = None) -> Any:
    """Resolve a dotted path against an object, mapping, or sequence.

    Missing data returns ``default``: an empty path, ``None`` in the chain,
    a missing attribute, a missing mapping key, or a sequence index past the
    end. ``AttributeError`` raised by a property is missing data. Any other
    exception raised by a property propagates.

    Numeric segments index sequences, including strings, when the current
    value is not a mapping and has no attribute of that name. A digit key on
    a mapping looks up that string key and does not index the mapping.
    Indexing a value that does not support it raises ``PathResolutionError``.

    Args:
        obj: Root value to read.
        path: Dotted path such as ``contact.lastname`` or ``items.0``.
        default: Value returned when the path does not resolve.

    Returns:
        The resolved value, or ``default`` when the path is missing.
    """
    if not path:
        return default
    current = obj
    for key in path.split("."):
        if current is None:
            return default
        resolved = _resolve_segment(current, key)
        if resolved is _MISSING:
            return default
        current = resolved
    return current


def _resolve_segment(current: Any, key: str) -> Any:
    if isinstance(current, Mapping):
        return _resolve_mapping(current, key)
    try:
        return getattr(current, key)
    except AttributeError:
        if key.isdigit():
            return _resolve_index(current, int(key))
        return _MISSING


def _resolve_mapping(current: Mapping[Any, Any], key: str) -> Any:
    if key not in current:
        return _MISSING
    return current[key]


def _resolve_index(current: Any, index: int) -> Any:
    try:
        return current[index]
    except IndexError:
        return _MISSING
    except TypeError as exc:
        raise PathResolutionError(
            f"Path segment {index} cannot index {type(current).__name__}."
        ) from exc
