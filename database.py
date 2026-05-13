"""
=============================================================================
  database.py — SQLite layer for Savage Queen Hinglish bot.
  Schema same as original: users table with stats, coins, rank, etc.
=============================================================================
"""

from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator, Optional

import hashlib

DB_PATH = "savage_queen.db"

DEFAULT_MODE = "🔥 MJ Savage Hinglish"
DEFAULT_RANK = "Trash"
DEFAULT_BURN = "Abhi tak koi data nahi mila."

# Annoyance memory tuning
ANNOY_DECAY_PER_HOUR = 1     # score drops by this per hour idle
ANNOY_NUCLEAR_THRESHOLD = 5  # score >= this → nuclear roasts
ANNOY_MAX_SCORE = 20         # ceiling so it can't grow unbounded

# Conversation memory tuning
HISTORY_KEEP_PER_USER = 12     # max rows of conversation history per user
HISTORY_PROMPT_TURNS = 4       # how many recent turns to feed back to AI
RECENT_REPLY_KEEP = 8          # last N bot replies per user (anti-repeat)
USER_FACTS_KEEP = 12           # max remembered facts per user (burn book)

# Mood detection tuning
MOOD_SOFT = "soft"   # user said something genuinely sad → light touch
MOOD_NORMAL = "normal"
MOOD_SOFT_TTL_SEC = 30 * 60    # auto-revert to normal after 30 min


# ─── SCHEMA ─────────────────────────────────────────────────────────────────
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    mode TEXT,
    roasts_received INTEGER DEFAULT 0,
    coins INTEGER DEFAULT 0,
    burn_file TEXT DEFAULT 'Abhi tak koi data nahi mila.',
    relationship_rank TEXT DEFAULT 'Trash',
    silence_until INTEGER DEFAULT 0,
    pet_of INTEGER DEFAULT NULL,
    spouse INTEGER DEFAULT NULL,
    last_begged INTEGER DEFAULT 0,
    last_seen INTEGER DEFAULT 0,
    annoy_score INTEGER DEFAULT 0,
    annoy_last_ts INTEGER DEFAULT 0,
    last_msg_text TEXT DEFAULT '',
    last_msg_ts INTEGER DEFAULT 0,
    mood TEXT DEFAULT 'normal',
    mood_ts INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS conversation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    role TEXT NOT NULL,           -- 'user' or 'bot'
    text TEXT NOT NULL,
    ts INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_hist_user_ts
    ON conversation_history(user_id, ts);

CREATE TABLE IF NOT EXISTS user_facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    fact TEXT NOT NULL,
    ts INTEGER NOT NULL,
    UNIQUE(user_id, fact)
);
CREATE INDEX IF NOT EXISTS idx_facts_user
    ON user_facts(user_id);

CREATE TABLE IF NOT EXISTS recent_replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    reply_text TEXT NOT NULL,
    ts INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_recent_user_ts
    ON recent_replies(user_id, ts);

