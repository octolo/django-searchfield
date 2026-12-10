from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from .fields import SearchField

T = TypeVar("T")


def add_searchfield(**fields_config: list[str]) -> Callable[[type[T]], type[T]]:
    """Add SearchField attributes that use the default unicode policy.

    Each keyword argument maps a field name to its source paths. The added
    fields use the default separator, categories, and accent-sensitive
    normalization. Pass a ``SearchField`` directly when a model needs another
    boundary mode.

    Args:
        **fields_config: Field name to source path list.

    Returns:
        A class decorator.
    """

    def decorator(cls: type[T]) -> type[T]:
        for field_name, source_fields in fields_config.items():
            field = SearchField(source_fields=source_fields)
            cls.add_to_class(field_name, field)  # type: ignore[attr-defined]
        return cls

    return decorator
