"""
=============================================================================
  intent.py — Lightweight intent classification + fact extraction.

  Both rule-based for sub-millisecond speed (no extra LLM call). Used by:
   - Handlers to detect user mood / intent and route to the right prompt.
   - The "burn book" feature to remember things the user says about themselves
     so MJ can throw them back later.
=============================================================================
"""

from __future__ import annotations

import re
from typing import List


# ─── INTENT BUCKETS ─────────────────────────────────────────────────────────
INTENT_GREETING = "greeting"
INTENT_BRAG = "brag"
INTENT_INSULT = "insult"
INTENT_QUESTION = "question"
INTENT_COMPLIMENT_FISH = "compliment_fish"
INTENT_FLIRT = "flirt"
INTENT_SAD = "sad"
INTENT_DEFAULT = "default"

ALL_INTENTS = (
    INTENT_GREETING, INTENT_BRAG, INTENT_INSULT, INTENT_QUESTION,
    INTENT_COMPLIMENT_FISH, INTENT_FLIRT, INTENT_SAD, INTENT_DEFAULT,
)


# Keyword tables. Each is matched as a substring against the lowercased msg.
_GREETING_KW = (
    "hello", "hii", "namaste", "namaskar", "salaam", "salam",
    "good morning", "good evening", "good night", "gud mrng",
    "kya haal", "kaise ho", "kaisi ho", "kya scene",
    "kya bolti", "kya chal", "ram ram",
)
# Whole-word greetings (matched against tokens, not substrings).
_GREETING_TOKENS = {"hi", "hey", "hii", "hiiii", "yo", "sup", "gm", "gn"}

_BRAG_KW = (
    "main best", "mai best", "i am best", "i am the", "main hero", "mai hero",
    "main king", "mai king", "main rich", "mai rich", "main amir", "mai amir",
    "tu kuch nahi", "tum kuch nahi", "i am better", "i'm better",
    "main jeet", "mai jeet", "main top", "mai top", "i won",
    "main genius", "mai genius", "main pro", "mai pro", "alpha",
    "sigma male", "main sabse", "mai sabse",
)

_INSULT_KW = (
    "tu bekar", "tum bekar", "you are stupid", "you're stupid", "you suck",
    "tu pagal", "tum pagal", "tu ghatiya", "tum ghatiya", "tu chu",
    "you are dumb", "youre dumb", "tu boring", "tum boring", "tu bekaar",
    "trash bot", "stupid bot", "useless bot", "bekar bot", "ghatiya bot",
    "fake bot", "loser bot", "tatti bot", "tu fake", "tum fake",
    "tu jhutha", "tum jhuthe", "shut up", "chup kar",
)

_QUESTION_KW = (
    "kya hai", "kya ho", "kyu", "kyun", "why ", "what is", "whats your",
    "what's your", "kaha hai", "kahan hai", "kab", "where", "when ",
    "how do", "how does", "kaise", "tu kaun", "tum kaun", "who are you",
    "what are you",
)

_COMPLIMENT_FISH_KW = (
    "do you love me", "tu mujhe pyaar", "tum mujhe pyaar", "am i pretty",
    "kya main accha", "kya mai accha", "compliment de", "tareef kar",
    "do i look good", "main handsome", "mai handsome", "main cute",
    "mai cute", "praise me", "mujhe tareef",
)

_FLIRT_KW = (
    "i love you", "love you", "marry me", "shaadi karegi", "shaadi karoge",
    "tujhse pyaar", "tumse pyaar", "date me", "date karegi",
    "tu sundar", "tum sundar", "you are hot", "you're hot", "u r hot",
    "kiss", "smooch", "muah",
)

_SAD_KW = (
    # serious sadness — hand-tuned subset (MOOD_SOFT in database.py covers more)
    "i am sad", "im sad", "main udaas", "mai udaas", "depressed",
    "depression", "ro raha", "ro rahi", "rona aa raha",
    "alone hu", "akela hu", "akeli hu", "lonely hu",
    "no friends", "koi nahi mera",
)


def classify_intent(text: str) -> str:
    """Return one of the INTENT_* constants for the given user message."""
    if not text:
        return INTENT_DEFAULT
    low = text.lower().strip()

    # Sad first — overrides everything else (safety).
    if any(k in low for k in _SAD_KW):
        return INTENT_SAD

    # Insult check is high priority — if user attacks the bot, route to nuclear.
    if any(k in low for k in _INSULT_KW):
        return INTENT_INSULT

    # Compliment-fishing usually phrased as a question, so check before question.
    if any(k in low for k in _COMPLIMENT_FISH_KW):
        return INTENT_COMPLIMENT_FISH

    if any(k in low for k in _FLIRT_KW):
        return INTENT_FLIRT

    if any(k in low for k in _BRAG_KW):
        return INTENT_BRAG

    # Token-based greetings (any whole-word match).
    tokens = re.findall(r"[a-zA-Z]+", low)
    token_set = set(tokens)
    if token_set & _GREETING_TOKENS or any(k in low for k in _GREETING_KW):
        # If it's also a question (has '?' or interrogative kw), prefer question.
        if "?" not in text and not any(k in low for k in _QUESTION_KW):
            return INTENT_GREETING

    if "?" in text or any(k in low for k in _QUESTION_KW):
        return INTENT_QUESTION

    return INTENT_DEFAULT


