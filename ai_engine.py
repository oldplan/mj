"""
=============================================================================
  ai_engine.py — Groq AI wrapper with multi-key rotation and DB fallback.

  • Multi-key support: pass a comma-separated list of API keys via env
    GROQ_API_KEYS. Engine rotates round-robin AND auto-fails-over on 429
    rate-limit errors, so MJ stays fast even when one key is exhausted.
  • Speed: low max_tokens (~80), single-attempt per key, fast fallback to
    local DB if all keys fail. End-to-end latency target: < 1s.
  • Nuclear mode: when a user is annoying (high annoy_score), MJ pulls from
    the deeper "MJ_NUCLEAR_ROASTS" set and the AI is told to go harder.
=============================================================================
"""

from __future__ import annotations

import logging
import os
import random
import re
import threading
import time
from typing import Iterable, List, Optional, Tuple

from groq import Groq, GroqError

import prompts
from hinglish_db import ALL_ROASTS, COMEBACK_TEMPLATES, EMOJI_COMBOS
from intent import INTENT_DEFAULT, INTENT_SAD, classify_intent
from viral_memes import MEME_FLAVOR_RATE, get_memes_for_intent
from mj_deep_savage import (
    ALL_MJ_DEEP,
    ANNOY_TRIGGER_REPLIES,
    BHOJPURI_FLAVOR_RATE,
    BHOJPURI_ROASTS,
    MJ_NUCLEAR_ROASTS,
)

log = logging.getLogger("ai_engine")


# ─── CONFIGURATION ───────────────────────────────────────────────────────────
TEXT_MODEL = "llama-3.3-70b-versatile"
TEXT_MODEL_FALLBACK = "llama-3.1-8b-instant"
VISION_MODEL = "meta-llama/llama-4-scout-17b-16e-instruct"
VOICE_MODEL = "whisper-large-v3-turbo"

MAX_WORDS = 20
SOFT_WORD_TARGET = 15

# Speed: kept tight so latency is sub-second.
DEFAULT_MAX_TOKENS = 80
NUCLEAR_MAX_TOKENS = 110  # nuclear replies can be slightly longer / more cutting
DEFAULT_TIMEOUT_SEC = 8

# Cool-off after a key hits a 429 — don't hammer it again immediately.
KEY_COOLDOWN_SEC = 60

# Anti-repeat / relevance retry budget (2 retries per category, total ≤3 calls).
MAX_RETRIES_FOR_QUALITY = 2

# Relevance check: minimum overlap between user msg keywords and AI reply keywords.
# Set low because Hinglish replies are often callback-based, not echo-based.
RELEVANCE_MIN_OVERLAP = 1
RELEVANCE_MIN_USER_WORDS = 4   # only enforce when user msg has enough content

# Self-eval (off by default — adds latency). Reads config.py first, env fallback.
def _read_self_eval_flag() -> bool:
    try:
        import config
        return bool(getattr(config, "ENABLE_SELF_EVAL", False))
    except ImportError:
        return os.environ.get("MJ_ENABLE_SELF_EVAL", "false").lower() in (
            "1", "true", "yes", "on"
        )


ENABLE_SELF_EVAL = _read_self_eval_flag()

# Adaptive length: short replies for group chats.
SHORT_REPLY_MAX_TOKENS = 50


def _split_keys(value: str) -> List[str]:
    """Parse a comma/space-separated list of API keys, dropping blanks."""
    if not value:
        return []
    parts = re.split(r"[,\s]+", value.strip())
    return [p for p in parts if p]


