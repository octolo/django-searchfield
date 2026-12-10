"""SearchField stores a normalized composite of source paths."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from django.db import models

from .lookups import SubstringLookup, WordPrefixLookup
from .normalize import (
    BOUNDARY_UNICODE,
    DEFAULT_BOUNDARY_CATEGORIES,
    DEFAULT_SEPARATOR,
    BoundaryProcessor,
    SearchOptions,
    build_options,
    render_source_value,
    tokens_from_text,
)
from .paths import get_value_by_path

__all__ = ["SearchField", "get_value_by_path"]


class SearchField(models.TextField):
    """Text field that stores normalized tokens from several source paths.

    Stored text and queries use one policy: NFKD, case folding, letters,
    numbers, and combining marks kept, and other Unicode categories treated
    as boundaries. The field is a ``TextField``, not a database full-text
    index. ``pre_save`` refreshes the value during a normal save. Queryset
    updates, bulk operations, partial saves that omit this field, and edits
    to related objects do not.

    Word-prefix lookup is ``word_prefix``. Substring lookup is ``substring``.
    Both normalize the query with these same options. Multiple query tokens
    are required together and their order does not matter.

    Args:
        source_fields: Dotted paths. Missing data is skipped.
        separator: Reserved boundary inserted between tokens.
        replace_chars: Extra boundary characters for ``extend`` or ``replace``.
        boundary_mode: ``unicode``, ``extend``, or ``replace``.
        boundary_categories: Category prefixes used by the default processor.
        boundary_processor: Importable ``(text: str) -> list[str]`` function.
        accent_insensitive: Remove combining marks when true. This also
            removes marks that are required by some writing systems.
    """

    def __init__(
        self,
        source_fields: Sequence[str],
        separator: str = DEFAULT_SEPARATOR,
        replace_chars: Sequence[str] | None = None,
        *args: Any,
        boundary_mode: str | None = None,
        boundary_categories: Sequence[str] | None = None,
        boundary_processor: BoundaryProcessor | str | None = None,
        accent_insensitive: bool = False,
        **kwargs: Any,
    ) -> None:
        self._options = build_options(
            source_fields=source_fields,
            separator=separator,
            replace_chars=replace_chars,
            boundary_mode=boundary_mode,
            boundary_categories=boundary_categories,
            boundary_processor=boundary_processor,
            accent_insensitive=accent_insensitive,
        )
        self._publish_options()
        kwargs["editable"] = False
        kwargs.setdefault("blank", True)
        kwargs.setdefault("null", True)
        kwargs.setdefault("db_index", True)
        kwargs.setdefault("unique", False)
        super().__init__(*args, **kwargs)

    def _publish_options(self) -> None:
        options = self._options
        self.source_fields = list(options.source_fields)
        self.separator = options.separator
        self.replace_chars = None if options.replace_chars is None else list(options.replace_chars)
        self.boundary_mode = options.boundary_mode
        self.boundary_categories = options.boundary_categories
        self.accent_insensitive = options.accent_insensitive
        self.boundary_processor = options.processor

    def pre_save(self, model_instance: Any, add: bool) -> str | None:
        """Compute the stored value and assign it on the instance.

        Args:
            model_instance: Model being saved.
            add: True when Django is inserting the row.

        Returns:
            The stored text, or ``None`` when every source is empty.
        """
        value = self.get_search_value(model_instance)
        setattr(model_instance, self.attname, value)
        return value

    def get_search_value(self, model_instance: Any) -> str | None:
        """Return the value that would be stored for ``model_instance``.

        Duplicate rendered source values are removed. Source order is kept.
        The result is not written to the database.

        Args:
            model_instance: Object that provides the source paths.

        Returns:
            Joined source fragments, or ``None`` when there is nothing to store.
        """
        parts: list[str] = []
        seen: set[str] = set()
        for path in self.source_fields:
            rendered = render_source_value(get_value_by_path(model_instance, path), self._options)
            if rendered and rendered not in seen:
                seen.add(rendered)
                parts.append(rendered)
        if not parts:
            return None
        return self.separator.join(parts)

    def query_tokens(self, value: Any) -> list[str]:
        """Normalize a lookup value with this field's policy.

        Query text is not passed through source-type formatting. A boolean
        stored as ``1`` is found by the query ``"1"``, not by the query
        ``"True"``. Expressions and column references are rejected.

        Args:
            value: Literal lookup value.

        Returns:
            Tokens that the lookup must match.
        """
        if value is None:
            return []
        if hasattr(value, "resolve_expression") and not isinstance(value, str):
            raise TypeError("Search lookups require a literal value.")
        if not isinstance(value, str):
            value = str(value)
        return tokens_from_text(value, self._options)

    def deconstruct(self) -> tuple[str, str, Sequence[Any], dict[str, Any]]:
        """Return migration arguments for the non-default options."""
        name, path, args, kwargs = super().deconstruct()
        kwargs.update(_deconstruct_options(self._options))
        return name, path, args, kwargs


def _deconstruct_options(options: SearchOptions) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"source_fields": list(options.source_fields)}
    if options.separator != DEFAULT_SEPARATOR:
        kwargs["separator"] = options.separator
    _deconstruct_policy(kwargs, options)
    return kwargs


def _deconstruct_policy(kwargs: dict[str, Any], options: SearchOptions) -> None:
    if options.boundary_mode != BOUNDARY_UNICODE:
        kwargs["boundary_mode"] = options.boundary_mode
    if options.replace_chars is not None:
        kwargs["replace_chars"] = list(options.replace_chars)
    if options.boundary_categories != DEFAULT_BOUNDARY_CATEGORIES:
        kwargs["boundary_categories"] = options.boundary_categories
    if options.accent_insensitive:
        kwargs["accent_insensitive"] = True
    if options.processor_path is not None:
        kwargs["boundary_processor"] = options.processor_path


SearchField.register_lookup(WordPrefixLookup)
SearchField.register_lookup(SubstringLookup)
