# SubZone Store — Telegram Custom Emoji Pack Guide

This document explains the steps to create and register real platform logo custom emojis for the SubZone Telegram Store buttons.

---

## 1. Asset Requirements for Telegram `@Stickers`

Telegram requires the following specifications for static Custom Emoji packs:
- **Dimensions:** `100x100 pixels` square
- **Format:** `PNG` or `WEBP` (transparent background recommended)
- **File size:** Under `256 KB` per icon
- **Total Icons:** 25 platform brand logos (listed in [`docs/TELEGRAM_EMOJI_ASSET_MANIFEST.json`](file:///d:/subzone_market/docs/TELEGRAM_EMOJI_ASSET_MANIFEST.json))

---

## 2. Step-by-Step Creation via `@Stickers`

1. Open **[@Stickers](https://t.me/Stickers)** in Telegram.
2. Send command:
   ```text
   /newemojipack
   ```
3. Choose type:
   - Select **Static Emoji** (or Adaptive if desired).
4. Provide a name for the pack, e.g.:
   ```text
   SubZone Platform Logos
   ```
5. Upload each 100x100 PNG logo one by one:
   - For each image, send a corresponding placeholder emoji (e.g. ✨ for Gemini, 📝 for Notion).
6. When finished, send:
   ```text
   /publish
   ```
7. Set an icon for the pack (or send `/skip`).
8. Choose a shortname/slug for the pack link (e.g. `subzone_logos`).

---

## 3. How to Obtain the `custom_emoji_id` Values

There are two ways to retrieve the generated `custom_emoji_id` numbers:

### Option A: Via Telegram Bot API (Automated)
After publishing the pack with shortname `subzone_logos`, run our verification script:
```bash
python scripts/verify_custom_emoji_ids.py --pack-name subzone_logos
```
This queries the Telegram Bot API `getStickerSet` endpoint and automatically extracts every sticker's `custom_emoji_id`!

### Option B: Via the Import Tool (JSON)
Alternatively, provide a JSON mapping file (e.g. `emojis.json`):
```json
{
  "gemini": "5368324170678931473",
  "notion": "5368324170678931474",
  "supabase": "5368324170678931475"
}
```
And apply it with the import tool:
```bash
python scripts/import_telegram_custom_emojis.py --file emojis.json
```

---

## 4. Safety Guarantees
- Unmapped platforms (`None`) safely render buttons without icons.
- No placeholder IDs are allowed.
- Zero cross-platform logo collisions.
- No payments, orders, or database financial rows are modified.
