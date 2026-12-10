"""Management command that discovers and rebuilds search fields."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test.utils import CaptureQueriesContext

from tests.app.models import Contact, PolicyText, Product, Record, ScopedNote

pytestmark = pytest.mark.django_db


def test_command_discovers_models_and_writes_changed_rows_once():
    record = Record.objects.create(name="Alpha")
    hidden = ScopedNote._base_manager.create(name="Hidden", is_visible=False)
    Record.objects.filter(pk=record.pk).update(name="Beta", search="stale")
    ScopedNote._base_manager.filter(pk=hidden.pk).update(search="stale")

    output = StringIO()
    call_command("searchfield_rebuild", stdout=output)
    text = output.getvalue()

    record.refresh_from_db()
    hidden = ScopedNote._base_manager.get(pk=hidden.pk)
    assert record.search == "beta"
    assert hidden.search == "hidden"
    assert "app.Record (search): 1" in text
    assert "app.ScopedNote (search): 1" in text
    assert "RecordProxy" not in text
    assert "Updated" in text

    again = StringIO()
    call_command("searchfield_rebuild", "app.Record", "app.ScopedNote", stdout=again)
    assert "app.Record (search): 0" in again.getvalue()
    assert "app.ScopedNote (search): 0" in again.getvalue()


def test_command_limits_a_model_and_one_of_its_fields():
    record = Record.objects.create(name="Alpha")
    product = Product.objects.create(name="Item", code=1, created_date="2024-01-02")
    Record.objects.filter(pk=record.pk).update(name="Beta", search="stale")
    Product.objects.filter(pk=product.pk).update(name="Other", search_field="stale")

    call_command("searchfield_rebuild", "app.Record.search")

    record.refresh_from_db()
    product.refresh_from_db()
    assert record.search == "beta"
    assert product.search_field == "stale"


def test_command_merges_several_fields_of_one_model_into_one_update():
    item = PolicyText.objects.create(title="Jean-Pierre Toto")
    PolicyText.objects.filter(pk=item.pk).update(
        extended="stale",
        replaced="stale",
        folded="stale",
        narrow="stale",
    )

    with CaptureQueriesContext(connection) as captured:
        call_command("searchfield_rebuild", "app.PolicyText.extended", "app.PolicyText.replaced")

    item.refresh_from_db()
    assert item.extended == "jean-pierre-toto"
    assert item.replaced == "jean-pierre_toto"
    assert item.folded == "stale"
    assert item.narrow == "stale"
    updates = [
        query["sql"] for query in captured.captured_queries if query["sql"].startswith("UPDATE")
    ]
    assert len(updates) == 1
    assert "extended" in updates[0]
    assert "replaced" in updates[0]
    assert "folded" not in updates[0]


def test_command_follows_forward_relations_in_the_read_query():
    contact = Contact.objects.create(lastname="Martin")
    first = Record.objects.create(name="Ada", contact=contact)
    second = Record.objects.create(name="Bea", contact=contact)
    contact.lastname = "Durand"
    contact.save()
    Record.objects.filter(pk__in=[first.pk, second.pk]).update(search="stale")

    with CaptureQueriesContext(connection) as captured:
        call_command("searchfield_rebuild", "app.Record", "--batch-size", "10")

    first.refresh_from_db()
    second.refresh_from_db()
    assert first.search == "ada_durand"
    assert second.search == "bea_durand"
    selects = [
        query["sql"] for query in captured.captured_queries if query["sql"].startswith("SELECT")
    ]
    assert len(selects) == 1
    assert "JOIN" in selects[0].upper()
    assert "app_contact" in selects[0]


def test_command_resumes_after_a_primary_key_and_can_force_a_rewrite():
    first, second = [Record.objects.create(name=name) for name in ("One", "Two")]
    Record.objects.update(search=None)

    call_command("searchfield_rebuild", "app.Record", "--pk-gt", str(first.pk), "--batch-size", "1")
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.search is None
    assert second.search == "two"

    output = StringIO()
    call_command("searchfield_rebuild", "app.Record", "--force", stdout=output)
    assert "app.Record (search): 2" in output.getvalue()


def test_command_rejects_unknown_targets_and_a_proxy():
    with pytest.raises(CommandError, match="installed model"):
        call_command("searchfield_rebuild", "app.Missing")
    with pytest.raises(CommandError, match="does not exist"):
        call_command("searchfield_rebuild", "app.Record.missing")
    with pytest.raises(CommandError, match="not a SearchField"):
        call_command("searchfield_rebuild", "app.Record.name")
    with pytest.raises(CommandError, match="proxy"):
        call_command("searchfield_rebuild", "app.RecordProxy")
    with pytest.raises(CommandError, match="app_label.Model"):
        call_command("searchfield_rebuild", "not-a-label")
    with pytest.raises(CommandError, match="pk-gt"):
        call_command("searchfield_rebuild", "app.Record", "app.ScopedNote", "--pk-gt", "1")
    with pytest.raises(CommandError, match="batch_size"):
        call_command("searchfield_rebuild", "app.Record", "--batch-size", "0")
    with pytest.raises(CommandError, match="no SearchField"):
        call_command("searchfield_rebuild", "app.Contact")
