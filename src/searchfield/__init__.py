"""Normalized composite text for ordinary Django ORM lookups."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("django-searchfield")
except PackageNotFoundError:
    __version__ = "0.0.0"

from .decorators import add_searchfield
from .errors import (
    PathResolutionError,
    SearchFieldConfigError,
    SearchFieldError,
    SearchFieldValueError,
)
from .fields import SearchField, get_value_by_path
from .lookups import search_q
from .normalize import (
    BOUNDARY_EXTEND,
    BOUNDARY_REPLACE,
    BOUNDARY_UNICODE,
    DEFAULT_BOUNDARY_CATEGORIES,
    category_boundaries,
    normalize_search_text,
    search_tokens,
)
from .rebuild import is_search_stale, iter_stale_search_rows, rebuild_search_fields

__all__ = [
    "BOUNDARY_EXTEND",
    "BOUNDARY_REPLACE",
    "BOUNDARY_UNICODE",
    "DEFAULT_BOUNDARY_CATEGORIES",
    "PathResolutionError",
    "SearchField",
    "SearchFieldConfigError",
    "SearchFieldError",
    "SearchFieldValueError",
    "add_searchfield",
    "category_boundaries",
    "get_value_by_path",
    "is_search_stale",
    "iter_stale_search_rows",
    "normalize_search_text",
    "rebuild_search_fields",
    "search_q",
    "search_tokens",
]
