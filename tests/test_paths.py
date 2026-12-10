"""Path resolution."""

import pytest

from searchfield import PathResolutionError, get_value_by_path


class _Root:
    def __init__(self) -> None:
        self.contact = _Contact()
        self.empty = None
        self.payload = {"firstname": "Ada", "0": "keyed"}
        self.items = ["Alpha", {"label": "Beta"}]
        self.label = "Hello"

    @property
    def missing(self) -> str:
        raise AttributeError("absent")

    @property
    def broken(self) -> str:
        raise ValueError("bug")


class _Contact:
    lastname = "Martin"


def test_paths_resolve_attributes_mappings_and_indexes():
    root = _Root()
    assert get_value_by_path(root, "contact.lastname") == "Martin"
    assert get_value_by_path(root, "payload.firstname") == "Ada"
    assert get_value_by_path(root, "items.0") == "Alpha"
    assert get_value_by_path(root, "items.1.label") == "Beta"
    assert get_value_by_path(root, "label") == "Hello"
    assert get_value_by_path(root, "payload.0") == "keyed"
    assert get_value_by_path("Hello", "0") == "H"


def test_missing_data_returns_the_default():
    root = _Root()
    assert get_value_by_path(root, "") is None
    assert get_value_by_path(root, "empty.lastname") is None
    assert get_value_by_path(root, "missing") is None
    assert get_value_by_path(root, "payload.absent", default="") == ""
    assert get_value_by_path(root, "items.9") is None
    assert get_value_by_path(root, "nope") is None


def test_programming_errors_propagate():
    root = _Root()
    with pytest.raises(ValueError, match="bug"):
        get_value_by_path(root, "broken")
    with pytest.raises(PathResolutionError, match="cannot index"):
        get_value_by_path(5, "0")
