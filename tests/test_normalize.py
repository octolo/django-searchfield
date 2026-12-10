"""Unicode normalization policy."""

import random
import unicodedata

import pytest

from searchfield import (
    SearchField,
    normalize_search_text,
    search_tokens,
)
from searchfield.errors import SearchFieldConfigError, SearchFieldError
from searchfield.normalize import (
    DEFAULT_BOUNDARY_CATEGORIES,
    category_boundaries,
    category_is_boundary,
    split_on_characters,
)
from tests.processors import fail_processor, invalid_processor, slash_boundaries, whole_text


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Toto (oui)-non", "toto_oui_non"),
        ("O'Neil", "o_neil"),
        ("O\u2019Neil", "o_neil"),
        ("Jean-Pierre", "jean_pierre"),
        ("name@example.com", "name_example_com"),
        ("12.50", "12_50"),
        ("a---b", "a_b"),
        ("a---b   c", "a_b_c"),
        ("  --a--  ", "a"),
        ("---", ""),
        ("", ""),
        ("Straße", "strasse"),
        ("STRASSE", "strasse"),
        ("東京都", "東京都"),
        ("١٢", "١٢"),
        ("①", "1"),
        ("１２", "12"),
        ("hi \U0001f44d", "hi"),
        ("\U0001f468\u200d\U0001f469\u200d\U0001f467", ""),
        ("a\u00a0b", "a_b"),
        ("a\u2014b", "a_b"),
        ("a\u060cb", "a_b"),
        ("a\u200bb", "a_b"),
        ("a\ue000b", "a_b"),
    ],
)
def test_documented_unicode_examples(value: str, expected: str):
    assert normalize_search_text(value) == expected
    assert normalize_search_text(normalize_search_text(value)) == expected


def test_composed_and_decomposed_forms_match_and_marks_are_kept():
    stored = normalize_search_text("été")
    assert stored == normalize_search_text("e\u0301te\u0301")
    assert stored == normalize_search_text("ÉTÉ")
    assert stored == "e\u0301te\u0301"
    assert stored != "ete"
    assert unicodedata.category(stored[1]) == "Mn"


def test_accent_insensitive_option_strips_marks_on_index_and_query():
    assert normalize_search_text("été", accent_insensitive=True) == "ete"
    assert normalize_search_text("e\u0301te\u0301", accent_insensitive=True) == "ete"
    assert search_tokens("ÉTÉ", accent_insensitive=True) == ["ete"]
    # Nukta is a combining mark. The option removes it with Latin accents.
    assert normalize_search_text("क़") == "क़"
    assert normalize_search_text("क़", accent_insensitive=True) == "क"
    # Turkish capital I casefolds to i plus a combining dot.
    assert normalize_search_text("İ") == "i\u0307"
    assert normalize_search_text("İ", accent_insensitive=True) == "i"
    # Compatibility decomposition does not reduce ø or æ to plain letters.
    assert normalize_search_text("ø", accent_insensitive=True) == "ø"
    assert normalize_search_text("æ", accent_insensitive=True) == "æ"


def test_empty_replacement_set_keeps_characters_on_the_field():
    assert split_on_characters("toto (oui)-non", []) == ["toto (oui)-non"]
    stored = normalize_search_text(
        "Toto (oui)-non",
        boundary_mode="replace",
        replace_chars=[],
    )
    assert stored == "toto (oui)-non"
    assert normalize_search_text(stored, boundary_mode="replace", replace_chars=[]) == stored
    field = SearchField(
        source_fields=["name"],
        boundary_mode="replace",
        replace_chars=[],
    )
    assert field.get_search_value(_Name("a_b")) == "a_b"
    assert field.deconstruct()[3]["replace_chars"] == []


def test_replace_mode_keeps_characters_outside_the_set():
    stored = normalize_search_text(
        "Toto (oui)-non",
        boundary_mode="replace",
        replace_chars=["_", " "],
    )
    assert stored == "toto_(oui)-non"


def test_extend_mode_adds_characters_and_empty_list_adds_none():
    extended = normalize_search_text(
        "Jean-Pierre Toto",
        separator="-",
        boundary_mode="extend",
        boundary_categories=("Z",),
        replace_chars=["-"],
    )
    assert extended == "jean-pierre-toto"
    letter_boundary = normalize_search_text(
        "axb xc",
        boundary_mode="extend",
        replace_chars=["x"],
    )
    assert letter_boundary == "a_b_c"
    unchanged = normalize_search_text(
        "Toto (oui)-non",
        boundary_mode="extend",
        replace_chars=[],
    )
    assert unchanged == "toto_oui_non"
    with pytest.raises(SearchFieldConfigError, match="replace_chars"):
        SearchField(source_fields=["name"], boundary_mode="extend")


