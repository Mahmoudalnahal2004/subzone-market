#!/usr/bin/env python3
"""scripts/import_telegram_custom_emojis.py

Utility to validate and safely import Telegram custom_emoji_id values into
app/telegram_icons.py without modifying unrelated code.

Usage:
  python scripts/import_telegram_custom_emojis.py --json '{"gemini": "5368324170678931473"}'
  python scripts/import_telegram_custom_emojis.py --file path/to/emojis.json
  python scripts/import_telegram_custom_emojis.py --file emojis.json --dry-run
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Mapping

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Root directory of repository
ROOT_DIR = Path(__file__).resolve().parent.parent
TARGET_FILE = ROOT_DIR / "app" / "telegram_icons.py"

VALID_CANONICAL_KEYS: set[str] = {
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
}

# Known placeholder substrings to strictly reject
FORBIDDEN_PLACEHOLDER_SUBSTRINGS = {
    "paste",
    "here",
    "todo",
    "placeholder",
    "temp",
    "dummy",
    "sample",
    "fake",
    "xxx",
    "test",
}


class ValidationError(ValueError):
    pass


def validate_emoji_mapping(
    mapping: Mapping[str, Any],
    *,
    allow_duplicates: bool = False,
) -> dict[str, str | None]:
    """Validate that every key and ID in mapping conforms to Telegram custom emoji specifications."""
    if not isinstance(mapping, Mapping):
        raise ValidationError(f"Mapping must be a dictionary, got {type(mapping).__name__}")

    validated: dict[str, str | None] = {}
    seen_ids: dict[str, str] = {}

    for key, raw_val in mapping.items():
        key_str = str(key).strip().lower()
        if key_str not in VALID_CANONICAL_KEYS:
            raise ValidationError(
                f"Unknown platform key '{key_str}'. Must be one of: {sorted(VALID_CANONICAL_KEYS)}"
            )

        if raw_val is None or str(raw_val).strip() == "" or str(raw_val).strip().lower() == "none":
            validated[key_str] = None
            continue

        val_str = str(raw_val).strip()

        # Reject obvious placeholders
        lower_val = val_str.lower()
        if any(sub in lower_val for sub in FORBIDDEN_PLACEHOLDER_SUBSTRINGS):
            raise ValidationError(
                f"Value for '{key_str}' looks like a placeholder: '{val_str}'. Only real Telegram IDs allowed."
            )

        # Telegram custom_emoji_id is typically a 64-bit integer formatted as a digit string (e.g. 5368324170678931473)
        if not val_str.isdigit() or len(val_str) < 10:
            raise ValidationError(
                f"Invalid Telegram custom_emoji_id for '{key_str}': '{val_str}'. Expected numeric ID (digits only, e.g. 5368324170678931473)."
            )

        # Check duplicate IDs across different platforms
        if val_str in seen_ids and not allow_duplicates:
            other_key = seen_ids[val_str]
            raise ValidationError(
                f"Duplicate custom_emoji_id '{val_str}' assigned to both '{other_key}' and '{key_str}'. "
                f"Each platform should have its own distinct logo sticker ID. Use --allow-duplicates if intentional."
            )
        seen_ids[val_str] = key_str

        validated[key_str] = val_str

    return validated


def read_current_registry(file_path: Path = TARGET_FILE) -> dict[str, str | None]:
    """Parse the current PLATFORM_CUSTOM_EMOJI_IDS dict from app/telegram_icons.py."""
    content = file_path.read_text(encoding="utf-8")
    match = re.search(
        r"PLATFORM_CUSTOM_EMOJI_IDS:\s*dict\[str,\s*str\s*\|\s*None\]\s*=\s*\{([^}]+)\}",
        content,
        re.DOTALL,
    )
    if not match:
        raise RuntimeError("Could not locate PLATFORM_CUSTOM_EMOJI_IDS in app/telegram_icons.py")

    block = match.group(1)
    current: dict[str, str | None] = {}
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        item_match = re.match(r'["\']([a-zA-Z0-9_]+)["\']\s*:\s*(None|["\'][0-9]+["\'])', line)
        if item_match:
            k, v = item_match.group(1), item_match.group(2)
            if v == "None":
                current[k] = None
            else:
                current[k] = v.strip("'\"")
    return current


def update_registry_file(
    new_mapping: Mapping[str, str | None],
    file_path: Path = TARGET_FILE,
) -> str:
    """Update app/telegram_icons.py with new mapping and return updated file content."""
    content = file_path.read_text(encoding="utf-8")

    # Format new registry dictionary
    ordered_keys = sorted(VALID_CANONICAL_KEYS)
    lines = ["PLATFORM_CUSTOM_EMOJI_IDS: dict[str, str | None] = {"]
    for k in ordered_keys:
        v = new_mapping.get(k)
        if v is None:
            lines.append(f'    "{k}": None,')
        else:
            lines.append(f'    "{k}": "{v}",')
    lines.append("}")
    new_block = "\n".join(lines)

    pattern = r"PLATFORM_CUSTOM_EMOJI_IDS:\s*dict\[str,\s*str\s*\|\s*None\]\s*=\s*\{[^}]+\}"
    if not re.search(pattern, content):
        raise RuntimeError("Could not find PLATFORM_CUSTOM_EMOJI_IDS block to replace.")

    updated_content = re.sub(pattern, new_block, content, count=1)
    return updated_content


def main() -> int:
    parser = argparse.ArgumentParser(description="Import and validate Telegram custom_emoji_id values.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--json", dest="json_str", help="JSON string containing platform -> emoji_id mapping")
    group.add_argument("--file", dest="file_path", help="Path to JSON file containing mapping")
    parser.add_argument("--allow-duplicates", action="store_true", help="Allow identical IDs for multiple platforms")
    parser.add_argument("--dry-run", action="store_true", help="Validate and show diff without writing to file")

    args = parser.parse_args()

    # Load input
    if args.json_str:
        try:
            raw_input = json.loads(args.json_str)
        except json.JSONDecodeError as exc:
            print(f"❌ Invalid JSON string: {exc}", file=sys.stderr)
            return 1
    else:
        path = Path(args.file_path)
        if not path.exists():
            print(f"❌ File not found: {path}", file=sys.stderr)
            return 1
        try:
            raw_input = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            print(f"❌ Failed reading JSON from {path}: {exc}", file=sys.stderr)
            return 1

    # Validate input
    try:
        validated_input = validate_emoji_mapping(raw_input, allow_duplicates=args.allow_duplicates)
    except ValidationError as exc:
        print(f"❌ Validation failed: {exc}", file=sys.stderr)
        return 1

    # Merge with current registry
    current_registry = read_current_registry()
    merged_registry = dict(current_registry)
    changes: list[tuple[str, str | None, str | None]] = []

    for k, v in validated_input.items():
        old_val = merged_registry.get(k)
        if old_val != v:
            changes.append((k, old_val, v))
            merged_registry[k] = v

    if not changes:
        print("ℹ️ No changes to apply. Registry is already up to date.")
        return 0

    print("📋 Proposed Registry Updates:")
    print("-" * 50)
    for k, old_v, new_v in changes:
        old_display = f"'{old_v}'" if old_v else "None"
        new_display = f"'{new_v}'" if new_v else "None"
        print(f"  {k:15s} : {old_display:25s} -> {new_display}")
    print("-" * 50)

    mapped_count = sum(1 for v in merged_registry.values() if v is not None)
    print(f"Summary: {len(changes)} changed | {mapped_count}/{len(VALID_CANONICAL_KEYS)} platforms mapped")

    if args.dry_run:
        print("\n🔍 [DRY RUN] No files were modified.")
        return 0

    # Write updates
    new_content = update_registry_file(merged_registry)
    TARGET_FILE.write_text(new_content, encoding="utf-8")
    print(f"✅ Successfully updated {TARGET_FILE.relative_to(ROOT_DIR)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
