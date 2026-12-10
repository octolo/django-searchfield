"""Admin screens for the test models.

The search box queries each SearchField with its word_prefix lookup, so the
admin uses the same token rules as the stored value.
"""

from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.db.models import Model, Q, QuerySet
from django.http import HttpRequest

from searchfield import SearchField, search_q

from .models import Article, Contact, PercentItem, PolicyText, Product, Record, ScopedNote, Slashed

_LISTED_TYPES = {
    "CharField",
    "IntegerField",
    "FloatField",
    "DecimalField",
    "BooleanField",
    "DateField",
    "DateTimeField",
    "TimeField",
    "UUIDField",
    "ForeignKey",
}


class SearchFieldModelAdmin(admin.ModelAdmin):
    """List a test model and search its SearchField values by word prefix."""

    search_help_text = "Matches the start of a normalized word. 'on' does not match 'non'."

    def get_queryset(self, request: HttpRequest) -> QuerySet[Any]:
        """Return every row, including rows hidden by a filtered default manager."""
        queryset = self.model._base_manager.all()
        ordering = self.get_ordering(request)
        if ordering:
            queryset = queryset.order_by(*ordering)
        return queryset

    def get_list_display(self, request: HttpRequest) -> list[str]:
        """Show the source columns and the stored search text."""
        columns = [
            field.name
            for field in self.model._meta.fields
            if field.name != "id" and field.get_internal_type() in _LISTED_TYPES
        ]
        columns.extend(field.name for field in _search_fields(self.model))
        return columns

    def get_readonly_fields(self, request: HttpRequest, obj: Model | None = None) -> list[str]:
        """Show the computed search text on the change form."""
        return [field.name for field in _search_fields(self.model)]

    def get_search_fields(self, request: HttpRequest) -> list[str]:
        """Enable the search box for every SearchField on the model."""
        return [f"{field.name}__word_prefix" for field in _search_fields(self.model)]

    def get_search_results(
        self,
        request: HttpRequest,
        queryset: QuerySet[Any],
        search_term: str,
    ) -> tuple[QuerySet[Any], bool]:
        """Match the whole query against each SearchField with word_prefix.

        A query that normalizes to no tokens matches nothing. Fields are
        combined with OR. Tokens inside one field stay AND, in either order.
        """
        term = search_term.strip()
        if not term:
            return queryset, False
        query = Q()
        matched = False
        for field in _search_fields(queryset.model):
            if not field.query_tokens(term):
                continue
            matched = True
            query |= search_q(field.name, term)
        if not matched:
            return queryset.none(), False
        return queryset.filter(query), False


def _search_fields(model: type[Model]) -> list[SearchField]:
    return [field for field in model._meta.fields if isinstance(field, SearchField)]


admin.site.register(Product, SearchFieldModelAdmin)
admin.site.register(Article, SearchFieldModelAdmin)
admin.site.register(Record, SearchFieldModelAdmin)
admin.site.register(PolicyText, SearchFieldModelAdmin)
admin.site.register(PercentItem, SearchFieldModelAdmin)
admin.site.register(Slashed, SearchFieldModelAdmin)
admin.site.register(ScopedNote, SearchFieldModelAdmin)
admin.site.register(Contact)
