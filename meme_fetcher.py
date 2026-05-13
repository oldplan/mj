"""
=============================================================================
  meme_fetcher.py — Pull recent viral Hindi/Hinglish meme dialogues.

  Strategy:
   • Reddit JSON endpoints (no auth, no API key) for r/IndianDankMemes,
     r/desimemes, r/bollymemes etc. We pull the top posts of the last 24h
     and extract the title text (which is usually the meme caption).
   • A lightweight LLM filter classifies each candidate as:
        - "dialogue"   → save (this is a meme line MJ can re-use)
        - "image_only" → skip (no useful text)
        - "spam"       → skip
   • Only "dialogue" entries get persisted to viral_memes_dynamic via
     database.add_viral_meme.

  This module is purely I/O — it does NOT mutate global state on import.
  Call run_fetch(...) from a background task or a /mj_fetch_memes admin
  command. By default the bot's startup hook can schedule this every 24h.

  Design notes:
   - We respect Reddit's user-agent expectation (custom UA string).
   - We tolerate network failures: any exception → log + skip.
   - We hard-cap the number of LLM calls per fetch to keep cost low.
=============================================================================
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any, Iterable, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

import database as db

log = logging.getLogger("meme_fetcher")

# Subreddits we crawl. Tuple of (subreddit_name, "top" timeframe).
DEFAULT_SUBREDDITS: Tuple[Tuple[str, str], ...] = (
    ("IndianDankMemes", "day"),
    ("desimemes", "day"),
    ("bollymemes", "week"),
    ("dankinindia", "day"),
    ("Indiangirlsontwitter", "week"),
)

DEFAULT_USER_AGENT = (
    "MJSavageBot/1.0 (+meme harvester; respects robots; non-commercial)"
)

# Per-fetch budget — keep low to control LLM cost.
DEFAULT_POSTS_PER_SUB = 25
DEFAULT_LLM_BUDGET = 40  # max LLM classification calls per run

# Skip titles below/above these word counts (memes are usually 3-15 words).
MIN_WORDS = 3
MAX_WORDS = 18

# Patterns we strip from titles.
_TITLE_TAG_RE = re.compile(r"^\s*\[[^\]]{0,40}\]\s*", re.UNICODE)


def _http_get_json(url: str, user_agent: str = DEFAULT_USER_AGENT) -> Optional[dict]:
    req = Request(url, headers={"User-Agent": user_agent})
    try:
        with urlopen(req, timeout=8) as resp:
            data = resp.read()
            return json.loads(data.decode("utf-8", errors="replace"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as e:
        log.warning("meme_fetcher: GET %s failed: %s", url, e)
        return None


def _http_get_text(url: str, user_agent: str = DEFAULT_USER_AGENT) -> Optional[str]:
    req = Request(url, headers={"User-Agent": user_agent})
    try:
        with urlopen(req, timeout=8) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except (HTTPError, URLError, TimeoutError) as e:
        log.warning("meme_fetcher: GET %s failed: %s", url, e)
        return None


def _filter_titles(titles: Iterable[str]) -> List[str]:
    out: List[str] = []
    for t in titles:
        title = (t or "").strip()
        if not title:
            continue
        title = _TITLE_TAG_RE.sub("", title).strip()
        wc = len(title.split())
        if wc < MIN_WORDS or wc > MAX_WORDS:
            continue
        low = title.lower()
        if low.startswith(("psa", "mod", "rules", "vote ", "weekly ")):
            continue
        out.append(title)
    return out


_RSS_TITLE_RE = re.compile(r"<title[^>]*>([^<]+)</title>", re.IGNORECASE)


def _fetch_subreddit_titles(
    subreddit: str,
    timeframe: str = "day",
    limit: int = DEFAULT_POSTS_PER_SUB,
    user_agent: str = DEFAULT_USER_AGENT,
) -> List[str]:
    """Return cleaned post titles from a subreddit.

    Tries the JSON API first; if blocked (403/429), falls back to the public
    RSS/Atom feed which is much more permissive.
    """
    json_url = (
        f"https://www.reddit.com/r/{quote(subreddit)}"
        f"/top.json?t={timeframe}&limit={limit}"
    )
    payload = _http_get_json(json_url, user_agent=user_agent)
    if payload:
        children = (payload.get("data") or {}).get("children") or []
        raw = [(c or {}).get("data", {}).get("title", "") for c in children]
        return _filter_titles(raw)

    # JSON failed — try Atom RSS feed (no auth, less throttled).
    rss_url = f"https://www.reddit.com/r/{quote(subreddit)}/top/.rss?t={timeframe}"
    body = _http_get_text(rss_url, user_agent=user_agent)
    if not body:
        return []
    # The first <title> is the feed name (e.g. "r/IndianDankMemes"); skip it.
    titles = _RSS_TITLE_RE.findall(body)[1:]
    # Decode common HTML entities the lazy way.
    titles = [
        (t.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'")
           .replace("&lt;", "<").replace("&gt;", ">"))
        for t in titles
    ]
    # Drop the trailing limit cap.
    return _filter_titles(titles[:limit])


def _heuristic_is_meme_dialogue(title: str) -> Tuple[bool, List[str]]:
    """Cheap pre-filter — returns (is_likely_meme, suggested_tags).

    We only keep titles that LOOK like Hindi/Hinglish dialogue (have at
    least one Devanagari word OR a recognisable Hinglish marker like
    'hai', 'tu', 'mai', 'kya', 'bhai', 'gya', etc.).
    """
    if not title:
        return False, []
    has_devanagari = bool(re.search(r"[\u0900-\u097F]", title))
    low = title.lower()
    hinglish_markers = (
        " hai", " tu ", " tum ", " tera ", " teri ", " bhai", " mai ", " mujhe",
        " kya", " gya", " gayi", " jaa ", " bol", " chal", " nahi", " toh ",
        " bachha", " baap", " maa ", " ladki", " ladka", " yaar",
        " dunga", " duga", " denge", " banega", " bana ", " banaa", " banake",
        " kar ", " kara ", " karta", " karne", " karega", " karke", " kaha",
        " ghodi", " saala", " sala ", " kameen", " aukat", " aukaat", " akal",
        " behen", " bhen", " ji ", " ho ", " na ", " re ", " be ", " bey",
        " accha", " achha", " arey", " arre", " yeh ", " ye ", " woh ", " wo ",
        " mera ", " meri ", " hum ", " sab ", " kaun", " kab ", " kaisa",
        " sapna", " sapne", " jhol", " setting", " kaand", " bhasad", " pakka",
    )
    has_hinglish = any(m in (" " + low + " ") for m in hinglish_markers)
    if not (has_devanagari or has_hinglish):
        return False, []
    tags: List[str] = ["generic"]
    if any(k in low for k in ("baap", "maa", "ghar", "shaadi", "rishta")):
        tags.append("drama")
    if any(k in low for k in ("school", "exam", "topper", "teacher")):
        tags.append("school")
    if any(k in low for k in ("office", "boss", "deadline", "meeting", "salary")):
        tags.append("office")
    if any(k in low for k in ("pyaar", "love", "gf", "bf", "crush", "shaadi")):
        tags.append("flirt")
    if any(k in low for k in ("paisa", "money", "kharcha", "loan", "emi", "broke")):
        tags.append("money")
    if any(k in low for k in ("aukat", "aukaat", "chup", "bhag", "ja tere", "saala", "kameena")):
        tags.append("savage")
    return True, tags


def _llm_classify(title: str, llm_callable) -> Tuple[bool, List[str]]:
    """Ask the LLM to confirm whether title is a meme dialogue + tag it.

    llm_callable: a function `f(prompt: str) -> str` returning raw text.
    """
    if llm_callable is None:
        return _heuristic_is_meme_dialogue(title)

    prompt = (
        "Tujhe ek Reddit post ka title diya gaya hai. Bata yeh title ek "
        "Hindi/Hinglish meme dialogue hai (jaise 'ghodi bana dunga', 'ladle "
        "meow meow', 'sapne dekhna achhi baat hai') ya nahi.\n\n"
        f"Title: \"{title}\"\n\n"
        "Reply STRICTLY in this JSON format (no extra text):\n"
        "{\"is_dialogue\": true|false, \"tags\": [\"tag1\", \"tag2\"]}\n\n"
        "Tags ka set chuno isme se: greeting, brag, insult, question, "
        "compliment_fish, flirt, sad, savage, threat, drama, broke, office, "
        "school, food, sleep, boring, scam, shady, friendship, fun, generic.\n"
        "Agar dialogue nahi hai (sirf image hai ya generic post hai), "
        "is_dialogue=false aur tags=[]."
    )
    try:
        raw = (llm_callable(prompt) or "").strip()
    except Exception as e:  # noqa: BLE001
        log.warning("meme_fetcher: LLM call failed for %r: %s", title, e)
        return _heuristic_is_meme_dialogue(title)

    # Try to find a JSON object inside the raw text.
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        return _heuristic_is_meme_dialogue(title)
    try:
        parsed = json.loads(m.group(0))
    except json.JSONDecodeError:
        return _heuristic_is_meme_dialogue(title)
    is_dialogue = bool(parsed.get("is_dialogue"))
    tags_raw = parsed.get("tags") or []
    tags = [t.strip().lower() for t in tags_raw if isinstance(t, str) and t.strip()]
    if not tags:
        tags = ["generic"]
    return is_dialogue, tags


def run_fetch(
    subreddits: Iterable[Tuple[str, str]] = DEFAULT_SUBREDDITS,
    posts_per_sub: int = DEFAULT_POSTS_PER_SUB,
    llm_callable=None,
    llm_budget: int = DEFAULT_LLM_BUDGET,
    db_path: Optional[str] = None,
    user_agent: str = DEFAULT_USER_AGENT,
) -> dict:
    """Fetch + classify + persist new memes. Returns a stats dict.

    llm_callable: optional `f(prompt) -> str`. If None, only heuristic
                  filtering is used.
    """
    stats = {"fetched": 0, "kept": 0, "dup": 0, "llm_calls": 0, "errors": 0}
    seen_titles: set = set()
    for sub, timeframe in subreddits:
        try:
            titles = _fetch_subreddit_titles(
                sub, timeframe=timeframe,
                limit=posts_per_sub, user_agent=user_agent,
            )
        except Exception as e:  # noqa: BLE001
            log.warning("meme_fetcher: subreddit %s failed: %s", sub, e)
            stats["errors"] += 1
            continue
        for title in titles:
            stats["fetched"] += 1
            if title in seen_titles:
                continue
            seen_titles.add(title)
            heur_ok, heur_tags = _heuristic_is_meme_dialogue(title)
            if not heur_ok:
                continue
            if llm_callable and stats["llm_calls"] < llm_budget:
                stats["llm_calls"] += 1
                ok, tags = _llm_classify(title, llm_callable)
            else:
                ok, tags = True, heur_tags
            if not ok:
                continue
            inserted = (
                db.add_viral_meme(title, tags, source=f"reddit:{sub}", db_path=db_path)
                if db_path
                else db.add_viral_meme(title, tags, source=f"reddit:{sub}")
            )
            if inserted:
                stats["kept"] += 1
            else:
                stats["dup"] += 1
    log.info("meme_fetcher run finished: %s", stats)
    return stats


# ─── BACKGROUND SCHEDULER ───────────────────────────────────────────────────
def is_fetch_enabled() -> bool:
    """Reddit fetcher is opt-in. Reads config.py first, env var as fallback."""
    try:
        import config
        return bool(getattr(config, "MEME_FETCH_ENABLED", False))
    except ImportError:
        val = os.environ.get("MEME_FETCH_ENABLED", "false").lower()
        return val in ("1", "true", "yes", "on")


def fetch_interval_seconds() -> int:
    """Default 24 hours between runs. Reads config.MEME_FETCH_INTERVAL_SEC."""
    try:
        import config
        return max(60, int(getattr(config, "MEME_FETCH_INTERVAL_SEC", 86400)))
    except (ImportError, TypeError, ValueError):
        try:
            return max(60, int(os.environ.get("MEME_FETCH_INTERVAL_SEC", "86400")))
        except ValueError:
            return 86400
