"""
Automated validation tests for the 25 Telegram Custom Emoji brand assets.
"""
from __future__ import annotations

import json
from pathlib import Path
import pytest
from PIL import Image

from scripts.validate_emoji_assets import (
    ASSET_DIR,
    EXPECTED_PLATFORMS,
    MANIFEST_FILE,
    validate_all_assets,
)


def test_validate_all_25_emoji_assets_pass():
    """All 25 assets must exist, be 100x100 PNG RGBA with transparency, and match manifest."""
    report = validate_all_assets()
    assert report["valid"] is True
    assert report["total_assets"] == 25
    assert len(report["assets"]) == 25


def test_manifest_structure_and_sources():
    """Manifest must define canonical_key, brand, product_name, filename, and source URL for all 25."""
    assert MANIFEST_FILE.exists()
    data = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    assert data["total_assets"] == 25

    assets = data["assets"]
    assert len(assets) == 25

    for a in assets:
        assert a["canonical_key"] in EXPECTED_PLATFORMS
        assert a["width"] == 100
        assert a["height"] == 100
        assert a["format"] == "PNG"
        assert a["transparent"] is True
        assert a["source"].startswith("http")
        assert a["filename"].endswith(".png")


def test_gemini_specifically_uses_google_g():
    """Gemini canonical key must use the official Google 'G' brand mark asset."""
    data = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    gemini_entry = next(a for a in data["assets"] if a["canonical_key"] == "gemini")
    assert gemini_entry["brand"] == "Google"
    assert gemini_entry["filename"] == "01_google_g.png"
    assert (ASSET_DIR / "01_google_g.png").exists()


def test_upload_order_sequence():
    """Assets must follow the exact numbered sequence 01 to 25."""
    for idx, key in enumerate(EXPECTED_PLATFORMS, 1):
        pattern = f"{idx:02d}_*.png"
        matches = list(ASSET_DIR.glob(pattern))
        assert len(matches) == 1, f"Expected exactly one asset matching '{pattern}' for index {idx} ({key})"
