"""Admin search uses the SearchField word-prefix lookup."""

from datetime import date

import pytest
from django.contrib import admin
from django.test import RequestFactory

from tests.app.admin import SearchFieldModelAdmin
from tests.app.models import Product, Record, RecordProxy, ScopedNote

pytestmark = pytest.mark.django_db


def test_search_models_are_registered_and_the_proxy_is_not():
    assert isinstance(admin.site._registry[Product], SearchFieldModelAdmin)
    assert isinstance(admin.site._registry[Record], SearchFieldModelAdmin)
    assert RecordProxy not in admin.site._registry


def test_admin_search_matches_a_word_prefix_and_rejects_an_inner_fragment():
    product = Product.objects.create(name="Toto (oui)-non", code=12, created_date=date(2024, 1, 2))
    other = Product.objects.create(name="Autre", code=3, created_date=date(2024, 1, 3))
    model_admin = admin.site._registry[Product]
    request = RequestFactory().get("/")

    matched, distinct = model_admin.get_search_results(request, Product.objects.all(), "oui")
    assert distinct is False
    assert list(matched) == [product]

    inner, _distinct = model_admin.get_search_results(request, Product.objects.all(), "on")
    assert list(inner) == []

    empty, _distinct = model_admin.get_search_results(request, Product.objects.all(), "---")
    assert list(empty) == []

    assert other.pk not in matched.values_list("pk", flat=True)


def test_admin_lists_rows_hidden_by_the_default_manager():
    hidden = ScopedNote._base_manager.create(name="Hidden", is_visible=False)
    model_admin = admin.site._registry[ScopedNote]
    request = RequestFactory().get("/")

    assert hidden in model_admin.get_queryset(request)
    found, _distinct = model_admin.get_search_results(
        request,
        model_admin.get_queryset(request),
        "hidden",
    )
    assert list(found) == [hidden]
