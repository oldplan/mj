"""
=============================================================================
  bot.py — MJ (Hinglish Savage Queen) Telegram bot — entry point.

  Run:
    1. cp config.example.py config.py
    2. open config.py and fill TELEGRAM_BOT_TOKEN + GROQ_API_KEYS
    3. python3 bot.py

  Aiogram v3 + Groq + SQLite par chalta hai. Configuration ek hi file mein
  hai — config.py. Koi .env file ki zaroorat nahi.
=============================================================================
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from keep import keep_alive
keep_alive()

import database
import handlers
from ai_engine import AIEngine
from viral_memes import VIRAL_MEME_SEED

log = logging.getLogger("mj.bot")


# ─────────────────────────────────────────────────────────────────────────────
# CONFIG — load + validate from config.py (single source of truth).
# ─────────────────────────────────────────────────────────────────────────────
def _load_config():
    """Load config.py from the repo root. Fall back to config.example.py
    with a clear warning if config.py is missing.
    """
    try:
        import config as _cfg  # type: ignore[import-not-found]
        return _cfg, False
    except ImportError:
        try:
            import config_example as _cfg  # type: ignore[import-not-found]
            return _cfg, True
        except ImportError:
            try:
                # config.example.py is the on-disk template; load it by path.
                import importlib.util
                here = os.path.dirname(os.path.abspath(__file__))
                example_path = os.path.join(here, "config.example.py")
                if os.path.isfile(example_path):
                    spec = importlib.util.spec_from_file_location(
                        "config_example", example_path
                    )
                    if spec and spec.loader:
                        mod = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(mod)
                        return mod, True
            except Exception:  # noqa: BLE001
                pass
            sys.exit(
                "config.py not found.\n"
                "  Run: cp config.example.py config.py\n"
                "  Then edit config.py and fill TELEGRAM_BOT_TOKEN + GROQ_API_KEYS."
            )


cfg, _is_example = _load_config()
if _is_example:
    log.warning(
        "Loaded config.example.py — config.py is missing. "
        "Run `cp config.example.py config.py` and edit it."
    )

TELEGRAM_BOT_TOKEN: str = (getattr(cfg, "TELEGRAM_BOT_TOKEN", "") or "").strip()
if not TELEGRAM_BOT_TOKEN:
    sys.exit(
        "TELEGRAM_BOT_TOKEN khaali hai. config.py mein apna BotFather token daal."
    )

_raw_keys = getattr(cfg, "GROQ_API_KEYS", []) or []
if isinstance(_raw_keys, str):
    # Tolerate a single comma-separated string for backward-compat.
    _raw_keys = [k.strip() for k in _raw_keys.split(",")]
GROQ_API_KEYS: list[str] = [k.strip() for k in _raw_keys if k and k.strip()]
if not GROQ_API_KEYS:
    sys.exit(
        "GROQ_API_KEYS khaali hai. config.py mein apni Groq keys daal "
        "(https://console.groq.com/keys)."
    )

MEME_FETCH_ENABLED: bool = bool(getattr(cfg, "MEME_FETCH_ENABLED", False))
MEME_FETCH_INTERVAL_SEC: int = int(getattr(cfg, "MEME_FETCH_INTERVAL_SEC", 86400))


async def _resolve_bot_username(bot: Bot) -> str:
    me = await bot.get_me()
    return (me.username or "mjbot").strip()


def _seed_viral_memes_once() -> None:
    inserted = 0
    for dialogue, tags in VIRAL_MEME_SEED:
        if database.add_viral_meme(dialogue, tags, source="manual"):
            inserted += 1
    if inserted:
        log.info("Seeded %d viral memes into the dynamic DB.", inserted)
    else:
        log.info("Viral meme seed: nothing new to add (already seeded).")


async def _maybe_start_meme_fetcher() -> None:
    if not MEME_FETCH_ENABLED:
        return
    try:
        from meme_fetcher import run_fetch
    except ImportError:
        return
    interval = MEME_FETCH_INTERVAL_SEC

    async def _loop() -> None:
        while True:
            try:
                stats = await asyncio.to_thread(run_fetch)
                log.info("Background meme fetch done: %s", stats)
            except Exception as e:  # noqa: BLE001
                log.warning("Background meme fetch failed: %s", e)
            await asyncio.sleep(interval)

    asyncio.create_task(_loop())
    log.info("Background meme fetcher scheduled every %ds.", interval)


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    database.init_db()
    _seed_viral_memes_once()
    await _maybe_start_meme_fetcher()

    bot = Bot(
        token=TELEGRAM_BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    bot_username = await _resolve_bot_username(bot)

    ai = AIEngine(api_keys=GROQ_API_KEYS)
    handlers.HandlerContext.init(bot=bot, ai=ai, bot_username=bot_username)

    dp = Dispatcher()
    handlers.attach(dp)

    log.info(
        "MJ ready as @%s with %d Groq key(s) — start roasting 🔥💅",
        bot_username,
        len(GROQ_API_KEYS),
    )
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