CREATE TABLE IF NOT EXISTS reply_votes (
    reply_hash TEXT PRIMARY KEY,
    reply_text TEXT NOT NULL,
    score INTEGER NOT NULL DEFAULT 0,
    ts INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS viral_memes_dynamic (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dialogue TEXT NOT NULL UNIQUE,
    tags TEXT NOT NULL,           -- comma-separated tags
    source TEXT NOT NULL DEFAULT 'manual',  -- 'manual' | 'reddit' | other
    score INTEGER NOT NULL DEFAULT 0,
    ts INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dyn_memes_tags
    ON viral_memes_dynamic(tags);

CREATE TABLE IF NOT EXISTS ragebait_pending (
    chat_id INTEGER NOT NULL,
    bot_msg_id INTEGER NOT NULL,
    chain_json TEXT NOT NULL,
    ts INTEGER NOT NULL,
    PRIMARY KEY (chat_id, bot_msg_id)
);
"""

# Migration script for old DBs missing the new columns.
MIGRATIONS = [
    "ALTER TABLE users ADD COLUMN annoy_score INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN annoy_last_ts INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN last_msg_text TEXT DEFAULT ''",
    "ALTER TABLE users ADD COLUMN last_msg_ts INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN mood TEXT DEFAULT 'normal'",
    "ALTER TABLE users ADD COLUMN mood_ts INTEGER DEFAULT 0",
]


# ─── DATA CLASS FOR USERS ────────────────────────────────────────────────────
@dataclass
class User:
    user_id: int
    username: str
    mode: str = DEFAULT_MODE
    roasts_received: int = 0
    coins: int = 0
    burn_file: str = DEFAULT_BURN
    relationship_rank: str = DEFAULT_RANK
    silence_until: int = 0
    pet_of: Optional[int] = None
    spouse: Optional[int] = None
    last_begged: int = 0
    last_seen: int = 0
    annoy_score: int = 0
    annoy_last_ts: int = 0
    last_msg_text: str = ""
    last_msg_ts: int = 0
    mood: str = MOOD_NORMAL
    mood_ts: int = 0

    @property
    def is_silenced(self) -> bool:
        return self.silence_until > int(time.time())

    @property
    def is_nuclear(self) -> bool:
        return self.annoy_score >= ANNOY_NUCLEAR_THRESHOLD

    @property
    def is_soft_mood(self) -> bool:
        if self.mood != MOOD_SOFT:
            return False
        return (int(time.time()) - self.mood_ts) < MOOD_SOFT_TTL_SEC


# ─── CONNECTION HELPERS ──────────────────────────────────────────────────────
@contextmanager
def _connect(db_path: str = DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: str = DB_PATH) -> None:
    with _connect(db_path) as conn:
        conn.executescript(SCHEMA)
        # Best-effort migrations — ignore if column already present.
        for stmt in MIGRATIONS:
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass


# ─── BASIC CRUD ──────────────────────────────────────────────────────────────
def ensure_user(user_id: int, username: str, db_path: str = DB_PATH) -> User:
    """Create the user if they don't exist, otherwise update their username."""
    now = int(time.time())
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id, username, mode, last_seen) "
            "VALUES (?, ?, ?, ?)",
            (user_id, username, DEFAULT_MODE, now),
        )
        conn.execute(
            "UPDATE users SET username = COALESCE(NULLIF(?, ''), username), "
            "last_seen = ? WHERE user_id = ?",
            (username, now, user_id),
        )
    return get_user(user_id, db_path) or User(user_id=user_id, username=username)


def get_user(user_id: int, db_path: str = DB_PATH) -> Optional[User]:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if not row:
            return None
        keys = row.keys()
        return User(
            user_id=row["user_id"],
            username=row["username"] or "",
            mode=row["mode"] or DEFAULT_MODE,
            roasts_received=row["roasts_received"] or 0,
            coins=row["coins"] or 0,
            burn_file=row["burn_file"] or DEFAULT_BURN,
            relationship_rank=row["relationship_rank"] or DEFAULT_RANK,
            silence_until=row["silence_until"] or 0,
            pet_of=row["pet_of"],
            spouse=row["spouse"],
            last_begged=row["last_begged"] or 0,
            last_seen=row["last_seen"] or 0,
            annoy_score=(row["annoy_score"] if "annoy_score" in keys else 0) or 0,
            annoy_last_ts=(row["annoy_last_ts"] if "annoy_last_ts" in keys else 0) or 0,
            last_msg_text=(row["last_msg_text"] if "last_msg_text" in keys else "") or "",
            last_msg_ts=(row["last_msg_ts"] if "last_msg_ts" in keys else 0) or 0,
            mood=(row["mood"] if "mood" in keys else MOOD_NORMAL) or MOOD_NORMAL,
            mood_ts=(row["mood_ts"] if "mood_ts" in keys else 0) or 0,
        )


