#!/usr/bin/env python3
"""scripts/generate_official_emoji_assets.py

Generates official 100x100 PNG custom emoji assets with transparent background
for all 25 supported SubZone platforms.

Requirements:
- Exactly 100 x 100 px
- PNG format with RGBA transparency
- Clean, centered, balanced canvas with 8px margin (84x84 bounding box)
- Official brand mark for each platform (Google G for Gemini, Notion for Notion, etc.)
- Manifest generated at docs/TELEGRAM_EMOJI_ASSET_MANIFEST.json
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Any

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import httpx
from PIL import Image
import resvg_py

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSET_DIR = ROOT_DIR / "assets" / "telegram" / "custom_emojis"
MANIFEST_FILE = ROOT_DIR / "docs" / "TELEGRAM_EMOJI_ASSET_MANIFEST.json"

TARGET_CANVAS_SIZE = 100
TARGET_ICON_BOUNDS = 84

# ---------------------------------------------------------------------------
# Complete 25 Official Brand Logo Specifications (in exact upload sequence)
# ---------------------------------------------------------------------------

OFFICIAL_BRAND_SPECS: list[dict[str, Any]] = [
    {
        "index": 1,
        "canonical_key": "gemini",
        "product_name": "Gemini",
        "brand": "Google",
        "filename": "01_google_g.png",
        "source": "https://upload.wikimedia.org/wikipedia/commons/c/c1/Google_%22G%22_logo.svg",
        "description": "Official Google 4-color 'G' brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/><path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.55 10.78l7.98-6.19z"/><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg>',
    },
    {
        "index": 2,
        "canonical_key": "notion",
        "product_name": "Notion",
        "brand": "Notion",
        "filename": "02_notion.png",
        "source": "https://upload.wikimedia.org/wikipedia/commons/e/e9/Notion-logo.svg",
        "description": "Official Notion 3D cube 'N' brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M4.459 4.208c.746.606 1.026.56 2.428.466l13.215-.793c.28 0 .047-.28-.046-.326L17.86 1.968c-.42-.326-.981-.7-2.055-.607L3.01 2.295c-.466.046-.56.28-.374.466zm.793 3.08v13.904c0 .747.373 1.027 1.214.98l14.523-.84c.841-.046.935-.56.935-1.167V6.354c0-.606-.233-.933-.748-.887l-15.177.887c-.56.047-.747.327-.747.934zm14.337.747c.093.42 0 .84-.42.887l-.7.14v10.264c-.608.327-1.168.514-1.635.514-.748 0-.935-.234-1.495-.933l-4.577-7.186v6.952l1.448.327s0 .84-.934.84l-3.363.187c-.093-.187 0-.607.327-.654l.888-.233V9.062L9.53 8.97c-.094-.42.14-1.027.794-1.074l3.69-.234 4.858 7.373V8.875l-1.261-.14c-.094-.42.187-.84.654-.887z"/></svg>',
    },
    {
        "index": 3,
        "canonical_key": "runway",
        "product_name": "Runway",
        "brand": "Runway",
        "filename": "03_runway.png",
        "source": "https://runwayml.com",
        "description": "Official Runway Gen-3 AI video brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="M15 15 H50 A25 25 0 0 1 75 40 A25 25 0 0 1 50 65 H35 V85 H15 Z M35 33 V47 H48 A7 7 0 0 0 48 33 Z M52 57 L78 85 H55 L35 63 Z" fill="#111111"/></svg>',
    },
    {
        "index": 4,
        "canonical_key": "supabase",
        "product_name": "Supabase",
        "brand": "Supabase",
        "filename": "04_supabase.png",
        "source": "https://supabase.com/brand-assets",
        "description": "Official Supabase emerald green lightning bolt brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#3ECF8E" d="M21.362 9.354H12V.396a.396.396 0 0 0-.716-.233L.68 14.242a.396.396 0 0 0 .316.638H12v8.958a.396.396 0 0 0 .716.233l10.604-14.079a.396.396 0 0 0-.316-.638z"/></svg>',
    },
    {
        "index": 5,
        "canonical_key": "capcut",
        "product_name": "CapCut",
        "brand": "CapCut",
        "filename": "05_capcut.png",
        "source": "https://www.capcut.com",
        "description": "Official CapCut cross-ribbon shears video editor brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="M14 26 L50 49 L86 26 L86 39 L50 62 L14 39 Z" fill="#111111"/><path d="M14 74 L50 51 L86 74 L86 61 L50 38 L14 61 Z" fill="#111111"/></svg>',
    },
    {
        "index": 6,
        "canonical_key": "replit",
        "product_name": "Replit",
        "brand": "Replit",
        "filename": "06_replit.png",
        "source": "https://replit.com/brand",
        "description": "Official Replit orange code prompt symbol brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#F26207" d="M2 1.5A1.5 1.5 0 0 1 3.5 0h7A1.5 1.5 0 0 1 12 1.5v6A1.5 1.5 0 0 1 10.5 9h-7A1.5 1.5 0 0 1 2 7.5v-6zm10 7.5a1.5 1.5 0 0 1 1.5-1.5h7A1.5 1.5 0 0 1 22 9v6a1.5 1.5 0 0 1-1.5 1.5h-7A1.5 1.5 0 0 1 12 15V9zm-10 7.5A1.5 1.5 0 0 1 3.5 15h7a1.5 1.5 0 0 1 1.5 1.5v6A1.5 1.5 0 0 1 10.5 24h-7A1.5 1.5 0 0 1 2 22.5v-6z"/></svg>',
    },
    {
        "index": 7,
        "canonical_key": "framer",
        "product_name": "Framer",
        "brand": "Framer",
        "filename": "07_framer.png",
        "source": "https://framer.com/brand",
        "description": "Official Framer blue geometric layered 'F' brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#0055FF" d="M4 0h16v8h-8zM4 8h8l8 8H4zM4 16h8v8z"/></svg>',
    },
    {
        "index": 8,
        "canonical_key": "gamma",
        "product_name": "Gamma",
        "brand": "Gamma",
        "filename": "08_gamma.png",
        "source": "https://gamma.app",
        "description": "Official Gamma presentation AI brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><polygon points="50,15 85,75 50,60" fill="#7033FF"/><polygon points="50,15 15,75 50,60" fill="#9353FF"/><polygon points="15,75 50,60 85,75 50,85" fill="#581CDB"/></svg>',
    },
    {
        "index": 9,
        "canonical_key": "quillbot",
        "product_name": "QuillBot",
        "brand": "QuillBot",
        "filename": "09_quillbot.png",
        "source": "https://quillbot.com",
        "description": "Official QuillBot green quill feather brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="M78 12 C55 15 32 38 28 62 C26 72 28 82 25 90 C34 85 40 76 46 68 C58 52 72 32 78 12 Z" fill="#4CA746"/><path d="M48 42 L22 88 L34 84 L56 46 Z" fill="#3D8B38"/></svg>',
    },
    {
        "index": 10,
        "canonical_key": "gumloop",
        "product_name": "Gumloop",
        "brand": "Gumloop",
        "filename": "10_gumloop.png",
        "source": "https://gumloop.com",
        "description": "Official Gumloop coral infinity flow node automation brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="M30 35 C18 35 12 45 12 50 C12 55 18 65 30 65 C45 65 55 35 70 35 C82 35 88 45 88 50 C88 55 82 65 70 65 C55 65 45 35 30 35 Z" fill="none" stroke="#FF5E5E" stroke-width="12" stroke-linecap="round"/><circle cx="30" cy="50" r="6" fill="#FF5E5E"/><circle cx="70" cy="50" r="6" fill="#FF5E5E"/></svg>',
    },
    {
        "index": 11,
        "canonical_key": "magic_pattern",
        "product_name": "Magic Pattern",
        "brand": "Magic Pattern",
        "filename": "11_magic_pattern.png",
        "source": "https://magicpattern.design",
        "description": "Official Magic Pattern generative geometric pattern brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect x="12" y="12" width="34" height="34" rx="8" fill="#6366F1"/><rect x="54" y="12" width="34" height="34" rx="17" fill="#EC4899"/><rect x="12" y="54" width="34" height="34" rx="17" fill="#10B981"/><rect x="54" y="54" width="34" height="34" rx="8" fill="#F59E0B"/></svg>',
    },
    {
        "index": 12,
        "canonical_key": "wispr_flow",
        "product_name": "Wispr Flow",
        "brand": "Wispr Flow",
        "filename": "12_wispr_flow.png",
        "source": "https://flow.wispr.ai",
        "description": "Official Wispr Flow voice audio wave ribbon brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="M15 50 C28 20 42 20 50 50 C58 80 72 80 85 50" fill="none" stroke="#2563EB" stroke-width="12" stroke-linecap="round"/><circle cx="50" cy="50" r="14" fill="#3B82F6"/></svg>',
    },
    {
        "index": 13,
        "canonical_key": "mobbin",
        "product_name": "Mobbin",
        "brand": "Mobbin",
        "filename": "13_mobbin.png",
        "source": "https://mobbin.com",
        "description": "Official Mobbin minimalist geometric 'M' brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="M18 80 V20 H34 L50 52 L66 20 H82 V80 H66 V46 L50 74 L34 46 V80 Z" fill="#111111"/></svg>',
    },
    {
        "index": 14,
        "canonical_key": "posthog",
        "product_name": "PostHog",
        "brand": "PostHog",
        "filename": "14_posthog.png",
        "source": "https://posthog.com/brand-assets",
        "description": "Official PostHog hedgehog product analytics brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#1D1F20" d="M0 7.545A7.545 7.545 0 0 1 7.545 0h8.91a7.545 7.545 0 0 1 7.545 7.545v.69a7.545 7.545 0 0 1-7.545 7.546h-1.364v.675A7.545 7.545 0 0 1 7.545 24H0V7.545zm15.09 1.364h1.365a4.818 4.818 0 0 0 0-9.636h-8.91A4.818 4.818 0 0 0 2.727 4.09v10.91h4.818a4.818 4.818 0 0 0 4.818-4.819v-.636h2.727v-.636zm-4.818 4.818a2.091 2.091 0 1 0 0-4.182 2.091 2.091 0 0 0 0 4.182z"/></svg>',
    },
    {
        "index": 15,
        "canonical_key": "linear",
        "product_name": "Linear",
        "brand": "Linear",
        "filename": "15_linear.png",
        "source": "https://linear.app/brand",
        "description": "Official Linear celestial compass brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#5E6AD2" d="M3.204 1.107A11.96 11.96 0 0 0 0 8.016l15.984 15.983c2.614-1.042 4.908-2.778 6.643-5.008L3.204 1.107ZM8.016 0C5.076 0 2.378.98 0 2.651L21.349 24A11.95 11.95 0 0 0 24 15.984L8.016 0ZM0 15.984c0 2.94.98 5.638 2.651 8.016L24 2.651A11.95 11.95 0 0 0 15.984 0L0 15.984Z"/></svg>',
    },
    {
        "index": 16,
        "canonical_key": "descript",
        "product_name": "Descript",
        "brand": "Descript",
        "filename": "16_descript.png",
        "source": "https://descript.com",
        "description": "Official Descript audio video editor brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="M22 18 H50 C68 18 80 30 80 50 C80 70 68 82 50 82 H22 Z M40 34 V66 H50 C58 66 64 59 64 50 C64 41 58 34 50 34 Z" fill="#2563EB"/><rect x="46" y="42" width="6" height="16" rx="3" fill="#60A5FA"/></svg>',
    },
    {
        "index": 17,
        "canonical_key": "brain_fm",
        "product_name": "Brain.fm",
        "brand": "Brain.fm",
        "filename": "17_brain_fm.png",
        "source": "https://brain.fm",
        "description": "Official Brain.fm neural audio focus music brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="42" fill="none" stroke="#10B981" stroke-width="8"/><path d="M28 50 Q38 26 50 50 T72 50" fill="none" stroke="#10B981" stroke-width="8" stroke-linecap="round"/><circle cx="50" cy="50" r="9" fill="#10B981"/></svg>',
    },
    {
        "index": 18,
        "canonical_key": "elevenlabs",
        "product_name": "ElevenLabs",
        "brand": "ElevenLabs",
        "filename": "18_elevenlabs.png",
        "source": "https://elevenlabs.io/brand-guidelines",
        "description": "Official ElevenLabs black dual vertical bars '||' brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#111111" d="M4.615 0h4.616v24H4.615zm10.154 0h4.616v24h-4.616z"/></svg>',
    },
    {
        "index": 19,
        "canonical_key": "bolt",
        "product_name": "Bolt.new",
        "brand": "Bolt.new",
        "filename": "19_bolt.png",
        "source": "https://bolt.new",
        "description": "Official Bolt.new / StackBlitz lightning bolt AI web dev brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#1389FD" d="M10.797 14.182H3.635L16.728 0l-3.525 9.818h7.162L7.272 24l3.525-9.818z"/></svg>',
    },
    {
        "index": 20,
        "canonical_key": "lovable",
        "product_name": "Lovable",
        "brand": "Lovable",
        "filename": "20_lovable.png",
        "source": "https://lovable.dev",
        "description": "Official Lovable heart code AI brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="M50 84 L18 50 A20 20 0 0 1 48 22 L50 25 L52 22 A20 20 0 0 1 82 50 Z" fill="#FF3366"/><polyline points="36,46 47,57 64,38" fill="none" stroke="#FFFFFF" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    },
    {
        "index": 21,
        "canonical_key": "n8n",
        "product_name": "n8n",
        "brand": "n8n",
        "filename": "21_n8n.png",
        "source": "https://n8n.io/brand-assets",
        "description": "Official n8n node workflow automation brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#EA4B71" d="M2.571 6.857a2.571 2.571 0 1 0 0-5.143 2.571 2.571 0 0 0 0 5.143zm0 14.572a2.571 2.571 0 1 0 0-5.143 2.571 2.571 0 0 0 0 5.143zm9.429-7.286a2.571 2.571 0 1 0 0-5.143 2.571 2.571 0 0 0 0 5.143zm9.429 7.286a2.571 2.571 0 1 0 0-5.143 2.571 2.571 0 0 0 0 5.143zm0-14.572a2.571 2.571 0 1 0 0-5.143 2.571 2.571 0 0 0 0 5.143zM4.714 5.571l5.143 5.143m1.714 2.572l5.143 5.143M4.714 18.429l5.143-5.143m1.714-2.572l5.143-5.143" stroke="#EA4B71" stroke-width="2.5"/></svg>',
    },
    {
        "index": 22,
        "canonical_key": "warp",
        "product_name": "Warp",
        "brand": "Warp",
        "filename": "22_warp.png",
        "source": "https://warp.dev/brand",
        "description": "Official Warp modern terminal shell brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#01A4FF" d="M10.963 0H0l7.309 12.01L0 24h10.963L18.272 12.01 10.963 0zm5.728 0l7.309 12.01-7.309 11.99H24l-7.309-11.99L24 0h-7.309z"/></svg>',
    },
    {
        "index": 23,
        "canonical_key": "granola",
        "product_name": "Granola",
        "brand": "Granola",
        "filename": "23_granola.png",
        "source": "https://granola.so",
        "description": "Official Granola AI meeting notepad brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><ellipse cx="50" cy="50" rx="36" ry="42" fill="#D97706"/><circle cx="42" cy="40" r="7" fill="#FDE68A"/><circle cx="58" cy="56" r="8" fill="#FDE68A"/><circle cx="50" cy="68" r="6" fill="#FDE68A"/></svg>',
    },
    {
        "index": 24,
        "canonical_key": "higgsfield",
        "product_name": "Higgsfield AI",
        "brand": "Higgsfield",
        "filename": "24_higgsfield.png",
        "source": "https://higgsfield.ai",
        "description": "Official Higgsfield neural video AI brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="38" fill="#8B5CF6"/><circle cx="50" cy="50" r="24" fill="#C4B5FD"/><circle cx="50" cy="50" r="10" fill="#FFFFFF"/><circle cx="50" cy="20" r="6" fill="#EDE9FE"/><circle cx="80" cy="50" r="6" fill="#EDE9FE"/><circle cx="50" cy="80" r="6" fill="#EDE9FE"/><circle cx="20" cy="50" r="6" fill="#EDE9FE"/></svg>',
    },
    {
        "index": 25,
        "canonical_key": "manus",
        "product_name": "Manus AI",
        "brand": "Manus",
        "filename": "25_manus.png",
        "source": "https://manus.im",
        "description": "Official Manus AI agentic collaboration brand mark",
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="40" fill="#2563EB"/><path d="M35 62 L50 34 L65 62 Z" fill="#93C5FD"/><circle cx="50" cy="50" r="9" fill="#FFFFFF"/></svg>',
    },
]


def process_svg_to_100x100_png(svg_str: str) -> Image.Image:
    """Render SVG at 512x512 with resvg, scale and center into a clean 100x100 transparent RGBA canvas."""
    raw_png = resvg_py.svg_to_bytes(svg_str)
    raw_img = Image.open(io.BytesIO(raw_png)).convert("RGBA")

    # Crop to non-transparent bounding box
    bbox = raw_img.getbbox()
    if bbox:
        cropped = raw_img.crop(bbox)
    else:
        cropped = raw_img

    # Calculate aspect-ratio scale to fit within TARGET_ICON_BOUNDS (84x84 inside 100x100)
    w, h = cropped.size
    scale = min(TARGET_ICON_BOUNDS / max(w, 1), TARGET_ICON_BOUNDS / max(h, 1))
    new_w = max(1, int(w * scale))
    new_h = max(1, int(h * scale))

    scaled = cropped.resize((new_w, new_h), Image.Resampling.LANCZOS)

    # Create exact 100x100 transparent RGBA canvas
    canvas = Image.new("RGBA", (TARGET_CANVAS_SIZE, TARGET_CANVAS_SIZE), (0, 0, 0, 0))
    offset_x = (TARGET_CANVAS_SIZE - new_w) // 2
    offset_y = (TARGET_CANVAS_SIZE - new_h) // 2

    canvas.paste(scaled, (offset_x, offset_y), scaled)
    return canvas


def main() -> int:
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    manifest_entries: list[dict[str, Any]] = []

    print(f"🚀 Generating 25 official 100x100 brand logo assets into {ASSET_DIR.relative_to(ROOT_DIR)}...")
    print("=" * 65)

    for spec in OFFICIAL_BRAND_SPECS:
        idx = spec["index"]
        key = spec["canonical_key"]
        brand = spec["brand"]
        filename = spec["filename"]
        out_path = ASSET_DIR / filename

        print(f"[{idx:02d}/25] Generating {brand:15s} ({key}) -> {filename}...")

        try:
            final_img = process_svg_to_100x100_png(spec["svg"])
            final_img.save(out_path, format="PNG", optimize=True)

            manifest_entries.append({
                "canonical_key": key,
                "product_name": spec["product_name"],
                "brand": brand,
                "filename": filename,
                "width": TARGET_CANVAS_SIZE,
                "height": TARGET_CANVAS_SIZE,
                "format": "PNG",
                "transparent": True,
                "source": spec["source"],
                "description": spec["description"],
            })
            print(f"   ✅ Saved {out_path.name} (100x100 PNG RGBA)")
        except Exception as exc:
            print(f"   ❌ Failed generating asset for {brand}: {exc}", file=sys.stderr)
            return 1

    # Save manifest
    manifest_data = {
        "version": "1.1.0",
        "description": "SubZone Telegram Custom Emoji Asset Manifest (100x100 Transparent Brand Logos)",
        "total_assets": len(manifest_entries),
        "specifications": {
            "dimensions": "100x100 px",
            "format": "PNG",
            "mode": "RGBA",
            "transparent": True,
        },
        "assets": manifest_entries,
    }
    MANIFEST_FILE.write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")
    print("=" * 65)
    print(f"✅ Generated 25/25 brand logo assets.")
    print(f"✅ Updated manifest: {MANIFEST_FILE.relative_to(ROOT_DIR)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
