#!/usr/bin/env python3
"""scripts/normalize_custom_emojis.py

Normalizes all current artwork files in assets/telegram/custom_emojis/
to meet Telegram's strict technical requirements:
- Exactly 100 x 100 pixels
- Genuine PNG format
- RGBA mode
- Transparent canvas if aspect ratio padding is needed
- Preserves the exact artwork provided by the user without replacement or distortion
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from PIL import Image

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSET_DIR = ROOT_DIR / "assets" / "telegram" / "custom_emojis"


def normalize_asset(file_path: Path) -> tuple[dict[str, any], dict[str, any]]:
    """Convert an existing image file to exact 100x100 PNG RGBA preserving artwork."""
    with Image.open(file_path) as raw_img:
        orig_info = {
            "size": raw_img.size,
            "format": raw_img.format,
            "mode": raw_img.mode,
            "bytes": file_path.stat().st_size,
        }
        # Load image into memory in RGBA
        img = raw_img.convert("RGBA")

    w, h = img.size

    if w == 100 and h == 100:
        final_img = img
    elif w == h:
        # Square image: directly scale to 100x100 with Lanczos
        final_img = img.resize((100, 100), Image.Resampling.LANCZOS)
    else:
        # Non-square: scale proportionally and center on transparent 100x100 canvas
        scale = min(100.0 / w, 100.0 / h)
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

        canvas = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
        offset_x = (100 - new_w) // 2
        offset_y = (100 - new_h) // 2
        canvas.paste(resized, (offset_x, offset_y), resized)
        final_img = canvas

    # Save as genuine PNG
    final_img.save(file_path, format="PNG", optimize=True)

    # Re-verify saved file
    with Image.open(file_path) as verified:
        new_info = {
            "size": verified.size,
            "format": verified.format,
            "mode": verified.mode,
            "bytes": file_path.stat().st_size,
            "alpha": "A" in verified.getbands(),
        }

    return orig_info, new_info


def main() -> int:
    if not ASSET_DIR.exists():
        print(f"❌ Asset directory not found: {ASSET_DIR}", file=sys.stderr)
        return 1

    files = sorted(os.listdir(ASSET_DIR))
    print(f"🔧 Normalizing {len(files)} current assets in {ASSET_DIR.relative_to(ROOT_DIR)}...")
    print("=" * 75)

    converted_count = 0
    preserved_count = 0

    for f in files:
        p = ASSET_DIR / f
        orig, new = normalize_asset(p)
        was_modified = (orig["size"] != (100, 100)) or (orig["format"] != "PNG") or (orig["mode"] != "RGBA")

        if was_modified:
            converted_count += 1
            status_str = f"CONVERTED: {orig['size']} {orig['format']} ({orig['mode']}) -> 100x100 PNG RGBA"
        else:
            preserved_count += 1
            status_str = f"UNCHANGED: Already 100x100 PNG RGBA"

        print(f"  {f:22s} | {status_str}")

    print("=" * 75)
    print(f"Summary: {converted_count} files converted/resized | {preserved_count} files already 100x100")
    return 0


if __name__ == "__main__":
    sys.exit(main())