class _KeyPool:
    """Thread-safe round-robin pool of Groq API keys with cooldown.

    On a 429 / quota error we mark that key 'cool' for KEY_COOLDOWN_SEC and
    skip it. If ALL keys are cool, the oldest cool one is forced back into
    rotation as a last-ditch attempt.
    """

    def __init__(self, keys: Iterable[str]):
        self._keys: List[str] = list(dict.fromkeys(k for k in keys if k))
        if not self._keys:
            raise ValueError("No Groq API keys configured.")
        self._cool_until: dict[str, float] = {k: 0.0 for k in self._keys}
        self._idx = 0
        self._lock = threading.Lock()
        self._clients: dict[str, Groq] = {k: Groq(api_key=k) for k in self._keys}

    @property
    def size(self) -> int:
        return len(self._keys)

    def _next_index(self) -> int:
        with self._lock:
            idx = self._idx
            self._idx = (self._idx + 1) % len(self._keys)
            return idx

    def get_client(self) -> tuple[str, Groq]:
        """Return (key, client) for the next available key."""
        now = time.time()
        # Try each key once in round-robin order.
        for _ in range(len(self._keys)):
            idx = self._next_index()
            key = self._keys[idx]
            if self._cool_until.get(key, 0) <= now:
                return key, self._clients[key]
        # All cool — pick the one with earliest cool_until (least bad).
        with self._lock:
            key = min(self._keys, key=lambda k: self._cool_until.get(k, 0))
        log.warning("All Groq keys are cooling down; forcing key=%s", _mask(key))
        return key, self._clients[key]

    def mark_rate_limited(self, key: str) -> None:
        self._cool_until[key] = time.time() + KEY_COOLDOWN_SEC
        log.warning("Groq key %s rate-limited; cooling for %ds", _mask(key), KEY_COOLDOWN_SEC)


def _mask(key: str) -> str:
    if not key:
        return "<empty>"
    if len(key) <= 8:
        return "***"
    return key[:4] + "…" + key[-4:]


# ─── EMOJI HELPERS ───────────────────────────────────────────────────────────
_EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F0FF]"
)


def _has_emoji(text: str) -> bool:
    return bool(_EMOJI_RE.search(text))


def _looks_like_emoji_token(token: str) -> bool:
    if not _has_emoji(token):
        return False
    stripped = _EMOJI_RE.sub("", token).strip(",.;:!?- ")
    return not bool(stripped)


# ─── HINGLISH DETECTION ─────────────────────────────────────────────────────
# Common Hindi/Hinglish words that signal the reply is NOT pure English.
# If a reply has ZERO of these, it's pure English and should be replaced with DB.
_HINGLISH_MARKERS = frozenset({
    # Pronouns / particles
    "tu", "tum", "tera", "teri", "tere", "mera", "meri", "mere",
    "mai", "main", "hum", "uska", "uski", "unka", "apna", "apni",
    # Verbs / auxiliaries
    "hai", "hain", "tha", "thi", "the", "hoga", "hogi", "hota",
    "hoti", "karta", "karti", "karte", "karna", "karle", "karo",
    "kar", "karke", "bola", "boli", "bolte", "bolna", "bol",
    "dekh", "dekha", "dekhi", "dekhle", "dekho", "dikhta",
    "jaata", "jaati", "jaaye", "jaa", "ja", "aata", "aati",
    "aaye", "aa", "aaja", "raha", "rahi", "rahe",
    "chala", "chali", "chal", "chalo", "chalega",
    "deta", "deti", "dete", "de", "diya", "diye",
    "leta", "leti", "lete", "le", "liya", "liye",
    "pata", "padta", "padti", "lagta", "lagti", "lagte",
    "milta", "milti", "milega", "aayega", "jayega",
    "ho", "hu", "hun", "rehta", "rehti", "rehte",
    # Postpositions / conjunctions
    "se", "ko", "ki", "ka", "ke", "mein", "pe", "par",
    "aur", "bhi", "toh", "tere", "wala", "wali", "waale",
    # Question words
    "kya", "kyu", "kyun", "kaise", "kaisa", "kaisi", "kahan",
    "kitna", "kitni", "kitne", "kaun", "kis", "kab",
    # Common Hinglish words
    "bhai", "yaar", "abe", "oye", "arre", "arey", "haan", "nahi",
    "naa", "na", "ji", "achha", "accha", "theek", "thik",
    "bahut", "bohot", "boht", "zyada", "kam", "sab", "kuch",
    "koi", "woh", "yeh", "ye", "wo", "abhi", "phir", "fir",
    "pehle", "baad", "waise", "aise", "jaise", "chahe",
    "samajh", "sunle", "sun", "suno", "ruk", "ruko",
    "chhod", "bhag", "nikal", "hatt", "chup", "band",
    # Gaalis / savage words (strong Hinglish signal)
    "gadha", "ullu", "bewakoof", "nalayak", "nikamma",
    "kameena", "harami", "sala", "sali", "chamcha", "chapri",
    "jhandu", "fattu", "darpok", "namuna", "dhakkan",
    "tubelight", "panauti", "manhoos", "wahiyaat", "bakwaas",
    "ghatiya", "faltu", "bekar", "bekaar", "gawaar",
    "pappu", "chomu", "gobar", "keeda", "kachra",
    "tatti", "gandagi", "suar", "kutta", "bandar",
    "langoor", "bhains", "chuha", "chipkali", "pagal",
    "paagal", "buddhu", "fuddu", "bawla", "sanki",
    # Desi culture
    "shakal", "aukaat", "izzat", "beizzati", "chappal",
    "jugaad", "desi", "biryani", "chai", "maggi",
    "ladki", "ladka", "banda", "insaan", "duniya",
    "zindagi", "kismat", "bhagwan", "khuda",
    # Common verbs in Romanized Hindi
    "padhai", "seekh", "seekhle", "samjha", "samjhi",
    "sochle", "soch", "baat", "baatein", "roast", "jhaad",
})


