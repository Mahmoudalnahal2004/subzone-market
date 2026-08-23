#!/usr/bin/env python3
"""scripts/verify_custom_emoji_ids.py

Verifies custom emoji IDs and sticker sets against the Telegram Bot API.

Usage:
  # Verify all mapped IDs in app/telegram_icons.py
  python scripts/verify_custom_emoji_ids.py

  # Inspect a specific sticker pack created in @Stickers (e.g. subzone_logos)
  python scripts/verify_custom_emoji_ids.py --pack-name subzone_logos
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import httpx

# Add root directory to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.config import get_settings
from app.telegram_icons import PLATFORM_CUSTOM_EMOJI_IDS


def verify_sticker_pack(pack_name: str, bot_token: str) -> bool:
    """Query getStickerSet from Telegram Bot API and print all custom_emoji_id values."""
    url = f"https://api.telegram.org/bot{bot_token}/getStickerSet"
    print(f"🔍 Querying Telegram sticker set: '{pack_name}'...")
    try:
        resp = httpx.get(url, params={"name": pack_name}, timeout=10)
        data = resp.json()
    except Exception as exc:
        print(f"❌ Network error querying Telegram API: {exc}")
        return False

    if not data.get("ok"):
        print(f"❌ Telegram API rejected request: {data.get('description', 'Unknown error')}")
        print("💡 Note: Ensure the pack is published in @Stickers and the name is correct.")
        return False

    res = data["result"]
    title = res.get("title", "")
    st_type = res.get("sticker_type", "")
    stickers = res.get("stickers", [])

    print(f"✅ Found Sticker Set: '{title}' (name: {pack_name})")
    print(f"   Sticker Type: {st_type}")
    print(f"   Total Stickers: {len(stickers)}")
    print("-" * 60)

    if st_type != "custom_emoji":
        print(f"⚠️ Warning: Set type is '{st_type}', but 'custom_emoji' is required for inline button icons.")

    extracted_mapping: dict[str, str] = {}
    for idx, s in enumerate(stickers, 1):
        c_id = s.get("custom_emoji_id")
        emoji_char = s.get("emoji", "")
        file_id = s.get("file_id", "")
        print(f"   [{idx:02d}] emoji={emoji_char} | custom_emoji_id={c_id} | file_id={file_id[:16]}...")
        if c_id:
            extracted_mapping[f"item_{idx}"] = c_id

    print("-" * 60)
    print(f"💡 You can now map these IDs into app/telegram_icons.py using the import tool.")
    return True


def verify_registered_ids(bot_token: str) -> bool:
    """Verify all non-None IDs currently registered in PLATFORM_CUSTOM_EMOJI_IDS."""
    mapped = {k: v for k, v in PLATFORM_CUSTOM_EMOJI_IDS.items() if v is not None}
    print(f"📊 Current Registry Status: {len(mapped)}/{len(PLATFORM_CUSTOM_EMOJI_IDS)} platforms mapped.")

    if not mapped:
        print("ℹ️ All 25 platforms are currently unmapped (None). No IDs to verify.")
        print("   To import IDs, run: python scripts/import_telegram_custom_emojis.py --file <path>")
        return True

    ids_to_check = list(mapped.values())
    url = f"https://api.telegram.org/bot{bot_token}/getCustomEmojiStickers"
    print(f"🔍 Verifying {len(ids_to_check)} custom emoji IDs via Telegram getCustomEmojiStickers...")

    try:
        resp = httpx.post(url, json={"custom_emoji_ids": ids_to_check}, timeout=10)
        data = resp.json()
    except Exception as exc:
        print(f"❌ Network error querying Telegram API: {exc}")
        return False

    if not data.get("ok"):
        print(f"❌ Telegram API rejected request: {data.get('description')}")
        return False

    stickers = data.get("result", [])
    print(f"✅ Telegram returned {len(stickers)} verified custom emoji sticker objects.")

    found_ids = {s.get("custom_emoji_id"): s for s in stickers if s.get("custom_emoji_id")}
    for platform, cid in mapped.items():
        if cid in found_ids:
            st = found_ids[cid]
            set_name = st.get("set_name", "N/A")
            emoji_char = st.get("emoji", "")
            print(f"   ✅ {platform:15s} -> ID: {cid} (set: '{set_name}', emoji: {emoji_char})")
        else:
            print(f"   ⚠️ {platform:15s} -> ID: {cid} (not returned by getCustomEmojiStickers — check ID validity)")

    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Telegram custom emoji IDs and sticker sets.")
    parser.add_argument("--pack-name", help="Name of Telegram sticker pack to inspect (e.g. subzone_logos)")
    args = parser.parse_args()

    settings = get_settings()
    token = settings.telegram_bot_token
    if not token:
        print("❌ Error: TELEGRAM_BOT_TOKEN is not configured in .env", file=sys.stderr)
        return 1

    if args.pack_name:
        ok = verify_sticker_pack(args.pack_name, token)
    else:
        ok = verify_registered_ids(token)

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
