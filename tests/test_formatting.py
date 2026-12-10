"""Source value formatting and model persistence."""

from datetime import date, datetime, time
from decimal import Decimal

import pytest

from searchfield import SearchField, SearchFieldValueError
from tests.app.models import SAMPLE_UUID, Article, Product, Record

pytestmark = pytest.mark.django_db


def test_supported_values_have_exact_representations():
    field = SearchField(source_fields=["value"])
    assert _render(field, True) == "1"
    assert _render(field, False) == "0"
    assert _render(field, 0) == "0"
    assert _render(field, -12) == "12"
    assert _render(field, 12.5) == "12_5"
    assert _render(field, Decimal("12.50")) == "12_50"
    assert _render(field, Decimal("-12.50")) == "12_50"
    assert _render(field, date(2024, 1, 2)) == "20240102"
    assert _render(field, datetime(2024, 1, 2, 15, 4, 5)) == "20240102"
    assert _render(field, time(13, 45, 1)) == "134501"
    assert _render(field, SAMPLE_UUID) == "550e8400_e29b_41d4_a716_446655440000"
    assert _render(field, None) is None
    assert _render(field, "") is None
    assert _render(field, "---") is None
    with pytest.raises(SearchFieldValueError, match="Unsupported"):
        _render(field, b"bytes")
    with pytest.raises(SearchFieldValueError, match="Unsupported"):
        _render(field, ["not", "scalar"])


def test_duplicate_rendered_sources_collapse_and_zero_is_kept():
    field = SearchField(source_fields=["name", "nickname", "code", "active"])
    stored = field.get_search_value(_Bag(name="Ada", nickname="ada", code=0, active=False))
    assert stored == "ada_0"
    assert field.get_search_value(_Bag(name="A B", nickname="A")) == "a_b_a"


def test_product_and_article_round_trip_through_the_database():
    product = Product.objects.create(
        name="Toto (oui)-non",
        code=12,
        created_date=date(2024, 1, 2),
    )
    assert product.search_field == "toto_oui_non_12_20240102"
    product.refresh_from_db()
    assert product.search_field == "toto_oui_non_12_20240102"

    article = Article.objects.create(title="Hello", category="News", content="body")
    assert article.search_field == "hello_news"
    duplicate = Article.objects.create(title="News", category="News", content="body")
    assert duplicate.search_field == "news"


def test_record_persists_relations_and_json_paths():
    record = Record.objects.create(
        name="Ada",
        contact_id=_contact("Martin"),
        payload={"firstname": "Grace"},
        items=["Hopper"],
        active=True,
    )
    assert record.search == "ada_1_martin_grace_hopper"


def _contact(lastname: str) -> int:
    from tests.app.models import Contact

    return Contact.objects.create(lastname=lastname).pk


def _render(field: SearchField, value: object) -> str | None:
    return field.get_search_value(_Bag(value=value))


class _Bag:
    def __init__(self, **values: object) -> None:
        self.__dict__.update(values)
