"""Normalization for stored search text and queries.

Text is prepared with NFKD and case folding. Letters, numbers, and combining
marks stay in tokens. Other Unicode categories are token boundaries.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from django.utils.module_loading import import_string

from .errors import SearchFieldConfigError, SearchFieldError, SearchFieldValueError

BOUNDARY_UNICODE = "unicode"
BOUNDARY_EXTEND = "extend"
BOUNDARY_REPLACE = "replace"
BOUNDARY_MODES = frozenset({BOUNDARY_UNICODE, BOUNDARY_EXTEND, BOUNDARY_REPLACE})

DEFAULT_SEPARATOR = "_"
DEFAULT_BOUNDARY_CATEGORIES = ("C", "P", "S", "Z")

SURROGATE_START = 0xD800
SURROGATE_END = 0xDFFF

VALID_CATEGORIES = frozenset(
    {
        "L",
        "Lu",
        "Ll",
        "Lt",
        "Lm",
        "Lo",
        "M",
        "Mn",
        "Mc",
        "Me",
        "N",
        "Nd",
        "Nl",
        "No",
        "P",
        "Pc",
        "Pd",
        "Ps",
        "Pe",
        "Pi",
        "Pf",
        "Po",
        "S",
        "Sm",
        "Sc",
        "Sk",
        "So",
        "Z",
        "Zs",
        "Zl",
        "Zp",
        "C",
        "Cc",
        "Cf",
        "Cs",
        "Co",
        "Cn",
    }
)

BoundaryProcessor = Callable[[str], list[str]]


@dataclass(frozen=True)
class SearchOptions:
    """Resolved options shared by indexing and query normalization."""

    source_fields: tuple[str, ...]
    separator: str
    replace_chars: tuple[str, ...] | None
    boundary_mode: str
    boundary_categories: tuple[str, ...]
    accent_insensitive: bool
    processor: BoundaryProcessor
    processor_path: str | None


def normalize_search_text(value: str, **options: Any) -> str:
    """Normalize one string with the same options as a search field.

    Args:
        value: Source or query text.
        **options: Field options other than ``source_fields``.

    Returns:
        Joined tokens, or an empty string when the text has no tokens.

    Raises:
        SearchFieldConfigError: The options are invalid.
        SearchFieldError: The text contains a surrogate code point.
    """
    resolved = build_options(source_fields=("value",), **options)
    if not isinstance(value, str):
        raise SearchFieldValueError("normalize_search_text expects a string.")
    rendered = render_source_value(value, resolved)
    return rendered or ""


def search_tokens(value: str, **options: Any) -> list[str]:
    """Return the tokens a query or source string produces.

    Args:
        value: Source or query text.
        **options: Field options other than ``source_fields``.

    Returns:
        Tokens in order. Empty segments are omitted.
    """
    resolved = build_options(source_fields=("value",), **options)
    if not isinstance(value, str):
        raise SearchFieldValueError("search_tokens expects a string.")
    return tokens_from_text(value, resolved)


def build_options(
    source_fields: Sequence[str],
    separator: str = DEFAULT_SEPARATOR,
    replace_chars: Sequence[str] | None = None,
    boundary_mode: str | None = None,
    boundary_categories: Sequence[str] | None = None,
    boundary_processor: BoundaryProcessor | str | None = None,
    accent_insensitive: bool = False,
) -> SearchOptions:
    """Validate field options and return the resolved policy.

    Args:
        source_fields: Dotted paths copied into the stored value.
        separator: String inserted between tokens.
        replace_chars: Extra boundary characters for ``extend`` or ``replace``.
        boundary_mode: ``unicode``, ``extend``, or ``replace``.
        boundary_categories: Unicode category prefixes used as boundaries.
        boundary_processor: Importable module-level splitter.
        accent_insensitive: Remove combining marks after NFKD when true.

    Returns:
        Options used for both stored values and queries.

    Raises:
        SearchFieldConfigError: An option contradicts the policy.
    """
    processor, processor_path = _resolve_processor(boundary_processor)
    mode, chars, categories = _resolve_boundaries(
        boundary_mode,
        replace_chars,
        boundary_categories,
        processor,
    )
    checked_separator = _validate_separator(
        separator,
        boundary_mode=mode,
        categories=categories,
        replace_chars=chars,
        accent_insensitive=accent_insensitive,
        processor=processor,
    )
    return SearchOptions(
        source_fields=_source_fields(source_fields),
        separator=checked_separator,
        replace_chars=chars,
        boundary_mode=mode,
        boundary_categories=categories,
        accent_insensitive=bool(accent_insensitive),
        processor=processor,
        processor_path=processor_path,
    )


def render_source_value(value: Any, options: SearchOptions) -> str | None:
    """Format one source value and normalize it.

    Args:
        value: Source value. ``None`` and ``""`` contribute nothing.
        options: Resolved field policy.

    Returns:
        The stored fragment for this source, or ``None`` when it is empty.

    Raises:
        SearchFieldValueError: The value type is not supported.
        SearchFieldError: Normalization rejected the text.
    """
    if value is None or value == "":
        return None
    rendered = _join_tokens(tokens_from_text(_format_literal(value), options), options.separator)
    return rendered or None


def tokens_from_text(value: str, options: SearchOptions) -> list[str]:
    """Tokenize text that has already been formatted as a string.

    Args:
        value: Query text or a formatted source literal.
        options: Resolved field policy.

    Returns:
        Non-empty tokens in order.
    """
    prepared = prepare_text(value, accent_insensitive=options.accent_insensitive)
    return _split_prepared(prepared, options)


def prepare_text(text: str, *, accent_insensitive: bool) -> str:
    """Apply NFKD, case folding, and the optional mark filter.

    Args:
        text: Raw text.
        accent_insensitive: Drop Unicode marks (category ``M*``) when true.

    Returns:
        Prepared text. Marks remain unless ``accent_insensitive`` is true.

    Raises:
        SearchFieldError: ``text`` contains a surrogate code point.
    """
    reject_surrogates(text)
    prepared = unicodedata.normalize("NFKD", text).casefold()
    prepared = unicodedata.normalize("NFKD", prepared)
    reject_surrogates(prepared)
    if accent_insensitive:
        return "".join(char for char in prepared if not _is_mark(char))
    return prepared


def reject_surrogates(text: str) -> None:
    """Raise when ``text`` contains a UTF-16 surrogate code point.

    Args:
        text: Candidate text.

    Raises:
        SearchFieldError: A surrogate is present. Surrogates are never
            indexed and are never treated as silent boundaries.
    """
    for char in text:
        code = ord(char)
        if SURROGATE_START <= code <= SURROGATE_END:
            raise SearchFieldError(
                f"Invalid surrogate code point U+{code:04X} cannot be normalized."
            )


def category_boundaries(
    text: str,
    categories: Sequence[str] | None = None,
) -> list[str]:
    """Split prepared text on Unicode character categories.

    The input is expected to already be NFKD casefolded. Surrogates raise
    instead of becoming tokens. This function is the default boundary
    processor and must stay importable as
    ``searchfield.normalize.category_boundaries``.

    Args:
        text: Prepared text.
        categories: Category prefixes treated as boundaries. ``None`` selects
            ``C*``, ``P*``, ``S*``, and ``Z*``. An empty sequence selects no
            category, so every character stays in the token.

    Returns:
        Tokens with boundary characters removed.
    """
    selected = DEFAULT_BOUNDARY_CATEGORIES if categories is None else categories
    return _split(text, lambda char: category_is_boundary(char, selected))


def category_is_boundary(char: str, categories: Sequence[str]) -> bool:
    """Return whether ``char`` belongs to one of ``categories``.

    Args:
        char: Single character.
        categories: Unicode category prefixes such as ``P`` or ``Zs``.

    Returns:
        True when ``unicodedata.category`` starts with a selected prefix.
    """
    category = unicodedata.category(char)
    return any(category.startswith(prefix) for prefix in categories)


def split_on_characters(text: str, characters: Sequence[str]) -> list[str]:
    """Split ``text`` on an explicit character set.

    Characters outside the set stay in the token. They are not discarded, so
    neighboring words do not merge. An empty set returns one token containing
    the whole text.

    Args:
        text: Prepared text.
        characters: Characters that separate tokens.

    Returns:
        Tokens with the boundary characters removed.
    """
    selected = frozenset(characters)
    if not selected:
        return [text] if text else []
    return _split(text, lambda char: char in selected)


def _split(text: str, is_boundary: Callable[[str], bool]) -> list[str]:
    tokens: list[str] = []
    current: list[str] = []
    for char in text:
        _reject_one_surrogate(char)
        if is_boundary(char):
            _flush(tokens, current)
            continue
        current.append(char)
    _flush(tokens, current)
    return tokens


def _reject_one_surrogate(char: str) -> None:
    code = ord(char)
    if SURROGATE_START <= code <= SURROGATE_END:
        raise SearchFieldError(f"Invalid surrogate code point U+{code:04X} cannot be normalized.")


def _flush(tokens: list[str], current: list[str]) -> None:
    if current:
        tokens.append("".join(current))
        current.clear()


def _split_prepared(text: str, options: SearchOptions) -> list[str]:
    if options.boundary_mode == BOUNDARY_REPLACE:
        tokens = split_on_characters(text, options.replace_chars or ())
    else:
        tokens = _processor_tokens(text, options)
        if options.boundary_mode == BOUNDARY_EXTEND:
            tokens = _extend_tokens(tokens, options.replace_chars or ())
    return _reserve_separator(tokens, options.separator)


def _processor_tokens(text: str, options: SearchOptions) -> list[str]:
    if options.processor is category_boundaries:
        return category_boundaries(text, options.boundary_categories)
    result = options.processor(text)
    if not isinstance(result, list) or any(not isinstance(item, str) for item in result):
        raise SearchFieldError("boundary_processor must return a list of strings.")
    return result


def _extend_tokens(tokens: list[str], characters: Sequence[str]) -> list[str]:
    if not characters:
        return [token for token in tokens if token]
    extended: list[str] = []
    for token in tokens:
        extended.extend(split_on_characters(token, characters))
    return extended


def _reserve_separator(tokens: list[str], separator: str) -> list[str]:
    reserved: list[str] = []
    for token in tokens:
        if token == "":
            continue
        reject_surrogates(token)
        reserved.extend(part for part in token.split(separator) if part)
    return reserved


def _join_tokens(tokens: list[str], separator: str) -> str:
    return separator.join(tokens)


def _format_literal(value: Any) -> str:
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, datetime):
        return value.strftime("%Y%m%d")
    if isinstance(value, date):
        return value.strftime("%Y%m%d")
    if isinstance(value, time):
        return value.strftime("%H%M%S")
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(value)
    if isinstance(value, str):
        return value
    if isinstance(value, UUID):
        return str(value)
    raise SearchFieldValueError(f"Unsupported source value type {type(value).__name__}.")


def _resolve_processor(
    processor: BoundaryProcessor | str | None,
) -> tuple[BoundaryProcessor, str | None]:
    if processor is None:
        return category_boundaries, None
    if isinstance(processor, str):
        imported = _import_processor(processor)
        if imported is category_boundaries:
            return category_boundaries, None
        return imported, processor
    if not callable(processor):
        raise SearchFieldConfigError(
            "boundary_processor must be an import path or a module-level function."
        )
    path = _processor_path(processor)
    imported = _import_processor(path)
    if imported is not processor:
        raise SearchFieldConfigError(
            "boundary_processor cannot be imported back from its dotted path."
        )
    if processor is category_boundaries:
        return category_boundaries, None
    return processor, path


def _import_processor(path: str) -> BoundaryProcessor:
    try:
        imported = import_string(path)
    except ImportError as exc:
        raise SearchFieldConfigError(f"Cannot import boundary_processor {path!r}.") from exc
    if not callable(imported):
        raise SearchFieldConfigError(f"boundary_processor {path!r} is not callable.")
    return cast(BoundaryProcessor, imported)


def _processor_path(processor: BoundaryProcessor) -> str:
    module = getattr(processor, "__module__", None)
    qualname = getattr(processor, "__qualname__", None)
    if not isinstance(module, str) or not isinstance(qualname, str):
        raise SearchFieldConfigError("boundary_processor must be a module-level function.")
    if "<" in qualname or "." in qualname:
        raise SearchFieldConfigError(
            "boundary_processor must be an importable module-level function, "
            "not a lambda or nested function."
        )
    return f"{module}.{qualname}"


def _resolve_boundaries(
    boundary_mode: str | None,
    replace_chars: Sequence[str] | None,
    boundary_categories: Sequence[str] | None,
    processor: BoundaryProcessor,
) -> tuple[str, tuple[str, ...] | None, tuple[str, ...]]:
    mode = _boundary_mode(boundary_mode, replace_chars)
    chars = _mode_chars(mode, replace_chars)
    categories = _categories(boundary_categories)
    _reject_unused_boundary_options(mode, boundary_categories, processor)
    return mode, chars, categories


def _boundary_mode(boundary_mode: str | None, replace_chars: Sequence[str] | None) -> str:
    if boundary_mode is None:
        if replace_chars is not None:
            raise SearchFieldConfigError(
                "replace_chars requires boundary_mode 'extend' or 'replace'."
            )
        return BOUNDARY_UNICODE
    if boundary_mode not in BOUNDARY_MODES:
        raise SearchFieldConfigError("boundary_mode must be 'unicode', 'extend', or 'replace'.")
    return boundary_mode


def _mode_chars(mode: str, replace_chars: Sequence[str] | None) -> tuple[str, ...] | None:
    if mode == BOUNDARY_UNICODE:
        if replace_chars is not None:
            raise SearchFieldConfigError(
                "boundary_mode 'unicode' does not use replace_chars. "
                "Omit replace_chars or choose boundary_mode 'extend' or 'replace'."
            )
        return None
    if replace_chars is None:
        raise SearchFieldConfigError(
            f"boundary_mode {mode!r} requires replace_chars. "
            "Pass an empty list to configure no extra characters."
        )
    return _single_chars(replace_chars)


def _single_chars(replace_chars: Sequence[str]) -> tuple[str, ...]:
    chars = _char_sequence(replace_chars)
    for char in chars:
        if len(char) != 1:
            raise SearchFieldConfigError("replace_chars entries must be single characters.")
        reject_surrogates(char)
    return chars


def _char_sequence(replace_chars: Sequence[str]) -> tuple[str, ...]:
    if isinstance(replace_chars, str) or not isinstance(replace_chars, (list, tuple)):
        raise SearchFieldConfigError("replace_chars must be a list of strings.")
    chars = tuple(replace_chars)
    for char in chars:
        if not isinstance(char, str):
            raise SearchFieldConfigError("replace_chars entries must be strings.")
    return chars


def _categories(boundary_categories: Sequence[str] | None) -> tuple[str, ...]:
    if boundary_categories is None:
        return DEFAULT_BOUNDARY_CATEGORIES
    if isinstance(boundary_categories, str) or not isinstance(boundary_categories, (list, tuple)):
        raise SearchFieldConfigError("boundary_categories must be a sequence of category codes.")
    categories = tuple(boundary_categories)
    for category in categories:
        if category not in VALID_CATEGORIES:
            raise SearchFieldConfigError(f"Unknown Unicode category {category!r}.")
    return categories


def _reject_unused_boundary_options(
    mode: str,
    boundary_categories: Sequence[str] | None,
    processor: BoundaryProcessor,
) -> None:
    if mode != BOUNDARY_REPLACE:
        return
    if boundary_categories is not None:
        raise SearchFieldConfigError(
            "boundary_categories are not used when boundary_mode is 'replace'."
        )
    if processor is not category_boundaries:
        raise SearchFieldConfigError(
            "boundary_processor is not used when boundary_mode is 'replace'."
        )


def _validate_separator(
    separator: str,
    *,
    boundary_mode: str,
    categories: tuple[str, ...],
    replace_chars: tuple[str, ...] | None,
    accent_insensitive: bool,
    processor: BoundaryProcessor,
) -> str:
    if not isinstance(separator, str) or separator == "":
        raise SearchFieldConfigError("separator must be a non-empty string.")
    prepared = prepare_text(separator, accent_insensitive=accent_insensitive)
    if prepared != separator:
        raise SearchFieldConfigError(
            "separator must be unchanged by NFKD normalization and case folding."
        )
    if boundary_mode == BOUNDARY_REPLACE or processor is not category_boundaries:
        # The separator stays reserved when replace_chars is empty, so the
        # field can keep every other character instead of rejecting the set.
        _reject_token_separator(separator)
        return separator
    for char in separator:
        if not _char_is_boundary(char, boundary_mode, categories, replace_chars):
            raise SearchFieldConfigError(
                "Each separator character must be a token boundary for the selected policy."
            )
    return separator


def _reject_token_separator(separator: str) -> None:
    for char in separator:
        if _is_token_character(char):
            raise SearchFieldConfigError(
                "separator must not contain letters, numbers, or combining marks."
            )


def _char_is_boundary(
    char: str,
    mode: str | None,
    categories: tuple[str, ...],
    replace_chars: tuple[str, ...] | None,
) -> bool:
    if mode == BOUNDARY_REPLACE:
        return char in (replace_chars or ())
    if category_is_boundary(char, categories):
        return True
    return mode == BOUNDARY_EXTEND and char in (replace_chars or ())


def _source_fields(source_fields: Sequence[str]) -> tuple[str, ...]:
    if isinstance(source_fields, str) or not isinstance(source_fields, (list, tuple)):
        raise SearchFieldConfigError("source_fields must be a list of dotted paths.")
    paths = tuple(source_fields)
    for path in paths:
        if not isinstance(path, str) or path == "":
            raise SearchFieldConfigError("source_fields entries must be non-empty strings.")
    return paths


def _is_mark(char: str) -> bool:
    return unicodedata.category(char).startswith("M")


def _is_token_character(char: str) -> bool:
    return unicodedata.category(char).startswith(("L", "M", "N"))
