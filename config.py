"""
=============================================================================
  config.py — single source of truth for ALL bot configuration.

  Edit the values below and run `python3 bot.py`. No .env file, no env vars,
  no extra steps — just open this file in any editor and fill in your tokens.

  ─────────────────────────────────────────────────────────────────────────
  IMPORTANT: This file is in .gitignore so your real tokens never land on
  GitHub. The repo ships with config.example.py — copy that file:

      cp config.example.py config.py

  Then edit config.py with your values.
  ─────────────────────────────────────────────────────────────────────────
"""

# ─── REQUIRED: Telegram bot token (from @BotFather) ─────────────────────────
TELEGRAM_BOT_TOKEN = "8555466255:AAEx5A1Fm7Uzaiq5j0d7eM8zUEHEQLDexX8"

# ─── REQUIRED: Groq API keys ────────────────────────────────────────────────
# Multi-key rotation: list multiple keys for automatic 429 fallback. Get
# keys from https://console.groq.com/keys
#
# Example:
#   GROQ_API_KEYS = ["gsk_aaa...", "gsk_bbb...", "gsk_ccc..."]
GROQ_API_KEYS: list[str] = ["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"]

# ─── OPTIONAL: stickers ─────────────────────────────────────────────────────
# Send a sticker to your bot to get its file_id (e.g. via @username_to_id_bot
# or by inspecting message.sticker.file_id). Paste below. Empty string = no
# sticker for that label.
STICKERS = {
    "hi": "",
    "lmao": "",
    "savage": "",
    "vip": "",
}

# Probability (0.0 – 1.0) of sending a sticker when one is configured for
# the chosen mood. Default 5%.
STICKER_RATE = 0.05

# ─── OPTIONAL: admin user IDs ───────────────────────────────────────────────
# Telegram user IDs that can run /addmeme, /listmemes, /delmeme, /fetchmemes.
# Find your ID by messaging @userinfobot.
ADMIN_IDS: list[int] = [5048281046]

# ─── OPTIONAL: self-eval pass ───────────────────────────────────────────────
# Adds an LLM "is this reply on-tone?" check before every reply. Doubles
# latency — leave False unless debugging persona drift.
ENABLE_SELF_EVAL = False

# ─── OPTIONAL: viral meme harvester ─────────────────────────────────────────
# When True, the bot pulls fresh meme dialogues from public Reddit JSON
# endpoints (r/IndianDankMemes, r/desimemes, etc.) every
# MEME_FETCH_INTERVAL_SEC seconds. Bot ALWAYS works without this — the
# 163-line manual seed loads on first run.
MEME_FETCH_ENABLED = False
MEME_FETCH_INTERVAL_SEC = 86400  # 24h

# ─── OPTIONAL: SQLite path ──────────────────────────────────────────────────
# Override only if you want the DB stored elsewhere. Default = next to bot.py.
DB_PATH = "savage_queen.db"


# ──────────────────────────────────────────────────────────────────────────
#  Internal helpers — do not edit unless you know what you're doing.
# ──────────────────────────────────────────────────────────────────────────
def is_admin(user_id: int) -> bool:
    """Check if a Telegram user_id has admin rights."""
    return int(user_id) in ADMIN_IDS


def get_sticker(label: str) -> str:
    """Return the configured sticker file_id for a label (or empty string)."""
    return STICKERS.get(label, "") or ""
