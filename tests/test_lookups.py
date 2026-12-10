"""Word-prefix and substring lookups."""

import pytest
from django.db.models import Q

from searchfield import search_q
from searchfield.errors import SearchFieldConfigError
from tests.app.models import PercentItem, PolicyText, Record, Slashed

pytestmark = pytest.mark.django_db


def test_word_prefix_matches_first_and_later_words_but_not_the_middle():
    Record.objects.create(name="non")
    Record.objects.create(name="only")
    Record.objects.create(name="xx only")
    Record.objects.create(name="only non")

    assert _names(Record.objects.filter(search__word_prefix="on")) == {
        "only",
        "xx only",
        "only non",
    }
    assert _names(Record.objects.filter(search__word_prefix="on").filter(name="non")) == set()
    assert _names(Record.objects.filter(search__substring="on")) == {
        "non",
        "only",
        "xx only",
        "only non",
    }


def test_multi_token_queries_are_conjunctions_and_ignore_order():
    Record.objects.create(name="only non")
    Record.objects.create(name="only")
    matches = Record.objects.filter(search__word_prefix="non only")
    assert _names(matches) == {"only non"}
    assert _names(Record.objects.filter(search__substring="non only")) == {"only non"}
    assert Record.objects.filter(search__word_prefix="---").count() == 0
    assert Record.objects.filter(search__substring="").count() == 0


def test_queries_use_the_same_normalization_as_stored_values():
    Record.objects.create(name="Été")
    assert Record.objects.filter(search__word_prefix="été").count() == 1
    assert Record.objects.filter(search__word_prefix="ete").count() == 0
    folded = PolicyText.objects.create(title="Été")
    assert PolicyText.objects.filter(pk=folded.pk, folded__word_prefix="ete").count() == 1
    assert PolicyText.objects.filter(pk=folded.pk, folded__word_prefix="ÉTÉ").count() == 1


def test_search_q_reuses_the_lookup_and_combines_with_other_filters():
    Record.objects.create(name="only non")
    Record.objects.create(name="non")
    assert _names(Record.objects.filter(search_q("search", "(ON)"))) == {"only non"}
    assert _names(Record.objects.filter(search_q("search", "on", lookup="substring"))) == {
        "only non",
        "non",
    }
    assert _names(Record.objects.filter(search_q("search", "on") & Q(name="non"))) == set()
    assert Record.objects.filter(search_q("search", "---")).count() == 0
    with pytest.raises(SearchFieldConfigError, match="lookup"):
        search_q("search", "on", lookup="icontains")
    with pytest.raises(SearchFieldConfigError, match="field_name"):
        search_q("", "on")


def test_separator_like_wildcards_are_escaped():
    PercentItem.objects.create(name="ab")
    PercentItem.objects.create(name="a b")
    assert set(
        PercentItem.objects.filter(search__word_prefix="b").values_list("name", flat=True)
    ) == {"a b"}
    assert set(
        PercentItem.objects.filter(search__substring="b").values_list("name", flat=True)
    ) == {
        "ab",
        "a b",
    }


def test_policy_fields_and_custom_processor_are_searchable():
    text = PolicyText.objects.create(title="Jean-Pierre Toto")
    assert text.extended == "jean-pierre-toto"
    assert text.replaced == "jean-pierre_toto"
    assert text.narrow == "jean-pierre-toto"
    assert PolicyText.objects.filter(extended__word_prefix="pierre").count() == 1
    assert PolicyText.objects.filter(replaced__word_prefix="pierre").count() == 0
    assert PolicyText.objects.filter(replaced__substring="pierre").count() == 1
    assert PolicyText.objects.filter(narrow__word_prefix="pierre").count() == 1

    slashed = Slashed.objects.create(title="A/B-C")
    assert slashed.search == "a_b-c"
    assert Slashed.objects.filter(search__word_prefix="b-c").count() == 1
    assert Slashed.objects.filter(search__word_prefix="b").count() == 1
    assert Slashed.objects.filter(search__word_prefix="c").count() == 0
    assert Slashed.objects.filter(search__substring="c").count() == 1


def _names(queryset: object) -> set[str]:
    return set(queryset.values_list("name", flat=True))  # type: ignore[attr-defined]
