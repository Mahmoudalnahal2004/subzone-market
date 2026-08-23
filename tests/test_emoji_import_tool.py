"""
Tests for scripts/import_telegram_custom_emojis.py.

Verifies:
1. Valid mapping validation.
2. Rejection of unknown platform keys.
3. Rejection of placeholder strings.
4. Rejection of non-numeric IDs.
5. Duplicate ID detection.
6. Safe file rewriting without modifying unrelated code.
"""
from __future__ import annotations

import pytest

from scripts.import_telegram_custom_emojis import (
    VALID_CANONICAL_KEYS,
    ValidationError,
    update_registry_file,
    validate_emoji_mapping,
)


def test_validate_valid_emoji_mapping():
    """Valid dictionary of platform -> 64-bit digit string passes validation."""
    raw = {
        "gemini": "5368324170678931473",
        "notion": "5368324170678931474",
        "capcut": None,
    }
    validated = validate_emoji_mapping(raw)
    assert validated["gemini"] == "5368324170678931473"
    assert validated["notion"] == "5368324170678931474"
    assert validated["capcut"] is None


def test_validate_rejects_unknown_platform_key():
    """Unknown platform keys raise ValidationError with a list of valid keys."""
    raw = {"random_brand": "5368324170678931473"}
    with pytest.raises(ValidationError, match="Unknown platform key 'random_brand'"):
        validate_emoji_mapping(raw)


def test_validate_rejects_placeholder_strings():
    """Placeholders like PASTE_REAL_ID_HERE or TODO are strictly rejected."""
    placeholders = [
        "PASTE_REAL_ID_HERE",
        "PASTE_REAL_TELEGRAM_CUSTOM_EMOJI_ID_HERE",
        "TODO_EMOJI_ID",
        "temp_id_123",
        "sample_id",
        "fake_id",
    ]
    for ph in placeholders:
        raw = {"gemini": ph}
        with pytest.raises(ValidationError, match="looks like a placeholder"):
            validate_emoji_mapping(raw)


def test_validate_rejects_non_numeric_ids():
    """Non-numeric IDs (not digit strings) are rejected."""
    invalid_ids = [
        "gemini_icon",
        "abc1234567890",
        "123",  # Too short to be a Telegram 64-bit ID
    ]
    for bad_id in invalid_ids:
        raw = {"gemini": bad_id}
        with pytest.raises(ValidationError, match="Invalid Telegram custom_emoji_id"):
            validate_emoji_mapping(raw)


def test_validate_rejects_duplicate_ids():
    """Assigning the same ID to multiple platforms raises ValidationError unless allowed."""
    raw = {
        "gemini": "5368324170678931473",
        "notion": "5368324170678931473",  # Duplicate
    }
    with pytest.raises(ValidationError, match="Duplicate custom_emoji_id"):
        validate_emoji_mapping(raw)

    # When allow_duplicates=True, it passes
    validated = validate_emoji_mapping(raw, allow_duplicates=True)
    assert validated["gemini"] == "5368324170678931473"
    assert validated["notion"] == "5368324170678931473"


def test_update_registry_file_preserves_structure(tmp_path):
    """update_registry_file replaces PLATFORM_CUSTOM_EMOJI_IDS cleanly."""
    original_code = '''"""app/telegram_icons.py"""

PLATFORM_CUSTOM_EMOJI_IDS: dict[str, str | None] = {
    "gemini": None,
    "notion": None,
}


def other_func():
    return True
'''
    dummy_file = tmp_path / "telegram_icons.py"
    dummy_file.write_text(original_code, encoding="utf-8")

    new_mapping = {
        "gemini": "5368324170678931473",
        "notion": None,
    }
    updated = update_registry_file(new_mapping, file_path=dummy_file)

    assert '"gemini": "5368324170678931473"' in updated
    assert '"notion": None' in updated
    assert "def other_func():" in updated
