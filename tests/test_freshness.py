"""Which writes refresh stored search values."""

import pytest

from searchfield import is_search_stale, iter_stale_search_rows, rebuild_search_fields
from searchfield.errors import SearchFieldConfigError
from tests.app.models import Contact, Record, ScopedNote

pytestmark = pytest.mark.django_db


def test_save_refreshes_and_partial_update_paths_do_not():
    record = Record.objects.create(name="Alpha")
    assert record.search == "alpha"

    record.name = "Beta"
    record.save(update_fields=["name"])
    record.refresh_from_db()
    assert record.search == "alpha"
    assert is_search_stale(record, "search") is True

    record.name = "Gamma"
    record.save(update_fields=["name", "search"])
    record.refresh_from_db()
    assert record.search == "gamma"

    Record.objects.filter(pk=record.pk).update(name="Delta")
    record.refresh_from_db()
    assert record.search == "gamma"

    record.name = "Epsilon"
    Record.objects.bulk_update([record], ["name"])
    record.refresh_from_db()
    assert record.search == "gamma"

    created = Record.objects.bulk_create([Record(name="Zeta")])
    assert created[0].search == "zeta"
    assert Record.objects.get(name="Zeta").search == "zeta"

    refreshed, was_created = Record.objects.update_or_create(
        pk=record.pk,
        defaults={"name": "Eta"},
    )
    assert was_created is False
    refreshed.refresh_from_db()
    assert refreshed.search == "eta"


def test_related_edits_stay_stale_until_rebuild():
    contact = Contact.objects.create(lastname="Martin")
    record = Record.objects.create(name="Ada", contact=contact)
    assert record.search == "ada_martin"

    contact.lastname = "Durand"
    contact.save()
    record.refresh_from_db()
    assert record.search == "ada_martin"

    assert list(iter_stale_search_rows(Record.objects.filter(pk=record.pk), "search")) == [record]
    written = rebuild_search_fields(contact.records.all(), batch_size=1)
    assert written == 1
    record.refresh_from_db()
    assert record.search == "ada_durand"
    assert is_search_stale(record, "search") is False
    assert rebuild_search_fields(contact.records.all()) == 1
    record.refresh_from_db()
    assert record.search == "ada_durand"


def test_rebuild_can_resume_after_a_primary_key():
    first, second, third = [Record.objects.create(name=name) for name in ("One", "Two", "Three")]
    Record.objects.update(search=None)
    assert rebuild_search_fields(Record.objects.all(), pk_gt=first.pk, batch_size=1) == 2
    first.refresh_from_db()
    second.refresh_from_db()
    third.refresh_from_db()
    assert first.search is None
    assert second.search == "two"
    assert third.search == "three"
    with pytest.raises(SearchFieldConfigError, match="batch_size"):
        rebuild_search_fields(Record.objects.all(), batch_size=0)
    with pytest.raises(SearchFieldConfigError, match="not a SearchField"):
        is_search_stale(first, "name")


def test_rebuild_updates_rows_hidden_by_the_default_manager():
    hidden = ScopedNote._base_manager.create(name="Hidden", is_visible=False)
    visible = ScopedNote.objects.create(name="Shown")
    ScopedNote._base_manager.filter(pk__in=[hidden.pk, visible.pk]).update(search="stale")
    written = rebuild_search_fields(ScopedNote._base_manager.all(), batch_size=1)
    hidden = ScopedNote._base_manager.get(pk=hidden.pk)
    visible = ScopedNote._base_manager.get(pk=visible.pk)
    assert written == 2
    assert hidden.search == "hidden"
    assert visible.search == "shown"
    assert ScopedNote.objects.filter(pk=hidden.pk).count() == 0
