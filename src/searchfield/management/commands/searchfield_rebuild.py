"""Rebuild stored SearchField values from the current application code."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from django.apps import apps
from django.core.exceptions import FieldDoesNotExist
from django.core.management.base import BaseCommand, CommandError
from django.db import models

from searchfield.errors import SearchFieldConfigError
from searchfield.fields import SearchField
from searchfield.rebuild import rebuild_search_fields


class Command(BaseCommand):
    """Recompute every discovered search field, or the fields named on the command line.

    A model can carry several search fields. Those fields are computed together
    and written in one ``bulk_update`` per batch. Rows that already store the
    computed value are left untouched unless ``--force`` is set. The read uses
    the unfiltered base manager and follows forward relations referenced by
    source paths.
    """

    help = (
        "Recompute stored SearchField values. "
        "Targets are app_label.Model or app_label.Model.field. "
        "The default is every concrete model."
    )

    def add_arguments(self, parser: Any) -> None:
        """Register model, field, batch, and database options."""
        parser.add_argument(
            "targets",
            nargs="*",
            help="app_label.Model or app_label.Model.field. Repeat to select several.",
        )
        parser.add_argument("--batch-size", type=int, default=500)
        parser.add_argument("--database", default="default")
        parser.add_argument(
            "--pk-gt",
            dest="pk_gt",
            default=None,
            help="Resume after this primary key. Requires exactly one model.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Write every selected row, including rows that already match.",
        )

    def handle(self, *_args: Any, **options: Any) -> None:
        """Rebuild the selected search fields and report how many rows were written."""
        try:
            targets = _targets(options["targets"])
        except SearchFieldConfigError as exc:
            raise CommandError(str(exc)) from exc
        pk_gt = options["pk_gt"]
        if pk_gt is not None and len(targets) != 1:
            raise CommandError("--pk-gt requires exactly one model.")
        total = 0
        for model, fields in targets:
            written = _rebuild_model(model, fields, options, pk_gt)
            total += written
            if options["verbosity"] >= 1:
                names = ", ".join(field.name for field in fields)
                self.stdout.write(f"{model._meta.label} ({names}): {written}")
        if options["verbosity"] >= 1:
            self.stdout.write(f"Updated {total} rows.")


def _rebuild_model(
    model: type[models.Model],
    fields: Sequence[SearchField],
    options: dict[str, Any],
    pk_gt: Any,
) -> int:
    queryset = model._base_manager.using(options["database"]).all()
    lookups = _relation_lookups(model, fields)
    if lookups:
        queryset = queryset.select_related(*lookups)
    try:
        return rebuild_search_fields(
            queryset,
            batch_size=options["batch_size"],
            pk_gt=pk_gt,
            field_names=[field.name for field in fields],
            only_changed=not options["force"],
        )
    except SearchFieldConfigError as exc:
        raise CommandError(str(exc)) from exc


def _targets(labels: Sequence[str]) -> list[tuple[type[models.Model], list[SearchField]]]:
    if not labels:
        return _all_targets()
    selected: dict[type[models.Model], dict[str, SearchField] | None] = {}
    order: list[type[models.Model]] = []
    for label in labels:
        model, field = _parse_target(label)
        _remember(selected, order, model, field)
    return [(model, _chosen_fields(model, selected[model])) for model in order]


def _all_targets() -> list[tuple[type[models.Model], list[SearchField]]]:
    found: list[tuple[type[models.Model], list[SearchField]]] = []
    for model in apps.get_models():
        if model._meta.proxy:
            continue
        fields = _search_fields(model)
        if fields:
            found.append((model, fields))
    return found


def _remember(
    selected: dict[type[models.Model], dict[str, SearchField] | None],
    order: list[type[models.Model]],
    model: type[models.Model],
    field: SearchField | None,
) -> None:
    if model not in selected:
        order.append(model)
        selected[model] = None if field is None else {field.name: field}
        return
    current = selected[model]
    if field is None or current is None:
        selected[model] = None
        return
    current[field.name] = field


def _chosen_fields(
    model: type[models.Model],
    chosen: dict[str, SearchField] | None,
) -> list[SearchField]:
    if chosen is None:
        fields = _search_fields(model)
        if not fields:
            raise SearchFieldConfigError(f"{model._meta.label} has no SearchField.")
        return fields
    return list(chosen.values())


def _search_fields(model: type[models.Model]) -> list[SearchField]:
    return [field for field in model._meta.fields if isinstance(field, SearchField)]


def _parse_target(label: str) -> tuple[type[models.Model], SearchField | None]:
    app_label, model_name, field_name = _split_label(label)
    try:
        model = apps.get_model(app_label, model_name)
    except LookupError as exc:
        raise SearchFieldConfigError(
            f"{app_label}.{model_name} is not an installed model."
        ) from exc
    if model._meta.proxy:
        concrete = model._meta.concrete_model
        concrete_label = concrete._meta.label if concrete is not None else model._meta.label
        raise SearchFieldConfigError(f"{model._meta.label} is a proxy. Rebuild {concrete_label}.")
    if field_name is None:
        return model, None
    return model, _search_field(model, field_name)


def _split_label(label: str) -> tuple[str, str, str | None]:
    parts = label.split(".")
    if len(parts) == 2:
        return parts[0], parts[1], None
    if len(parts) == 3:
        return parts[0], parts[1], parts[2]
    raise SearchFieldConfigError(f"{label} must be app_label.Model or app_label.Model.field.")


def _search_field(model: type[models.Model], field_name: str) -> SearchField:
    try:
        field = model._meta.get_field(field_name)
    except FieldDoesNotExist as exc:
        raise SearchFieldConfigError(f"{model._meta.label}.{field_name} does not exist.") from exc
    if not isinstance(field, SearchField):
        raise SearchFieldConfigError(f"{model._meta.label}.{field_name} is not a SearchField.")
    return field


def _relation_lookups(model: type[models.Model], fields: Sequence[SearchField]) -> list[str]:
    lookups: list[str] = []
    seen: set[str] = set()
    for field in fields:
        for source in field.source_fields:
            lookup = _relation_lookup(model, source)
            if lookup and lookup not in seen:
                seen.add(lookup)
                lookups.append(lookup)
    return lookups


def _relation_lookup(model: type[models.Model], source: str) -> str | None:
    current = model
    parts: list[str] = []
    for segment in source.split("."):
        try:
            field = current._meta.get_field(segment)
        except FieldDoesNotExist:
            break
        if not _is_forward(field):
            break
        related = _related_model(field)
        if related is None:
            break
        parts.append(segment)
        current = related
    if not parts:
        return None
    return "__".join(parts)


def _related_model(field: Any) -> type[models.Model] | None:
    remote = getattr(field, "remote_field", None)
    related = getattr(remote, "model", None)
    if isinstance(related, type) and issubclass(related, models.Model):
        return related
    return None


def _is_forward(field: Any) -> bool:
    return bool(
        getattr(field, "concrete", False)
        and not getattr(field, "auto_created", False)
        and (getattr(field, "many_to_one", False) or getattr(field, "one_to_one", False))
    )