# ─── ATOMIC UPDATES ──────────────────────────────────────────────────────────
def add_coins(user_id: int, delta: int, db_path: str = DB_PATH) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE users SET coins = coins + ? WHERE user_id = ?", (delta, user_id)
        )


def add_roast(user_id: int, db_path: str = DB_PATH) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE users SET roasts_received = roasts_received + 1 WHERE user_id = ?",
            (user_id,),
        )


def set_field(user_id: int, field: str, value, db_path: str = DB_PATH) -> None:
    """Set a single column. Whitelist columns to avoid SQL injection."""
    allowed = {
        "username",
        "mode",
        "burn_file",
        "relationship_rank",
        "silence_until",
        "pet_of",
        "spouse",
        "last_begged",
    }
    if field not in allowed:
        raise ValueError(f"Cannot set field '{field}'")
    with _connect(db_path) as conn:
        conn.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, user_id))


def silence_user(user_id: int, seconds: int, db_path: str = DB_PATH) -> int:
    until = int(time.time()) + seconds
    set_field(user_id, "silence_until", until, db_path=db_path)
    return until


def make_pet(user_id: int, owner_id: int, db_path: str = DB_PATH) -> None:
    set_field(user_id, "pet_of", owner_id, db_path=db_path)


def marry(user_id: int, spouse_id: int, db_path: str = DB_PATH) -> None:
    set_field(user_id, "spouse", spouse_id, db_path=db_path)
    set_field(spouse_id, "spouse", user_id, db_path=db_path)


def divorce(user_id: int, db_path: str = DB_PATH) -> Optional[User]:
    """Divorce the current user from their spouse. Returns the ex-spouse User."""
    me = get_user(user_id, db_path=db_path)
    if not me or not me.spouse:
        return None
    ex = get_user(me.spouse, db_path=db_path)
    set_field(user_id, "spouse", None, db_path=db_path)
    if ex:
        set_field(ex.user_id, "spouse", None, db_path=db_path)
    return ex


def update_burn_file(user_id: int, fact: str, db_path: str = DB_PATH) -> None:
    set_field(user_id, "burn_file", fact[:300], db_path=db_path)


# ─── ANNOYANCE MEMORY ────────────────────────────────────────────────────────
ANNOY_KEYWORDS = (
    "boring", "pakau", "useless", "bekar", "bekaar", "trash bot", "shut up",
    "chup kar", "chup ho", "stupid bot", "dumb bot", "bekar bot", "bot bekar",
    "faltu bot", "ghatiya bot", "third class", "low quality", "slow bot",
    "bot slow", "mat reply", "reply mat kar", "haar gaya", "loose ho",
    "loser bot", "fake bot", "tatti bot", "ai useless", "ai bekar",
)


def _decay_score(score: int, last_ts: int) -> int:
    if score <= 0:
        return 0
    now = int(time.time())
    hours = max(0, (now - last_ts) // 3600)
    new_score = score - hours * ANNOY_DECAY_PER_HOUR
    return max(0, new_score)


def bump_annoy(
    user_id: int,
    text: str,
    db_path: str = DB_PATH,
) -> int:
    """Score user's message for annoyingness, decay old score, return new score.

    +2 for each annoyance keyword.
    +1 for repeat of previous message.
    +1 for excessive caps (shouting).
    Decays by ANNOY_DECAY_PER_HOUR per hour idle.
    """
    user = get_user(user_id, db_path=db_path)
    if not user:
        return 0

    now = int(time.time())
    score = _decay_score(user.annoy_score, user.annoy_last_ts)
    text_lower = (text or "").lower().strip()

    for kw in ANNOY_KEYWORDS:
        if kw in text_lower:
            score += 2

    if text_lower and text_lower == (user.last_msg_text or "").lower():
        score += 1

    if len(text) >= 6:
        upper = sum(1 for c in text if c.isupper())
        letters = sum(1 for c in text if c.isalpha())
        if letters and upper / letters > 0.7:
            score += 1

    score = min(score, ANNOY_MAX_SCORE)

    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE users SET annoy_score = ?, annoy_last_ts = ?, "
            "last_msg_text = ?, last_msg_ts = ? WHERE user_id = ?",
            (score, now, text_lower[:200], now, user_id),
        )
    return score