# ─── FACT EXTRACTION ────────────────────────────────────────────────────────
# Patterns of the form: "main X hu" / "mai X hu" / "I am X" → capture X.
_SELF_DECLARE_PATTERNS = [
    re.compile(r"\b(?:main|mai|mein)\s+([a-zA-Z][a-zA-Z\s]{2,40}?)\s+(?:hu|hun|hoon|huu)\b", re.I),
    re.compile(r"\bi\s+am\s+(?:a\s+|an\s+|the\s+)?([a-zA-Z][a-zA-Z\s]{2,40})\b", re.I),
    re.compile(r"\bi'?m\s+(?:a\s+|an\s+|the\s+)?([a-zA-Z][a-zA-Z\s]{2,40})\b", re.I),
    re.compile(r"\bmera\s+(?:naam|name)\s+([a-zA-Z][a-zA-Z\s]{2,30})\b", re.I),
    re.compile(r"\bmy\s+(?:name|naam)\s+is\s+([a-zA-Z][a-zA-Z\s]{2,30})\b", re.I),
]

# Hobby/preference patterns: "I love X", "mujhe X pasand"
_PREFERENCE_PATTERNS = [
    re.compile(r"\bi\s+love\s+([a-zA-Z][a-zA-Z\s]{2,40})\b", re.I),
    re.compile(r"\bmujhe\s+([a-zA-Z][a-zA-Z\s]{2,40})\s+(?:pasand|achha|accha)\b", re.I),
    re.compile(r"\bmera\s+(?:favourite|favorite|fav)\s+([a-zA-Z][a-zA-Z\s]{2,40})\b", re.I),
]

# Job/relation patterns
_RELATION_PATTERNS = [
    re.compile(r"\bmera\s+(gf|girlfriend|bf|boyfriend|wife|husband|biwi|pati)\b", re.I),
    re.compile(r"\bmy\s+(gf|girlfriend|bf|boyfriend|wife|husband)\b", re.I),
    re.compile(r"\bmain\s+(engineer|doctor|lawyer|developer|coder|teacher|student|gamer|singer|dancer|cook)\b", re.I),
    re.compile(r"\bi\s+am\s+(?:an?\s+)?(engineer|doctor|lawyer|developer|coder|teacher|student|gamer|singer|dancer|cook)\b", re.I),
]


# Junk we never want to remember as a fact.
_FACT_BLACKLIST_PHRASES = (
    "the best", "best", "ok", "okay", "fine", "good", "bad", "not sure",
    "kuch nahi", "kuch ni", "nothing", "alright", "tu", "tum", "you",
    "here", "there", "yahan", "wahan", "abhi", "kal", "aaj", "thik",
    "thik hu", "fine hu", "ok hu", "okay hu",
)


def _is_junk_fact(fact: str) -> bool:
    low = fact.lower().strip()
    if len(low) < 4:
        return True
    if low in _FACT_BLACKLIST_PHRASES:
        return True
    # Reject pure stopwords / generic adjectives
    if low in {"happy", "sad", "tired", "thik", "fine", "ok", "okay"}:
        return True
    return False


def extract_facts(text: str) -> List[str]:
    """Pull short facts out of a user message. Returns a list of fact strings.

    Examples:
        "main engineer hu" → ["engineer"]
        "I love biryani"   → ["loves biryani"]
        "mera gf hai"      → ["has a girlfriend"]
    """
    if not text:
        return []
    facts: List[str] = []

    self_declared: List[str] = []
    for pat in _SELF_DECLARE_PATTERNS:
        for m in pat.finditer(text):
            fact = (m.group(1) or "").strip()
            if not _is_junk_fact(fact):
                self_declared.append(fact.lower())

    for pat in _PREFERENCE_PATTERNS:
        for m in pat.finditer(text):
            fact = (m.group(1) or "").strip()
            if not _is_junk_fact(fact):
                facts.append(f"loves {fact.lower()}")

    job_words = {"engineer", "doctor", "lawyer", "developer", "coder",
                 "teacher", "student", "gamer", "singer", "dancer", "cook"}
    for pat in _RELATION_PATTERNS:
        for m in pat.finditer(text):
            tag = (m.group(1) or "").strip().lower()
            if tag in ("gf", "girlfriend"):
                facts.append("has a girlfriend")
            elif tag in ("bf", "boyfriend"):
                facts.append("has a boyfriend")
            elif tag in ("wife", "biwi"):
                facts.append("married (wife)")
            elif tag in ("husband", "pati"):
                facts.append("married (husband)")
            elif tag in job_words:
                facts.append(f"is a {tag}")

    # If self-declared fact wasn't already covered by relation pattern, add it.
    relation_tags = job_words | {
        "gf", "girlfriend", "bf", "boyfriend", "wife", "husband", "biwi", "pati",
    }
    for f in self_declared:
        toks = f.split()
        if not toks:
            continue
        # Skip if already captured as a relation/job above.
        if any(t in relation_tags for t in toks):
            continue
        facts.append(f)

    # Dedup but preserve order, cap length.
    seen: set[str] = set()
    out: List[str] = []
    for f in facts:
        f = f.strip()[:80]
        if f and f not in seen:
            seen.add(f)
            out.append(f)
    return out[:4]  # cap per-message
