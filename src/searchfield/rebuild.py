"""Explicit rebuild helpers for stored search values.

Saving a model refreshes its search fields only when those fields are part
of the save. These helpers recompute values in application code. They do not
watch related objects, and they do not belong in historical data migrations:
a migration would have to import the current model definitions, which can
change after the migration is written.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any

from django.db.models import Model, QuerySet

from .errors import SearchFieldConfigError
from .fields import SearchField


def is_search_stale(instance: Model, field_name: str) -> bool:
    """Return whether the stored value differs from the computed value.

    Comparison happens in Python on the instance's current source values.
    It is not a database-side checksum.

    Args:
        instance: Row loaded with the source values used by the field.
        field_name: Name of a ``SearchField`` on the instance.

    Returns:
        True when assigning ``get_search_value`` would change the field.
    """
    field = _search_field(type(instance), field_name)
    stored = getattr(instance, field.attname)
    return bool(stored != field.get_search_value(instance))


def iter_stale_search_rows(queryset: QuerySet[Any], field_name: str) -> Iterator[Model]:
    """Yield rows whose stored value differs from the computed value.

    The queryset is read in Python. Pass ``select_related`` when the field
    reads relations and the table is large enough for that to matter.

    Args:
        queryset: Rows to inspect.
        field_name: Name of a ``SearchField`` on the queryset model.

    Yields:
        Instances that ``is_search_stale`` reports as stale.
    """
    field = _search_field(queryset.model, field_name)
    for instance in queryset.iterator():
        if getattr(instance, field.attname) != field.get_search_value(instance):
            yield instance


def rebuild_search_fields(
    queryset: QuerySet[Any],
    *,
    batch_size: int = 500,
    pk_gt: Any = None,
    field_names: Sequence[str] | None = None,
    only_changed: bool = False,
) -> int:
    """Recompute search fields and write them in primary-key batches.

    The write uses the model's unfiltered base manager and ``bulk_update``
    after the values are computed, so ``save()`` and ``pre_save()`` are not
    called again. A filtered default manager cannot skip rows that this
    queryset selected. Every selected search field of a row is written in
    the same ``bulk_update``. The return value is the number of rows
    ``bulk_update`` reports, not the number of rows read. By default, rows
    whose stored value already matches are written again. Set
    ``only_changed`` to skip those rows. To resume after a failure, call the
    function again with ``pk_gt`` set to the last primary key known to have
    been written. Rows already written stay valid because the computation is
    deterministic.

    The helper orders by primary key and ignores any ordering on the
    queryset. The queryset must not be sliced.

    Args:
        queryset: Rows to rebuild. Filter this queryset to the dependents
            of a related object; related edits are not discovered.
        batch_size: Maximum rows written per ``bulk_update``.
        pk_gt: When set, only rows with a greater primary key are written.
        field_names: Search fields to write. The default is every
            ``SearchField`` on the model.
        only_changed: When true, skip rows whose selected fields already
            store the computed values.

    Returns:
        The number of rows the database update reported.

    Raises:
        SearchFieldConfigError: ``batch_size`` is invalid or a requested
            field is not a ``SearchField``.
    """
    if batch_size < 1:
        raise SearchFieldConfigError("batch_size must be a positive integer.")
    model = queryset.model
    fields = _selected_fields(model, field_names)
    if not fields:
        return 0
    names = [field.name for field in fields]
    base = queryset.order_by("pk")
    if pk_gt is not None:
        base = base.filter(pk__gt=pk_gt)
    return _write_batches(base, fields, names, batch_size, only_changed)


def _write_batches(
    queryset: QuerySet[Any],
    fields: Sequence[SearchField],
    names: Sequence[str],
    batch_size: int,
    only_changed: bool,
) -> int:
    updated = 0
    last_pk = None
    while True:
        window = queryset if last_pk is None else queryset.filter(pk__gt=last_pk)
        chunk = list(window[:batch_size])
        if not chunk:
            return updated
        pending = _assign(chunk, fields, only_changed=only_changed)
        if pending:
            written = queryset.model._base_manager.using(queryset.db).bulk_update(pending, names)
            updated += written
        if len(chunk) < batch_size:
            return updated
        last_pk = chunk[-1].pk


def _assign(
    instances: Sequence[Model],
    fields: Sequence[SearchField],
    *,
    only_changed: bool,
) -> list[Model]:
    pending: list[Model] = []
    for instance in instances:
        values = [(field.attname, field.get_search_value(instance)) for field in fields]
        changed = any(getattr(instance, attname) != value for attname, value in values)
        if changed or not only_changed:
            for attname, value in values:
                setattr(instance, attname, value)
            pending.append(instance)
    return pending


def _selected_fields(model: type[Model], field_names: Sequence[str] | None) -> list[SearchField]:
    if field_names is None:
        return [field for field in model._meta.fields if isinstance(field, SearchField)]
    return [_search_field(model, name) for name in field_names]


def _search_field(model: type[Model], field_name: str) -> SearchField:
    field = model._meta.get_field(field_name)
    if not isinstance(field, SearchField):
        raise SearchFieldConfigError(f"{field_name} is not a SearchField.")
    return field