def _is_pure_english(text: str) -> bool:
    """Return True if the reply has ZERO Hindi/Hinglish marker words.

    Pure English replies should be replaced with DB Hinglish lines.
    """
    if not text:
        return True
    # Strip emoji so they don't interfere with word extraction.
    cleaned = _EMOJI_RE.sub("", text).lower()
    tokens = set(re.findall(r"[a-zA-Z]+", cleaned))
    # If any token matches a Hinglish marker, it's not pure English.
    return not bool(tokens & _HINGLISH_MARKERS)


# ─── ANTI-REPEAT + RELEVANCE HELPERS ────────────────────────────────────────
_STOPWORDS = frozenset({
    # English
    "i", "you", "u", "is", "am", "are", "the", "a", "an", "to", "of",
    "and", "or", "but", "for", "in", "on", "at", "by", "with", "be",
    "do", "does", "did", "have", "has", "had", "no", "not", "yes",
    "your", "my", "me", "we", "us", "they", "them", "this", "that",
    # Hinglish
    "hai", "hain", "tha", "thi", "the", "aur", "kya", "kyu", "kyun",
    "tu", "tum", "main", "mai", "mera", "tera", "uska", "ye", "yeh",
    "wo", "woh", "se", "ko", "ki", "ka", "ke", "mein", "me", "par",
    "pe", "bhi", "ho", "hu", "hun", "haan", "nahi", "ji", "to", "toh",
    "achha", "accha", "thik", "theek",
    # Other noise
    "ok", "okay", "yo", "lol",
})


def _content_words(text: str) -> set[str]:
    """Lowercase content words from text (drop stopwords + punctuation)."""
    if not text:
        return set()
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    return {t for t in tokens if len(t) >= 3 and t not in _STOPWORDS}


def _is_relevant(reply: str, user_message: str) -> bool:
    """Best-effort soft relevance check — only enforces when user message is rich.

    For short user messages (e.g., 'hi'), we skip this check entirely.
    """
    user_words = _content_words(user_message)
    if len(user_words) < RELEVANCE_MIN_USER_WORDS:
        return True
    reply_words = _content_words(reply)
    if not reply_words:
        return False
    overlap = len(user_words & reply_words)
    return overlap >= RELEVANCE_MIN_OVERLAP


def _normalize_for_repeat(text: str) -> str:
    """Normalize a reply for anti-repeat comparison — strip emoji/punct/mentions."""
    no_emoji = _EMOJI_RE.sub("", text or "")
    no_emoji = re.sub(r"@\w+", "", no_emoji)
    # Strip common punctuation so "Tu Bekar Hai!" matches "tu bekar hai".
    no_emoji = re.sub(r"[!?.,;:\"'`\-–—]+", "", no_emoji)
    no_emoji = re.sub(r"\s+", " ", no_emoji)
    return no_emoji.strip().lower()


