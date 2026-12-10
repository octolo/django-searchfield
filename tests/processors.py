"""Importable boundary processors used by tests and migration round-trips."""


def slash_boundaries(text: str) -> list[str]:
    """Split prepared text on ``/`` and keep every other character."""
    return text.split("/")


def whole_text(text: str) -> list[str]:
    """Return the prepared text as a single token."""
    if text:
        return [text]
    return []


def fail_processor(text: str) -> list[str]:
    """Fail visibly instead of returning tokens."""
    raise RuntimeError(f"processor failed for {text!r}")


def invalid_processor(text: str) -> str:
    """Return a value that does not match the processor contract."""
    return text
