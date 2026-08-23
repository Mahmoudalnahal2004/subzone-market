#!/usr/bin/env python3
"""scripts/diagnose_custom_emoji_rendering.py

Sends a dual-channel custom emoji diagnostic message to Telegram:
1. Custom emoji embedded inside the message text entity (`custom_emoji` MessageEntity).
2. Custom emoji embedded inside an InlineKeyboardButton (`icon_custom_emoji_id`).
3. Real production category rendering with the exact production path.

Logs full outbound JSON payloads and raw Telegram Bot API responses.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.config import get_settings
from app.db import SessionLocal
from app.models import Product
from app.services.catalog import CatalogService, resolve_final_price
from app.providers.insightx import InsightXProvider
from app.telegram import keyboard
from app.telegram_icons import PLATFORM_CUSTOM_EMOJI_IDS, get_product_custom_emoji_id


GEMINI_CUSTOM_EMOJI_ID = "5787215934527643910"


def run_diagnostic():
    settings = get_settings()
    token = settings.telegram_bot_token
    chat_id = settings.admin_telegram_ids[0] if settings.admin_telegram_ids else None

    if not chat_id:
        print("❌ No admin/customer chat ID found in settings.admin_telegram_ids.")
        return

    base_url = f"https://api.telegram.org/bot{token}"

    print("=" * 70)
    print("TELEGRAM CUSTOM EMOJI DUAL-CHANNEL DIAGNOSTIC")
    print("=" * 70)
    print(f"Target Chat ID: {chat_id}")
    print(f"Gemini Custom Emoji ID: {GEMINI_CUSTOM_EMOJI_ID}")
    print("=" * 70)

    # -------------------------------------------------------------------------
    # PART 1 & 2: Normal Message Text Entity + Inline Keyboard Button
    # -------------------------------------------------------------------------
    # In UTF-16 code units, the fallback emoji character "✨" has length 1.
    # We place "✨ Gemini Logo Test" where entity starts at offset 0, length 1.
    text_content = "✨ Gemini Logo in Message Text\n\nThis message tests whether Telegram renders the custom emoji:\n1. Inside the text body (above)\n2. Inside the button below"
    
    # Message entity for custom emoji
    entities = [
        {
            "type": "custom_emoji",
            "offset": 0,
            "length": 1,
            "custom_emoji_id": GEMINI_CUSTOM_EMOJI_ID,
        }
    ]

    inline_markup = {
        "inline_keyboard": [
            [
                {
                    "text": "Gemini Test",
                    "callback_data": "diagnostic:gemini",
                    "icon_custom_emoji_id": GEMINI_CUSTOM_EMOJI_ID,
                }
            ],
            [
                {
                    "text": "◀️ Close Diagnostic",
                    "callback_data": "store",
                }
            ]
        ]
    }

    payload_part1 = {
        "chat_id": chat_id,
        "text": text_content,
        "entities": entities,
        "reply_markup": inline_markup,
    }

    print("\n--- STEP 1 & 2: OUTBOUND PAYLOAD (Message Entity + Inline Button) ---")
    print(json.dumps(payload_part1, indent=2))

    resp1 = httpx.post(f"{base_url}/sendMessage", json=payload_part1, timeout=15)
    resp1_json = resp1.json()

    print("\n--- STEP 3: RAW TELEGRAM API RESPONSE (Part 1) ---")
    print(f"HTTP Status: {resp1.status_code}")
    print(json.dumps(resp1_json, indent=2))

    # -------------------------------------------------------------------------
    # PART 4: Real Production Product Catalog Rendering Path
    # -------------------------------------------------------------------------
    db = SessionLocal()
    try:
        catalog = CatalogService(db, InsightXProvider(settings), settings)
        # Find real Gemini product or query active products
        gemini_product = db.query(Product).filter(Product.name.ilike("%Gemini%")).first()
        if not gemini_product:
            gemini_product = db.query(Product).filter(Product.is_active.is_(True)).first()

        if gemini_product:
            price = resolve_final_price(gemini_product)
            emoji_id = get_product_custom_emoji_id(gemini_product.name)

            prod_button = (f"{gemini_product.name} — {price} {gemini_product.currency}", f"prod:{gemini_product.id}", emoji_id)
            prod_markup = keyboard([[prod_button], [("◀️ Main Menu", "store")]])

            prod_payload = {
                "chat_id": chat_id,
                "text": f"🛍️ Production Button Diagnostic\n\nProduct: {gemini_product.name}",
                "reply_markup": prod_markup,
            }

            print("\n--- STEP 4: OUTBOUND PRODUCTION BUTTON PAYLOAD ---")
            print(json.dumps(prod_payload, indent=2))

            resp2 = httpx.post(f"{base_url}/sendMessage", json=prod_payload, timeout=15)
            resp2_json = resp2.json()

            print("\n--- STEP 4: RAW TELEGRAM API RESPONSE (Production Button) ---")
            print(f"HTTP Status: {resp2.status_code}")
            print(json.dumps(resp2_json, indent=2))
        else:
            print("\n⚠️ No product found in database for Part 4.")
    finally:
        db.close()

    print("\n=" * 70)
    print("DIAGNOSTIC DISPATCH COMPLETED")
    print("=" * 70)


if __name__ == "__main__":
    run_diagnostic()
