"""
=============================================================================
  stickers.py — Optional sticker hook (#13).

  Configure your sticker file_ids in config.py:

      STICKERS = {
          "hi":     "CAACAGTESTID...",
          "lmao":   "CAACAGTESTID...",
          "savage": "CAACAGTESTID...",
          "vip":    "CAACAGTESTID...",
      }
      STICKER_RATE = 0.05  # send chance when configured

  How to get a sticker file_id:
   1. Send the sticker to your bot.
   2. Look at the incoming Message → message.sticker.file_id.
   3. Paste that string into config.STICKERS.

  By default no stickers are configured → pick_sticker() returns None and the
  bot just sends text. This module is intentionally pure-Python with zero
  Telegram coupling, so it can be unit-tested.

  Also supports legacy MJ_STICKER_* environment variables as a fallback so
  existing deployments / smoke tests keep working.
=============================================================================
"""

from __future__ import annotations

import os
import random
from typing import Dict, Optional


# Legacy env-var fallbacks (used only if config.py / config.STICKERS is empty).
_LEGACY_STICKER_ENV_VARS: Dict[str, str] = {
    "hi": "MJ_STICKER_HI",
    "lmao": "MJ_STICKER_LMAO",
    "savage": "MJ_STICKER_SAVAGE",
    "vip": "MJ_STICKER_VIP",
}

_STICKER_LABELS = tuple(_LEGACY_STICKER_ENV_VARS.keys())


def _default_rate() -> float:
    try:
        import config
        rate = float(getattr(config, "STICKER_RATE", 0.05))
        if 0.0 <= rate <= 1.0:
            return rate
    except (ImportError, TypeError, ValueError):
        pass
    try:
        return float(os.environ.get("MJ_STICKER_RATE", "0.05"))
    except (TypeError, ValueError):
        return 0.05


# Cached at module import; refresh via reload_stickers().
DEFAULT_STICKER_RATE = _default_rate()


def _load_sticker_map() -> Dict[str, str]:
    """Build the {label: file_id} map from config.py first, env vars as fallback."""
    out: Dict[str, str] = {}
    # 1. config.STICKERS (preferred)
    try:
        import config
        cfg_map = getattr(config, "STICKERS", None) or {}
        if isinstance(cfg_map, dict):
            for label in _STICKER_LABELS:
                val = (cfg_map.get(label) or "").strip()
                if val:
                    out[label] = val
    except ImportError:
        pass
    # 2. Legacy env vars (only fill in labels not yet set).
    for label, env_name in _LEGACY_STICKER_ENV_VARS.items():
        if label in out:
            continue
        val = os.environ.get(env_name, "").strip()
        if val:
            out[label] = val
    return out


_CACHED_MAP: Optional[Dict[str, str]] = None


def reload_stickers() -> None:
    """Force re-read of config.py / env vars (useful for tests / runtime swap)."""
    global _CACHED_MAP, DEFAULT_STICKER_RATE
    _CACHED_MAP = None
    DEFAULT_STICKER_RATE = _default_rate()


def get_sticker_map() -> Dict[str, str]:
    global _CACHED_MAP
    if _CACHED_MAP is None:
        _CACHED_MAP = _load_sticker_map()
    return _CACHED_MAP


def pick_sticker(label: str, rate: Optional[float] = None) -> Optional[str]:
    """Return a configured sticker file_id for `label`, or None.

    Returns None when:
      - No sticker is configured for this label.
      - The probabilistic gate failed (rate parameter or DEFAULT_STICKER_RATE).
    """
    smap = get_sticker_map()
    if label not in smap:
        return None
    use_rate = DEFAULT_STICKER_RATE if rate is None else rate
    if use_rate <= 0:
        return None
    if random.random() >= use_rate:
        return None
    return smap[label]
