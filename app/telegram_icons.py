"""app/telegram_icons.py

Centralized platform identity and Telegram custom emoji resolution.

Architecture:
  - Normalizes product titles into canonical platform identifiers
    (e.g., "Gemini Pro 18 Months" -> "gemini", "Capcut Pro 6M" -> "capcut").
  - Maps canonical platform identifiers to official Telegram custom_emoji_id strings.
  - Returns None for unmapped/unknown platforms to prevent fake IDs or incorrect brand logos.
  - Invariant: Never fabricates placeholder IDs.
"""

from __future__ import annotations

import re
from typing import Mapping


# ---------------------------------------------------------------------------
# Platform Custom Emoji ID Registry
#
# How to populate:
# 1. Create a custom emoji pack on Telegram using @Stickers (/newemojipack).
# 2. Upload the official logo for each platform.
# 3. Copy each sticker's custom_emoji_id and paste it as a string below.
#
# If an ID is not yet available, keep the value as None. The store button
# will safely render without an icon until the real ID is provided.
# ---------------------------------------------------------------------------

PLATFORM_CUSTOM_EMOJI_IDS: dict[str, str | None] = {
    "bolt": "5787604156621531268",
    "brain_fm": "5787295906818695821",
    "capcut": "5787359644133367482",
    "descript": "5787205334548356849",
    "elevenlabs": "5787329467693146446",
    "framer": "5787625631458009034",
    "gamma": "5785239274613907945",
    "gemini": "5787215934527643910",
    "granola": "5787407369809960999",
    "gumloop": "5785025273573416113",
    "higgsfield": "5787681487507693921",
    "linear": "5787324339502193928",
    "lovable": "5787673533228261043",
    "magic_pattern": "5787522874365452556",
    "manus": "5787400399078039545",
    "mobbin": "5785202024362549180",
    "n8n": "5787278928812973463",
    "notion": "5787373044431331331",
    "posthog": "5787273156376927845",
    "quillbot": "5787580620200746942",
    "replit": "5787531563084292530",
    "runway": "5787180445212876532",
    "supabase": "5787613326376706345",
    "warp": "5787211437696884890",
    "wispr_flow": "5787414112908616160",
}

# Recognized platform prefix/keyword matchers (ordered by specificity to prevent partial collisions)
_PLATFORM_KEYWORDS: list[tuple[str, str]] = [
    ("magic pattern", "magic_pattern"),
    ("magic_pattern", "magic_pattern"),
    ("magicpattern", "magic_pattern"),
    ("wispr flow", "wispr_flow"),
    ("wispr_flow", "wispr_flow"),
    ("wisprflow", "wispr_flow"),
    ("brain.fm", "brain_fm"),
    ("brain fm", "brain_fm"),
    ("brain_fm", "brain_fm"),
    ("brainfm", "brain_fm"),
    ("elevenlabs", "elevenlabs"),
    ("eleven_labs", "elevenlabs"),
    ("eleven labs", "elevenlabs"),
    ("elevanlabs", "elevenlabs"),  # Supplier spelling variation
    ("elevan_labs", "elevenlabs"),
    ("elevan labs", "elevenlabs"),
    ("higgsfield", "higgsfield"),
    ("higgs_field", "higgsfield"),
    ("higgsflied", "higgsfield"),  # Supplier spelling variation
    ("posthog", "posthog"),
    ("post_hog", "posthog"),
    ("post hog", "posthog"),
    ("supabase", "supabase"),
    ("quillbot", "quillbot"),
    ("quill_bot", "quillbot"),
    ("quill bot", "quillbot"),
    ("gumloop", "gumloop"),
    ("gum_loop", "gumloop"),
    ("gum loop", "gumloop"),
    ("descript", "descript"),
    ("lovable", "lovable"),
    ("granola", "granola"),
    ("replit", "replit"),
    ("framer", "framer"),
    ("runway", "runway"),
    ("notion", "notion"),
    ("capcut", "capcut"),
    ("cap_cut", "capcut"),
    ("cap cut", "capcut"),
    ("gemini", "gemini"),
    ("mobbin", "mobbin"),
    ("linear", "linear"),
    ("gamma", "gamma"),
    ("manus", "manus"),
    ("warp", "warp"),
    ("bolt", "bolt"),
    ("n8n", "n8n"),
]


def normalize_platform_name(product_name: str) -> str | None:
    """Normalize a product name to its canonical platform identifier.

    Examples:
      "Gemini Pro 18 Months"      -> "gemini"
      "Gemini Pro 12 Months"      -> "gemini"
      "Notion Business 1 Year"    -> "notion"
      "Capcut Pro 6M"             -> "capcut"
      "Elevanlabs Creator 1 Year" -> "elevenlabs"
      "N8N Starter 1 Year"        -> "n8n"
      "Quillbot Premium 1M"       -> "quillbot"
      "Unknown Service 2026"      -> None
    """
    if not product_name:
        return None
    lower = product_name.lower().strip()
    for keyword, platform_id in _PLATFORM_KEYWORDS:
        # Match whole word or prefix boundary
        pattern = r"(?:^|[\s\-_])" + re.escape(keyword) + r"(?:$|[\s\-_])"
        if re.search(pattern, lower) or lower.startswith(keyword):
            return platform_id
    return None


def get_product_custom_emoji_id(
    product_name: str,
    registry: Mapping[str, str | None] | None = None,
) -> str | None:
    """Resolve a product name to its Telegram custom_emoji_id.

    Returns:
      - Non-empty custom_emoji_id string if mapped to a real Telegram ID.
      - None if the platform is unknown, unmapped, or set to None.
    """
    platform = normalize_platform_name(product_name)
    if platform is None:
        return None

    current_registry = registry if registry is not None else PLATFORM_CUSTOM_EMOJI_IDS
    val = current_registry.get(platform)
    if not val or not str(val).strip():
        return None
    return str(val).strip()
