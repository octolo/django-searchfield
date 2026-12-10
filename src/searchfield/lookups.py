"""ORM lookups for normalized composite search text."""

from __future__ import annotations

from typing import Any, cast

from django.core.exceptions import EmptyResultSet
from django.db.models import Lookup, Q
from django.db.models.lookups import Contains, StartsWith

from .errors import SearchFieldConfigError

SEARCH_LOOKUPS = frozenset({"word_prefix", "substring"})


class WordPrefixLookup(Lookup):
    """Match every query token at the start of a stored word.

    A token matches the start of the field and the start of a word after the
    separator. It does not match inside a word. Multiple tokens are combined
    with AND, and their order does not matter. A query that normalizes to no
    tokens matches nothing.
    """

    lookup_name = "word_prefix"

    def as_sql(self, compiler: Any, connection: Any) -> tuple[str, tuple[str | int, ...]]:
        tokens = self.lhs.output_field.query_tokens(self.rhs)
        if not tokens:
            raise EmptyResultSet
        separator = self.lhs.output_field.separator
        clauses: list[str] = []
        params: list[Any] = []
        for token in tokens:
            start_sql, start_params = StartsWith(self.lhs, token).as_sql(compiler, connection)
            inner_sql, inner_params = Contains(self.lhs, f"{separator}{token}").as_sql(
                compiler, connection
            )
            clauses.append(f"({start_sql} OR {inner_sql})")
            params.extend(start_params)
            params.extend(inner_params)
        return " AND ".join(clauses), cast(tuple[str | int, ...], tuple(params))


class SubstringLookup(Lookup):
    """Match every query token anywhere in the stored text.

    A token may match inside a word. Multiple tokens are combined with AND,
    and their order does not matter. A query that normalizes to no tokens
    matches nothing.
    """

    lookup_name = "substring"

    def as_sql(self, compiler: Any, connection: Any) -> tuple[str, tuple[str | int, ...]]:
        tokens = self.lhs.output_field.query_tokens(self.rhs)
        if not tokens:
            raise EmptyResultSet
        clauses: list[str] = []
        params: list[Any] = []
        for token in tokens:
            sql, sql_params = Contains(self.lhs, token).as_sql(compiler, connection)
            clauses.append(sql)
            params.extend(sql_params)
        return " AND ".join(clauses), cast(tuple[str | int, ...], tuple(params))


def search_q(field_name: str, value: Any, *, lookup: str = "word_prefix") -> Q:
    """Return a SQL filter for one SearchField.

    The lookup normalizes ``value`` with that field's policy when the
    queryset is compiled. ``word_prefix`` matches the start of a token.
    ``substring`` matches inside a token. The result combines with other
    ``Q`` objects.

    Args:
        field_name: Name of a ``SearchField`` on the queried model.
        value: Raw query text.
        lookup: ``word_prefix`` or ``substring``.

    Returns:
        A ``Q`` object. A query that normalizes to no tokens matches nothing.

    Raises:
        SearchFieldConfigError: ``field_name`` is empty or ``lookup`` is unknown.
    """
    if not isinstance(field_name, str) or field_name == "":
        raise SearchFieldConfigError("field_name must be a non-empty string.")
    if lookup not in SEARCH_LOOKUPS:
        raise SearchFieldConfigError("lookup must be 'word_prefix' or 'substring'.")
    return Q(**{f"{field_name}__{lookup}": value})