def test_replace_chars_require_a_boundary_mode_and_normalization_is_rejected():
    with pytest.raises(SearchFieldConfigError, match="boundary_mode"):
        SearchField(source_fields=["name"], replace_chars=["(", ")", "-"])
    with pytest.raises(TypeError):
        SearchField(source_fields=["name"], normalization="legacy")  # type: ignore[call-arg]


def test_empty_boundary_categories_are_not_replaced_by_the_defaults():
    assert category_boundaries("toto (oui)-non", ()) == ["toto (oui)-non"]
    assert category_boundaries("toto (oui)-non", None) == ["toto", "oui", "non"]
    stored = normalize_search_text(
        "Toto (oui)-non",
        boundary_categories=(),
        boundary_mode="extend",
        replace_chars=["_"],
    )
    assert stored == "toto (oui)-non"
    field = SearchField(
        source_fields=["name"],
        boundary_categories=(),
        boundary_mode="extend",
        replace_chars=["_"],
    )
    assert field.boundary_categories == ()
    assert field.deconstruct()[3]["boundary_categories"] == ()


def test_custom_categories_and_separator():
    stored = normalize_search_text(
        "O'Neil Jean-Pierre",
        separator="-",
        boundary_categories=("Z", "Pd"),
    )
    assert stored == "o'neil-jean-pierre"
    with pytest.raises(SearchFieldConfigError, match="separator"):
        normalize_search_text("ab", separator="a")
    with pytest.raises(SearchFieldConfigError, match="Unknown Unicode category"):
        normalize_search_text("ab", boundary_categories=("Nope",))


def test_custom_processor_queries_and_errors():
    assert (
        normalize_search_text("A/B-C", boundary_processor=slash_boundaries)
        == normalize_search_text("a/b-c", boundary_processor="tests.processors.slash_boundaries")
        == "a_b-c"
    )
    assert normalize_search_text("a_b", boundary_processor=whole_text) == "a_b"
    with pytest.raises(RuntimeError, match="processor failed"):
        normalize_search_text("ab", boundary_processor=fail_processor)
    with pytest.raises(SearchFieldError, match="list of strings"):
        normalize_search_text("ab", boundary_processor=invalid_processor)
    with pytest.raises(SearchFieldConfigError, match="lambda"):
        SearchField(source_fields=["name"], boundary_processor=lambda text: [text])
    with pytest.raises(SearchFieldConfigError, match="Cannot import"):
        SearchField(source_fields=["name"], boundary_processor="searchfield.missing_processor")


def test_surrogates_are_rejected():
    with pytest.raises(SearchFieldError, match="surrogate"):
        normalize_search_text("\ud800")
    with pytest.raises(SearchFieldError, match="surrogate"):
        normalize_search_text("a\ud800b")
    with pytest.raises(SearchFieldError, match="surrogate"):
        normalize_search_text("a\ud800b", separator=" ", boundary_categories=("Z",))


def test_category_rules_follow_the_runtime_unicode_version():
    assert unicodedata.unidata_version
    categories = DEFAULT_BOUNDARY_CATEGORIES
    for codepoint in range(0x110000):
        if 0xD800 <= codepoint <= 0xDFFF:
            continue
        character = chr(codepoint)
        category = unicodedata.category(character)
        kept = category.startswith(("L", "M", "N"))
        assert category_is_boundary(character, categories) is not kept


def test_generated_text_is_deterministic_and_idempotent():
    rng = random.Random(0)
    for accent_insensitive in (False, True):
        for _ in range(100):
            text = _random_text(rng)
            once = normalize_search_text(text, accent_insensitive=accent_insensitive)
            twice = normalize_search_text(once, accent_insensitive=accent_insensitive)
            assert twice == once
            assert normalize_search_text(text, accent_insensitive=accent_insensitive) == once


class _Name:
    def __init__(self, name: str) -> None:
        self.name = name


def _random_text(rng: random.Random) -> str:
    chars: list[str] = []
    for _ in range(rng.randrange(0, 24)):
        codepoint = rng.randrange(0x110000)
        if 0xD800 <= codepoint <= 0xDFFF:
            continue
        chars.append(chr(codepoint))
    return "".join(chars)
