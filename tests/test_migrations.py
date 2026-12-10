"""Migration serialization for search field options."""

from django.db.migrations.writer import MigrationWriter

from searchfield import SearchField
from searchfield.normalize import category_boundaries
from tests.processors import slash_boundaries


def test_default_field_round_trip_omits_policy_defaults():
    field = SearchField(source_fields=["name", "code"])
    _assert_round_trip(field)
    kwargs = field.deconstruct()[3]
    assert kwargs["source_fields"] == ["name", "code"]
    assert "separator" not in kwargs
    assert "replace_chars" not in kwargs
    assert "boundary_mode" not in kwargs
    assert "accent_insensitive" not in kwargs
    assert kwargs["editable"] is False
    assert kwargs["null"] is True
    assert kwargs["blank"] is True
    assert kwargs["db_index"] is True


def test_non_default_options_round_trip_through_deconstruct_and_migrations():
    field = SearchField(
        source_fields=["title", "contact.lastname"],
        separator="-",
        boundary_mode="extend",
        boundary_categories=("Z",),
        replace_chars=["-"],
        accent_insensitive=True,
        boundary_processor=slash_boundaries,
        unique=True,
    )
    _assert_round_trip(field)
    serialized, imports = MigrationWriter.serialize(field)
    assert "searchfield.fields.SearchField" in serialized
    assert "tests.processors.slash_boundaries" in serialized
    namespace: dict[str, object] = {}
    exec("\n".join([*sorted(imports), f"field = {serialized}"]), namespace)  # noqa: S102
    restored = namespace["field"]
    assert isinstance(restored, SearchField)
    assert restored.deconstruct()[3] == field.deconstruct()[3]


def test_explicit_default_processor_serializes_without_a_path():
    default_processor = SearchField(
        source_fields=["name"],
        boundary_processor=category_boundaries,
    )
    assert "boundary_processor" not in default_processor.deconstruct()[3]
    _assert_round_trip(default_processor)

    replaced = SearchField(
        source_fields=["name"],
        boundary_mode="replace",
        replace_chars=["_", " "],
    )
    _assert_round_trip(replaced)
    assert replaced.boundary_processor is category_boundaries


def _assert_round_trip(field: SearchField) -> None:
    _name, _path, args, kwargs = field.deconstruct()
    restored = SearchField(*args, **kwargs)
    assert restored.deconstruct()[3] == kwargs
