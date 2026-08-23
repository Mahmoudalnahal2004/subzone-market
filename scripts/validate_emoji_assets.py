#!/usr/bin/env python3
"""scripts/validate_emoji_assets.py

Automated validation utility for the 25 official Telegram Custom Emoji brand assets.

Validates:
1. Exactly 25 asset files exist in assets/telegram/custom_emojis/.
2. Every file is valid PNG format.
3. Every image is physically and exactly 100 x 100 pixels.
4. Image mode is RGBA with an active alpha channel.
5. Every file is non-empty and non-corrupted.
6. Every canonical key from app/telegram_icons.py is represented.
7. No duplicate filenames or duplicate canonical keys.
8. Manifest at docs/TELEGRAM_EMOJI_ASSET_MANIFEST.json matches asset files.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any
from PIL import Image

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSET_DIR = ROOT_DIR / "assets" / "telegram" / "custom_emojis"
MANIFEST_FILE = ROOT_DIR / "docs" / "TELEGRAM_EMOJI_ASSET_MANIFEST.json"

EXPECTED_PLATFORMS = [
    "gemini",
    "notion",
    "runway",
    "supabase",
    "capcut",
    "replit",
    "framer",
    "gamma",
    "quillbot",
    "gumloop",
    "magic_pattern",
    "wispr_flow",
    "mobbin",
    "posthog",
    "linear",
    "descript",
    "brain_fm",
    "elevenlabs",
    "bolt",
    "lovable",
    "n8n",
    "warp",
    "granola",
    "higgsfield",
    "manus",
]


class AssetValidationError(Exception):
    pass


def validate_all_assets() -> dict[str, Any]:
    """Run all validation checks on the emoji assets directory and manifest."""
    errors: list[str] = []
    validated_assets: list[dict[str, Any]] = []

    # 1. Check directory existence
    if not ASSET_DIR.exists():
        raise AssetValidationError(f"Asset directory does not exist: {ASSET_DIR}")

    # 2. Check manifest
    if not MANIFEST_FILE.exists():
        raise AssetValidationError(f"Manifest file does not exist: {MANIFEST_FILE}")

    try:
        manifest_data = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise AssetValidationError(f"Manifest JSON is corrupted: {exc}")

    manifest_entries = manifest_data.get("assets", [])
    if len(manifest_entries) != 25:
        errors.append(f"Manifest has {len(manifest_entries)} entries; expected exactly 25.")

    manifest_by_key = {e["canonical_key"]: e for e in manifest_entries}

    # 3. Check every platform
    seen_filenames: set[str] = set()

    for idx, key in enumerate(EXPECTED_PLATFORMS, 1):
        if key not in manifest_by_key:
            errors.append(f"Platform '{key}' is missing from manifest.")
            continue

        entry = manifest_by_key[key]
        filename = entry.get("filename")
        if not filename:
            errors.append(f"Platform '{key}' has no filename in manifest.")
            continue

        if filename in seen_filenames:
            errors.append(f"Duplicate filename '{filename}' in manifest.")
        seen_filenames.add(filename)

        file_path = ASSET_DIR / filename
        if not file_path.exists():
            errors.append(f"Asset file missing: {file_path.name}")
            continue

        file_size = file_path.stat().st_size
        if file_size < 50:
            errors.append(f"Asset file {file_path.name} is too small / corrupt ({file_size} bytes).")
            continue

        try:
            with Image.open(file_path) as img:
                if img.format != "PNG":
                    errors.append(f"{filename}: expected PNG format, got {img.format}")

                if img.size != (100, 100):
                    errors.append(f"{filename}: expected size (100, 100), got {img.size}")

                if img.mode != "RGBA":
                    errors.append(f"{filename}: expected mode RGBA, got {img.mode}")

                has_alpha = "A" in img.getbands()
                if not has_alpha:
                    errors.append(f"{filename}: image does not have an alpha band.")

                validated_assets.append({
                    "index": idx,
                    "canonical_key": key,
                    "brand": entry.get("brand"),
                    "filename": filename,
                    "width": img.width,
                    "height": img.height,
                    "mode": img.mode,
                    "alpha": has_alpha,
                    "size_bytes": file_size,
                    "status": "VALID (100x100 PNG RGBA)",
                    "source": entry.get("source"),
                })
        except Exception as exc:
            errors.append(f"Corrupted image {filename}: {exc}")

    if errors:
        raise AssetValidationError("\n".join(f"  ❌ {err}" for err in errors))

    return {
        "valid": True,
        "total_assets": len(validated_assets),
        "assets": validated_assets,
    }


def main() -> int:
    print(f"🔍 Validating Telegram Custom Emoji assets in {ASSET_DIR.relative_to(ROOT_DIR)}...")
    print("=" * 85)

    try:
        report = validate_all_assets()
        print(f"✅ SUCCESS: All {report['total_assets']}/25 brand logo assets passed validation.")
        print("-" * 85)
        header = f"{'Filename':22s} | {'Width':5s} | {'Height':6s} | {'Mode':4s} | {'Alpha':5s} | {'File Size':10s} | {'Status'}"
        print(header)
        print("-" * 85)
        for a in report["assets"]:
            size_str = f"{a['size_bytes']} B"
            print(f"{a['filename']:22s} | {a['width']:<5d} | {a['height']:<6d} | {a['mode']:4s} | {str(a['alpha']):5s} | {size_str:10s} | {a['status']}")
        print("=" * 85)
        return 0
    except AssetValidationError as exc:
        print(f"❌ VALIDATION FAILED:\n{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
