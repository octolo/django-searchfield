"""Errors raised while configuring or evaluating a search field."""


class SearchFieldError(Exception):
    """Base class for search field failures."""


class SearchFieldConfigError(SearchFieldError):
    """The field options cannot be stored or reconstructed."""


class SearchFieldValueError(SearchFieldError):
    """A source value uses an unsupported type."""


class PathResolutionError(SearchFieldError):
    """A path segment cannot be applied to the current value."""