def cool_off_annoy(user_id: int, db_path: str = DB_PATH) -> None:
    """Reset annoyance score (e.g. after the user behaves)."""
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE users SET annoy_score = 0, annoy_last_ts = ? WHERE user_id = ?",
            (int(time.time()), user_id),
        )


# ─── CONVERSATION HISTORY ────────────────────────────────────────────────────
def save_history(user_id: int, role: str, text: str, db_path: str = DB_PATH) -> None:
    """Append a message to a user's conversation history; trim to last N rows."""
    if not text:
        return
    if role not in ("user", "bot"):
        raise ValueError(f"Invalid role: {role}")
    now = int(time.time())
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO conversation_history (user_id, role, text, ts) "
            "VALUES (?, ?, ?, ?)",
            (user_id, role, text[:500], now),
        )
        # Trim per-user history to the most recent HISTORY_KEEP_PER_USER rows.
        conn.execute(
            "DELETE FROM conversation_history WHERE user_id = ? AND id NOT IN ("
            "  SELECT id FROM conversation_history WHERE user_id = ? "
            "  ORDER BY ts DESC LIMIT ?"
            ")",
            (user_id, user_id, HISTORY_KEEP_PER_USER),
        )


def get_history(
    user_id: int,
    limit: int = HISTORY_PROMPT_TURNS * 2,
    db_path: str = DB_PATH,
) -> list[tuple[str, str]]:
    """Return a chronological list of recent (role, text) for the user."""
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT role, text FROM conversation_history "
            "WHERE user_id = ? ORDER BY ts DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [(r["role"], r["text"]) for r in reversed(rows)]


# ─── ANTI-REPEAT (recent bot replies per user) ───────────────────────────────
def save_recent_reply(user_id: int, reply_text: str, db_path: str = DB_PATH) -> None:
    """Record a bot reply so we can avoid repeating it for the same user."""
    if not reply_text:
        return
    now = int(time.time())
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO recent_replies (user_id, reply_text, ts) VALUES (?, ?, ?)",
            (user_id, reply_text[:300], now),
        )
        conn.execute(
            "DELETE FROM recent_replies WHERE user_id = ? AND id NOT IN ("
            "  SELECT id FROM recent_replies WHERE user_id = ? "
            "  ORDER BY ts DESC LIMIT ?"
            ")",
            (user_id, user_id, RECENT_REPLY_KEEP),
        )


def get_recent_replies(
    user_id: int,
    limit: int = RECENT_REPLY_KEEP,
    db_path: str = DB_PATH,
) -> set[str]:
    """Return set of recent bot replies for this user (for anti-repeat check)."""
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT reply_text FROM recent_replies "
            "WHERE user_id = ? ORDER BY ts DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return {(r["reply_text"] or "").strip().lower() for r in rows}


# ─── USER FACTS / "BURN BOOK" ────────────────────────────────────────────────
def save_fact(user_id: int, fact: str, db_path: str = DB_PATH) -> None:
    """Save a detected fact about the user (idempotent)."""
    fact = (fact or "").strip()
    if not fact or len(fact) < 4:
        return
    fact = fact[:200]
    now = int(time.time())
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO user_facts (user_id, fact, ts) VALUES (?, ?, ?)",
            (user_id, fact, now),
        )
        # Trim oldest facts beyond cap.
        conn.execute(
            "DELETE FROM user_facts WHERE user_id = ? AND id NOT IN ("
            "  SELECT id FROM user_facts WHERE user_id = ? "
            "  ORDER BY ts DESC LIMIT ?"
            ")",
            (user_id, user_id, USER_FACTS_KEEP),
        )


