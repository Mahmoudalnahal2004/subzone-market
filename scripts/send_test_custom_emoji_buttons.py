#!/usr/bin/env python3
"""scripts/send_test_custom_emoji_buttons.py

Development-only test utility to send sample product buttons with custom emoji icons
to an authorized admin's chat for visual verification.

Safety Invariants:
- NEVER creates payments
- NEVER creates orders
- NEVER charges mobile wallets
- Strictly development/test only
- Clearly marked as a test message in Telegram

Usage:
  python scripts/send_test_custom_emoji_buttons.py
  python scripts/send_test_custom_emoji_buttons.py --chat-id 1042835341
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Add root directory to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.config import get_settings
from app.telegram import TelegramClient, keyboard
from app.telegram_icons import (
    PLATFORM_CUSTOM_EMOJI_IDS,
    get_product_custom_emoji_id,
    normalize_platform_name,
)

SAMPLE_PRODUCTS_FOR_ALL_25 = [
    ("Gemini Pro 18 Months", "734.40 EGP"),
    ("Notion Business 1 Year", "734.40 EGP"),
    ("Runway Pro 1 Year", "2142.00 EGP"),
    ("Supabase Pro 1 Year", "1530.00 EGP"),
    ("Capcut Pro 6M", "550.00 EGP"),
    ("Replit Core 1 Year", "1200.00 EGP"),
    ("Framer Pro 1 Year", "980.00 EGP"),
    ("Gamma Pro 1 Year", "750.00 EGP"),
    ("Quillbot Premium 1M", "150.00 EGP"),
    ("Gumloop Pro 1 Year", "1800.00 EGP"),
    ("Magic Pattern Starter 1 Year", "367.20 EGP"),
    ("Wispr Flow Pro 1 Year", "890.00 EGP"),
    ("Mobbin Team (10 seats) 1 Year", "2500.00 EGP"),
    ("PostHog Scale 1 Year", "3200.00 EGP"),
    ("Linear Standard 1 Year", "1100.00 EGP"),
    ("Descript Creator 1 Year", "1400.00 EGP"),
    ("Brain.fm 1 Year", "620.00 EGP"),
    ("Elevanlabs Creator 1 Year", "1650.00 EGP"),
    ("Bolt Pro 1 Year", "1950.00 EGP"),
    ("Lovable Pro 1 Year", "1850.00 EGP"),
    ("N8N Starter 1 Year", "1250.00 EGP"),
    ("Warp Build 1 Year", "1400.00 EGP"),
    ("Granola Business 1 Year", "900.00 EGP"),
    ("Higgsflied Pro 1 Year", "2200.00 EGP"),
    ("Manus Pro 1 Year", "2400.00 EGP"),
]


def send_test_buttons(chat_id: int) -> bool:
    settings = get_settings()
    if not settings.telegram_bot_token:
        print("❌ TELEGRAM_BOT_TOKEN not configured", file=sys.stderr)
        return False

    client = TelegramClient(settings)

    mapped_count = sum(1 for v in PLATFORM_CUSTOM_EMOJI_IDS.values() if v is not None)
    print(f"🚀 Sending visual icon test message to Telegram Chat ID: {chat_id}")
    print(f"   Currently mapped platforms in registry: {mapped_count}/25")

    rows = []
    # Send first 6 products to keep test message compact and readable
    for name, price in SAMPLE_PRODUCTS_FOR_ALL_25[:8]:
        emoji_id = get_product_custom_emoji_id(name)
        button_tuple = (f"{name} — {price}", "dev_test_noop", emoji_id)
        rows.append([button_tuple])

    rows.append([("🧪 Test Callback (No-op)", "dev_test_noop")])

    text = (
        "🧪 [DEV/TEST ONLY] SubZone Product Icon Preview\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "This is a development test message to preview custom emoji button icons.\n\n"
        f"Registered custom emoji icons: {mapped_count}/25\n"
        "No payments, orders, or charges will be processed."
    )

    markup = keyboard(rows)
    try:
        res = client.send_message(chat_id, text, reply_markup=markup)
        print("✅ Test message successfully sent to Telegram!")
        print(f"   Message ID: {res.get('message_id') if isinstance(res, dict) else 'OK'}")
        return True
    except Exception as exc:
        print(f"❌ Failed sending test message: {exc}")
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Send test product buttons to Telegram for visual verification.")
    parser.add_argument("--chat-id", type=int, help="Telegram Chat ID to receive test message (defaults to first admin ID in .env)")
    args = parser.parse_args()

    settings = get_settings()
    target_chat = args.chat_id or (settings.admin_telegram_ids[0] if settings.admin_telegram_ids else None)
    if not target_chat:
        print("❌ No admin chat ID found. Provide --chat-id <id>", file=sys.stderr)
        return 1

    ok = send_test_buttons(target_chat)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