def _word_set(text: str) -> set[str]:
    """Extract lowercase alpha tokens (len>=3) from text for fuzzy compare."""
    return {t for t in re.findall(r"[a-zA-Z]+", (text or "").lower()) if len(t) >= 3}


def _fuzzy_similar(a: str, b: str, threshold: float = 0.70) -> bool:
    """True if two replies share >= threshold fraction of their content words."""
    wa, wb = _word_set(a), _word_set(b)
    if not wa or not wb:
        return False
    overlap = len(wa & wb)
    smaller = min(len(wa), len(wb))
    return (overlap / smaller) >= threshold if smaller else False


def _is_recent_repeat(reply: str, recent_replies: Optional[Iterable[str]]) -> bool:
    if not recent_replies or not reply:
        return False
    norm = _normalize_for_repeat(reply)
    for r in recent_replies:
        if _normalize_for_repeat(r) == norm:
            return True
        if _fuzzy_similar(reply, r):
            return True
    return False


# ─── MAIN ENGINE ─────────────────────────────────────────────────────────────
class AIEngine:
    """Groq-backed Hinglish savage reply generator.

    Args:
        api_keys: list of Groq API keys to rotate through.
        api_key:  legacy single-key arg (still accepted for back-compat).
    """

    def __init__(
        self,
        api_keys: Optional[Iterable[str]] = None,
        api_key: Optional[str] = None,
    ):
        keys: List[str] = []
        if api_keys:
            keys.extend(api_keys)
        if api_key:
            keys.append(api_key)
        if not keys:
            raise ValueError("Pass api_keys=[...] or api_key=... to AIEngine.")
        self._pool = _KeyPool(keys)
        log.info("AIEngine ready with %d Groq key(s).", self._pool.size)

    # ─── PUBLIC API ──────────────────────────────────────────────────────────
    def text_roast(
        self,
        user_name: str,
        user_message: str,
        is_tagged: bool = False,
        bot_username: str = "mjbot",
        context: str = "",
        nuclear: bool = False,
        history: Optional[Iterable[Tuple[str, str]]] = None,
        facts: Optional[Iterable[str]] = None,
        recent_replies: Optional[Iterable[str]] = None,
        soft_mood: bool = False,
        short_reply: bool = False,
        intent: Optional[str] = None,
        dynamic_memes: Optional[Iterable[str]] = None,
        force_mention: bool = False,
    ) -> str:
        """Generate a savage Hinglish text reply, capped at 20 words.

        Args:
            history:        list[(role, text)] of recent turns (memory).
            facts:          list of remembered facts about this user (burn book).
            recent_replies: set of recent bot replies for anti-repeat.
            soft_mood:      if True, force gentle/supportive mode.
            short_reply:    if True, ask for 5-9 word snappy reply (group mode).
            intent:         pre-computed intent label; auto-detected if None.
            dynamic_memes:  list of dynamic meme dialogues to seed the prompt
                            (combined with the manual seed inside prompts).
        """
        # Auto-detect intent if not supplied.
        if intent is None:
            intent = classify_intent(user_message)

        # Sad messages auto-trigger soft mood unless caller already set it.
        if intent == INTENT_SAD:
            soft_mood = True

        # Soft mood overrides nuclear (always be kind to genuinely sad users).
        effective_nuclear = nuclear and not soft_mood

        def _build_prompt() -> str:
            if is_tagged:
                return prompts.build_tag_reply_prompt(
                    user_name, user_message, bot_username,
                    nuclear=effective_nuclear,
                    intent=intent,
                    history=history,
                    facts=facts,
                    soft_mood=soft_mood,
                    short_reply=short_reply,
                    dynamic_memes=dynamic_memes,
                )
            return prompts.build_text_prompt(
                user_name, user_message, context,
                nuclear=effective_nuclear,
                intent=intent,
                history=history,
                facts=facts,
                soft_mood=soft_mood,
                short_reply=short_reply,
                dynamic_memes=dynamic_memes,
            )

        # First attempt.
        reply = self._chat_completion(
            system_prompt=_build_prompt(),
            user_content=user_message,
            nuclear=effective_nuclear,
            short_reply=short_reply,
        )

        # Quality retry: if reply is a repeat or irrelevant, retry up to MAX_RETRIES.
        for _attempt in range(MAX_RETRIES_FOR_QUALITY):
            if not reply:
                break
            cleaned_reply = self._strip_artifacts(reply)
            if soft_mood:
                break
            if _is_recent_repeat(cleaned_reply, recent_replies):
                log.info("Reply was a recent repeat — retrying (attempt %d).", _attempt + 1)
            elif not _is_relevant(cleaned_reply, user_message):
                log.info("Reply seemed irrelevant — retrying (attempt %d).", _attempt + 1)
            else:
                break
            retry = self._chat_completion(
                system_prompt=_build_prompt(),
                user_content=user_message,
                nuclear=effective_nuclear,
                short_reply=short_reply,
            )
            if retry:
                reply = retry

        # Optional self-eval: ask a small model whether the reply is good.
        # Off by default — adds latency. Toggled via MJ_ENABLE_SELF_EVAL=true.
        if ENABLE_SELF_EVAL and reply and not soft_mood:
            if not self._self_eval_passes(self._strip_artifacts(reply), user_message):
                log.info("Self-eval rejected reply — regenerating.")
                retry = self._chat_completion(
                    system_prompt=_build_prompt(),
                    user_content=user_message,
                    nuclear=effective_nuclear,
                    short_reply=short_reply,
                )
                if retry:
                    reply = retry

        return self._postprocess(
            reply,
            user_name,
            is_tagged=is_tagged,
            nuclear=effective_nuclear,
            soft_mood=soft_mood,
            intent=intent,
            dynamic_memes=dynamic_memes,
            recent_replies=recent_replies,
            force_mention=force_mention,
        )

    def photo_roast(self, user_name: str, photo_url: str, nuclear: bool = False) -> str:
        system_prompt = prompts.build_photo_prompt(user_name, nuclear=nuclear)
        try:
            _, client = self._pool.get_client()
            completion = client.chat.completions.create(
                model=VISION_MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": system_prompt},
                            {"type": "image_url", "image_url": {"url": photo_url}},
                        ],
                    }
                ],
                max_tokens=120,
                temperature=0.95,
                timeout=DEFAULT_TIMEOUT_SEC,
            )
            reply = completion.choices[0].message.content or ""
            return self._postprocess(reply, user_name, nuclear=nuclear)
        except GroqError as e:
            log.warning("Photo roast Groq error: %s", e)
        except Exception as e:  # noqa: BLE001
            log.warning("Photo roast failed: %s", e)
        from hinglish_db import PHOTO_ROASTS
        return random.choice(PHOTO_ROASTS)

    def transcribe_voice(self, file_path: str) -> Optional[str]:
        try:
            _, client = self._pool.get_client()
            with open(file_path, "rb") as f:
                result = client.audio.transcriptions.create(
                    file=(file_path, f.read()),
                    model=VOICE_MODEL,
                    response_format="text",
                )
            text = result if isinstance(result, str) else getattr(result, "text", "")
            return (text or "").strip() or None
        except Exception as e:  # noqa: BLE001
            log.warning("Voice transcription failed: %s", e)
            return None

    def voice_roast(self, user_name: str, transcription: str, nuclear: bool = False) -> str:
        system_prompt = prompts.build_voice_prompt(user_name, transcription, nuclear=nuclear)
        reply = self._chat_completion(
            system_prompt=system_prompt,
            user_content=transcription or "(empty voice note)",
            nuclear=nuclear,
        )
        return self._postprocess(reply, user_name, nuclear=nuclear)

    def command_response(self, user_name: str, command: str) -> str:
        system_prompt = prompts.build_command_response_prompt(user_name, command)
        reply = self._chat_completion(
            system_prompt=system_prompt,
            user_content=f"/{command}",
        )
        return self._postprocess(reply, user_name)

    # ─── INTERNAL ────────────────────────────────────────────────────────────
    def _chat_completion(
        self,
        system_prompt: str,
        user_content: str,
        nuclear: bool = False,
        short_reply: bool = False,
    ) -> str:
        """Try each key with primary model; on 429 rotate to next key.

        On hard failure of all keys, also try the smaller fallback model on
        the next key. Returns empty string when nothing works (DB fallback).
        """
        if short_reply:
            max_tokens = SHORT_REPLY_MAX_TOKENS
        else:
            max_tokens = NUCLEAR_MAX_TOKENS if nuclear else DEFAULT_MAX_TOKENS
        keys_tried: set[str] = set()

        # First pass: rotate through ALL keys with the primary model.
        for _ in range(self._pool.size):
            key, client = self._pool.get_client()
            if key in keys_tried:
                continue
            keys_tried.add(key)
            content = self._try_one(
                client, key, TEXT_MODEL, system_prompt, user_content, max_tokens
            )
            if content:
                return content

        # Second pass: fallback model on a single key (rate limits unlikely now).
        try:
            key, client = self._pool.get_client()
            content = self._try_one(
                client, key, TEXT_MODEL_FALLBACK, system_prompt, user_content, max_tokens
            )
            if content:
                return content
        except Exception as e:  # noqa: BLE001
            log.warning("Fallback model also failed: %s", e)
        return ""

    def _try_one(
        self,
        client: Groq,
        key: str,
        model: str,
        system_prompt: str,
        user_content: str,
        max_tokens: int,
    ) -> str:
        try:
            completion = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                max_tokens=max_tokens,
                temperature=1.05,
                top_p=0.90,
                # higher freq+presence penalties strongly discourage the model
                # from echoing the same words / phrases inside a single reply.
                frequency_penalty=1.0,
                presence_penalty=0.7,
                timeout=DEFAULT_TIMEOUT_SEC,
            )
            return (completion.choices[0].message.content or "").strip()
        except GroqError as e:
            msg = str(e).lower()
            if "rate" in msg or "429" in msg or "quota" in msg:
                self._pool.mark_rate_limited(key)
            else:
                log.warning("Groq error model=%s key=%s: %s", model, _mask(key), e)
        except Exception as e:  # noqa: BLE001
            log.warning("Unexpected AI error model=%s key=%s: %s", model, _mask(key), e)
        return ""

    def _self_eval_passes(self, reply: str, user_message: str) -> bool:
        """Cheap LLM judge: yes/no — is this reply savage + on-topic?

        Uses the small fast model. Off by default; enable via MJ_ENABLE_SELF_EVAL.
        """
        prompt = (
            "Tu ek strict judge hai. Niche ek user message hai aur ek bot ka reply. "
            "Bata reply 'GOOD' hai ya 'BAD':\n"
            "- GOOD: Hinglish, savage tone, on-topic to user msg, 5-25 words.\n"
            "- BAD: generic, repetitive, off-topic, refusal, English-only, ya boring.\n"
            "Sirf ek word reply de — GOOD ya BAD.\n\n"
            f"USER: {user_message}\nBOT: {reply}\n\nVerdict:"
        )
        try:
            _, client = self._pool.get_client()
            completion = client.chat.completions.create(
                model=TEXT_MODEL_FALLBACK,  # cheap fast model
                messages=[
                    {"role": "system", "content": "Reply with only GOOD or BAD."},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=4,
                temperature=0.0,
                timeout=4,
            )
            verdict = (completion.choices[0].message.content or "").strip().upper()
            return verdict.startswith("G")  # "GOOD"
        except Exception as e:  # noqa: BLE001
            log.warning("Self-eval failed (treating as pass): %s", e)
            return True

    @staticmethod
    def _strip_artifacts(reply: str) -> str:
        """Strip AI prefix/suffix artifacts from a raw model reply."""
        reply = (reply or "").strip()
        reply = re.sub(
            r"^(Bot|Reply|Savage Queen|MJ|AI|Assistant)\s*[:\-]\s*",
            "", reply, flags=re.I,
        )
        reply = reply.strip().strip('"').strip("'")
        reply = re.sub(r"\s*\([^)]{0,40}\)\s*", " ", reply).strip()
        # Collapse the AI repeating the same line / sentence twice within one reply.
        reply = AIEngine._dedupe_internal(reply)
        return reply

    @staticmethod
    def _dedupe_internal(reply: str) -> str:
        """Remove duplicate sentences / lines within a single reply.

        Models occasionally echo the same line twice (e.g. "Tu bekar hai. Tu
        bekar hai 💀"). We split on sentence terminators + newlines, normalize
        each piece, and drop any segment whose normalized form already appeared.
        Also drops the trailing half if the entire reply is two halves repeated.
        """
        if not reply:
            return reply

        # 1. Drop "AAA AAA" — full message repeated as one big sentence.
        text = reply.strip()
        if len(text) >= 12:
            half = len(text) // 2
            # try splits near the middle on whitespace
            for split in (half, text.find(" ", half)):
                if split <= 0 or split >= len(text):
                    continue
                left = text[:split].strip()
                right = text[split:].strip()
                if left and right and _normalize_for_repeat(left) == _normalize_for_repeat(right):
                    text = left
                    break

        # 2. Sentence-level dedupe.
        parts = re.split(r"(?<=[.!?…])\s+|\n+", text)
        seen: set[str] = set()
        kept: list[str] = []
        for p in parts:
            p = p.strip()
            if not p:
                continue
            norm = _normalize_for_repeat(p)
            if not norm:
                kept.append(p)
                continue
            if norm in seen:
                continue
            seen.add(norm)
            kept.append(p)

        out = " ".join(kept).strip()

        # 3. "Word-bigram tail" dedupe — catches "X Y X Y" without punctuation.
        words = out.split()
        if len(words) >= 6:
            n = len(words) // 2
            if " ".join(words[:n]).lower() == " ".join(words[n:n*2]).lower():
                out = " ".join(words[:n] + words[n*2:])

        return out.strip() or reply

    # Soft-mood emoji set (gentle, supportive — no skulls/fire).
    _SOFT_EMOJIS = ("🤍", "🌻", "💛", "🌷", "✨", "🫂")

    def _postprocess(
        self,
        reply: str,
        user_name: str,
        is_tagged: bool = False,
        nuclear: bool = False,
        soft_mood: bool = False,
        intent: Optional[str] = None,
        dynamic_memes: Optional[Iterable[str]] = None,
        recent_replies: Optional[Iterable[str]] = None,
        force_mention: bool = False,
    ) -> str:
        reply = self._strip_artifacts(reply)

        lowered = reply.lower()
        is_refusal = (
            "as an ai" in lowered
            or "i cannot" in lowered
            or "i'm sorry" in lowered
            or "as a language model" in lowered
            or "i'm not able" in lowered
        )
        if not reply or len(reply.split()) < 3 or is_refusal:
            log.info("Reply empty/short/refusal — using DB fallback.")
            reply = self._db_fallback(
                user_name,
                nuclear=nuclear,
                soft_mood=soft_mood,
                intent=intent,
                dynamic_memes=dynamic_memes,
                recent_replies=recent_replies,
            )

        if not soft_mood and _is_pure_english(reply):
            log.info("Reply was pure English — forcing Hinglish DB fallback.")
            reply = self._db_fallback(
                user_name,
                nuclear=nuclear,
                soft_mood=False,
                intent=intent,
                dynamic_memes=dynamic_memes,
                recent_replies=recent_replies,
            )

        # Soft-mood replies allow up to 25 words for a kind nudge; otherwise cap at 20.
        max_words = 25 if soft_mood else MAX_WORDS
        reply = self._cap_words(reply, max_words)

        # Mention handling — DEFAULT OFF. Telegram's native reply UI
        # already shows whose message we're replying to, so adding "@user"
        # in normal chat is redundant noise. Only prepend when the caller
        # explicitly asks (e.g. /roast, where the target's name carries
        # roast meaning).
        if not force_mention:
            # Strip a leading "@handle " the model may still emit out of
            # habit — keeps normal chats clean of unnecessary mentions.
            reply = re.sub(r"^@\w{2,40}[\s,:!\-]+", "", reply).lstrip()
        elif user_name and "@" + user_name not in reply:
            reply = f"@{user_name} {reply}"

        if not _has_emoji(reply):
            if soft_mood:
                reply = f"{reply} {random.choice(self._SOFT_EMOJIS)}"
            else:
                reply = f"{reply} {random.choice(EMOJI_COMBOS)}"
        return reply.strip()

    # Soft-mood fallback templates (used when AI fails on a sad user).
    _SOFT_FALLBACKS = (
        "Sun na, kabhi kabhi din bhaari lagte hain — ek deep breath le, paani pee, mai yahin hu 🤍",
        "Hey, jo feel ho raha hai woh valid hai. Kisi trusted insaan se baat kar — tu akela nahi hai 🌻",
        "Aaj ka din mushkil hai, kal nahi hoga — apna khayal rakh, kuch khaa le pehle 💛",
        "Ruk, saans le. Jo bhi chal raha hai uski weight mai samajh sakti hu — mai yahin sun rahi hu 🫂",
    )

    def _db_fallback(
        self,
        user_name: str,
        nuclear: bool = False,
        soft_mood: bool = False,
        intent: Optional[str] = None,
        dynamic_memes: Optional[Iterable[str]] = None,
        recent_replies: Optional[Iterable[str]] = None,
    ) -> str:
        """Pick a non-repeating roast from the local DB.

        Tries up to 5 candidates to avoid sending a line that was recently used.
        """
        if soft_mood:
            return random.choice(self._SOFT_FALLBACKS)

        def _pick() -> str:
            if nuclear:
                if random.random() < BHOJPURI_FLAVOR_RATE:
                    return random.choice(BHOJPURI_ROASTS)
                return random.choice(MJ_NUCLEAR_ROASTS)
            if intent and random.random() < MEME_FLAVOR_RATE:
                meme_pool: List[str] = list(get_memes_for_intent(intent))
                if dynamic_memes:
                    for m in dynamic_memes:
                        if m and m not in meme_pool:
                            meme_pool.append(m)
                if meme_pool:
                    return random.choice(meme_pool)
            if random.random() < BHOJPURI_FLAVOR_RATE:
                return random.choice(BHOJPURI_ROASTS)
            if user_name and random.random() < 0.5:
                template = random.choice(COMEBACK_TEMPLATES)
                return template.replace("{name}", user_name)
            if random.random() < 0.6:
                return random.choice(ALL_MJ_DEEP)
            return random.choice(ALL_ROASTS)

        for _ in range(5):
            candidate = _pick()
            if not _is_recent_repeat(candidate, recent_replies):
                return candidate
        return _pick()

    def annoy_quick_reply(self, user_name: str, force_mention: bool = False) -> str:
        """Fast non-AI reply for trivial annoy-tag spam (sub-50ms).

        Mention prepending is OFF by default — Telegram's reply UI already
        shows the target. Pass force_mention=True only if the caller really
        needs the @handle inline.
        """
        line = random.choice(ANNOY_TRIGGER_REPLIES)
        if force_mention and user_name and "@" + user_name not in line:
            line = f"@{user_name} {line}"
        return line

    @staticmethod
    def _cap_words(text: str, max_words: int) -> str:
        tokens = text.split()
        if len(tokens) <= max_words:
            return text
        tail = ""
        if _looks_like_emoji_token(tokens[-1]):
            tail = " " + tokens[-1]
            kept = tokens[: max_words - 1]
        else:
            kept = tokens[:max_words]
        trimmed = " ".join(kept).rstrip(",.;:!? ") + tail
        return trimmed.strip()