def get_facts(user_id: int, db_path: str = DB_PATH) -> list[str]:
    """Return all remembered facts for this user (newest first)."""
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT fact FROM user_facts WHERE user_id = ? ORDER BY ts DESC",
            (user_id,),
        ).fetchall()
    return [r["fact"] for r in rows]


def forget_facts(user_id: int, db_path: str = DB_PATH) -> int:
    """Wipe all facts for a user (e.g., privacy opt-out). Returns rows deleted."""
    with _connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM user_facts WHERE user_id = ?", (user_id,)
        )
        return cur.rowcount or 0


# ─── REPLY VOTES (global like/dislike) ───────────────────────────────────────
def _hash_reply(reply_text: str) -> str:
    return hashlib.md5(
        (reply_text or "").strip().lower().encode("utf-8")
    ).hexdigest()


def vote_reply(reply_text: str, delta: int, db_path: str = DB_PATH) -> int:
    """Add/sub to the score for a reply text. Returns new score."""
    rt = (reply_text or "").strip()
    if not rt:
        return 0
    h = _hash_reply(rt)
    now = int(time.time())
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO reply_votes (reply_hash, reply_text, score, ts) "
            "VALUES (?, ?, 0, ?)",
            (h, rt[:300], now),
        )
        conn.execute(
            "UPDATE reply_votes SET score = score + ?, ts = ? WHERE reply_hash = ?",
            (delta, now, h),
        )
        row = conn.execute(
            "SELECT score FROM reply_votes WHERE reply_hash = ?", (h,)
        ).fetchone()
    return row["score"] if row else 0


def get_reply_score(reply_text: str, db_path: str = DB_PATH) -> int:
    """Return the global score for a reply text (0 if not seen)."""
    h = _hash_reply(reply_text)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT score FROM reply_votes WHERE reply_hash = ?", (h,)
        ).fetchone()
    return row["score"] if row else 0


# ─── MOOD AWARENESS ──────────────────────────────────────────────────────────
SOFT_MOOD_KEYWORDS = (
    "depressed", "depression", "suicidal", "kill myself", "end my life",
    "cant go on", "can't go on", "lost my mom", "lost my dad", "mom died",
    "dad died", "papa died", "mummy died", "mother died", "father died",
    "passed away", "no will to live", "self harm", "khud ko maar",
    "mar jaunga", "jeene ka mann nahi", "bohot dukhi hu", "bhot dukhi hu",
    "broken inside", "broken hu", "rona aa raha", "ro raha hu", "ro rahi hu",
    "alone hu", "akela hu", "depression hai", "anxiety attack", "panic attack",
    "no one cares", "kuch acha nahi lag raha", "kuch achha nahi lagta",
    "i want to die", "marna chahta hu", "marna chahti hu",
)


def detect_soft_mood(text: str) -> bool:
    """Return True if user message contains a genuinely sad/serious phrase."""
    if not text:
        return False
    low = text.lower()
    return any(k in low for k in SOFT_MOOD_KEYWORDS)


def set_mood(user_id: int, mood: str, db_path: str = DB_PATH) -> None:
    """Set the user's transient mood flag (auto-expires via TTL)."""
    if mood not in (MOOD_NORMAL, MOOD_SOFT):
        raise ValueError(f"Invalid mood: {mood}")
    now = int(time.time())
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE users SET mood = ?, mood_ts = ? WHERE user_id = ?",
            (mood, now, user_id),
        )


# ─── VIRAL MEMES (DYNAMIC) ──────────────────────────────────────────────────
def add_viral_meme(
    dialogue: str,
    tags: list[str],
    source: str = "manual",
    db_path: str = DB_PATH,
) -> bool:
    """Add a meme dialogue to the dynamic DB. Returns True if inserted."""
    dialogue = (dialogue or "").strip()
    if not dialogue:
        return False
    tag_str = ",".join(t.strip().lower() for t in tags if t and t.strip())
    now = int(time.time())
    try:
        with _connect(db_path) as conn:
            conn.execute(
                "INSERT INTO viral_memes_dynamic (dialogue, tags, source, score, ts) "
                "VALUES (?, ?, ?, 0, ?)",
                (dialogue, tag_str, source, now),
            )
        return True
    except sqlite3.IntegrityError:
        return False  # duplicate


def list_viral_memes(
    limit: int = 50,
    source: Optional[str] = None,
    db_path: str = DB_PATH,
) -> list[tuple[int, str, str, str, int]]:
    """Return rows: (id, dialogue, tags, source, score). Newest first."""
    sql = "SELECT id, dialogue, tags, source, score FROM viral_memes_dynamic"
    params: tuple = ()
    if source:
        sql += " WHERE source = ?"
        params = (source,)
    sql += " ORDER BY ts DESC LIMIT ?"
    params = params + (limit,)
    with _connect(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [(r["id"], r["dialogue"], r["tags"], r["source"], r["score"]) for r in rows]


def delete_viral_meme(meme_id: int, db_path: str = DB_PATH) -> bool:
    """Remove a meme by id. Returns True if deleted."""
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM viral_memes_dynamic WHERE id = ?", (meme_id,))
        return cur.rowcount > 0


def get_dynamic_memes_for_intent(
    intent: str,
    limit: int = 30,
    db_path: str = DB_PATH,
) -> list[str]:
    """Pull dynamic memes whose tags overlap with the given intent label.

    Mapping mirrors viral_memes.get_memes_for_intent() so manual + dynamic
    pools combine cleanly.
    """
    intent_to_tags = {
        "greeting": ["greeting", "generic", "fun"],
        "brag": ["brag", "delusion"],
        "insult": ["insult", "savage", "disrespect"],
        "question": ["question", "generic"],
        "compliment_fish": ["compliment_fish", "flirt", "cute"],
        "flirt": ["flirt", "cute"],
        "sad": [],
        "default": ["generic", "fun", "savage"],
    }
    tags = intent_to_tags.get(intent, ["generic"])
    if not tags:
        return []
    # SQLite has no array — store comma-sep, query with LIKE on each tag.
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT dialogue, tags FROM viral_memes_dynamic ORDER BY score DESC, ts DESC LIMIT ?",
            (limit * 4,),  # over-fetch so we can filter client-side
        ).fetchall()
    out: list[str] = []
    for r in rows:
        row_tags = {t.strip() for t in (r["tags"] or "").split(",") if t.strip()}
        if row_tags & set(tags):
            out.append(r["dialogue"])
        if len(out) >= limit:
            break
    return out


def count_viral_memes(db_path: str = DB_PATH) -> int:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS n FROM viral_memes_dynamic").fetchone()
    return int(row["n"]) if row else 0


# ─── RAGEBAIT PENDING ────────────────────────────────────────────────────────

def save_ragebait(
    chat_id: int, bot_msg_id: int, chain_json: str, db_path: str = DB_PATH
) -> None:
    now = int(time.time())
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO ragebait_pending (chat_id, bot_msg_id, chain_json, ts) "
            "VALUES (?, ?, ?, ?)",
            (chat_id, bot_msg_id, chain_json, now),
        )


def get_ragebait(
    chat_id: int, bot_msg_id: int, db_path: str = DB_PATH
) -> Optional[str]:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT chain_json FROM ragebait_pending WHERE chat_id = ? AND bot_msg_id = ?",
            (chat_id, bot_msg_id),
        ).fetchone()
    return row["chain_json"] if row else None


def delete_ragebait(
    chat_id: int, bot_msg_id: int, db_path: str = DB_PATH
) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            "DELETE FROM ragebait_pending WHERE chat_id = ? AND bot_msg_id = ?",
            (chat_id, bot_msg_id),
        )


def cleanup_old_ragebait(max_age_sec: int = 3600, db_path: str = DB_PATH) -> int:
    cutoff = int(time.time()) - max_age_sec
    with _connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM ragebait_pending WHERE ts < ?", (cutoff,)
        )
    return cur.rowcount
