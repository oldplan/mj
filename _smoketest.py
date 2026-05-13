"""Comprehensive smoke test for MJ Hinglish bot.

Run: python3 _smoketest.py
"""
from __future__ import annotations

import os
import sys
import tempfile

# Tests must work without real Telegram/Groq creds — just exercise modules.
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ.pop("GROQ_API_KEY", None)

import database as db
from ai_engine import (
    AIEngine,
    _KeyPool,
    _split_keys,
    _has_emoji,
    _looks_like_emoji_token,
)
from hinglish_db import ALL_ROASTS, GAALIS, COMEBACK_TEMPLATES
from mj_deep_savage import (
    ALL_MJ_DEEP,
    ANNOY_TRIGGER_REPLIES,
    BHOJPURI_FLAVOR_RATE,
    BHOJPURI_ROASTS,
    BHOJPURI_SPICE_PALETTE,
    MJ_NUCLEAR_ROASTS,
    EXTRA_SAVAGE_BATCH_1,
    EXTRA_SAVAGE_BATCH_2,
    EXTRA_SAVAGE_BATCH_3,
    EXTRA_SAVAGE_BATCH_4,
    EXTRA_SAVAGE_BATCH_5,
    EXTRA_SAVAGE_BATCH_6,
    EXTRA_SAVAGE_BATCH_7,
    EXTRA_SAVAGE_BATCH_8,
)
import prompts


def test_db_init_and_annoy() -> None:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    try:
        db.init_db(path)
        u = db.ensure_user(101, "alice", db_path=path)
        assert u.user_id == 101
        assert u.annoy_score == 0
        assert not u.is_nuclear

        # Plain message — score should stay low
        assert db.bump_annoy(101, "hi mj how are you", db_path=path) == 0

        # Single annoyance keyword
        score = db.bump_annoy(101, "you are boring bot", db_path=path)
        assert score >= 2, score

        # Multiple keywords + repeat
        for _ in range(3):
            db.bump_annoy(101, "stupid bot useless trash bot", db_path=path)
        u_now = db.get_user(101, db_path=path)
        assert u_now and u_now.is_nuclear, f"expected nuclear, got score={u_now.annoy_score}"

        # Cool-off resets
        db.cool_off_annoy(101, db_path=path)
        u_now = db.get_user(101, db_path=path)
        assert u_now and u_now.annoy_score == 0
        print("[OK] DB init + annoyance memory works (nuclear toggles)")
    finally:
        os.unlink(path)


def test_db_marry_divorce() -> None:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    try:
        db.init_db(path)
        db.ensure_user(1, "ramesh", db_path=path)
        db.ensure_user(2, "priya", db_path=path)
        db.add_coins(2, 200, db_path=path)
        db.marry(1, 2, db_path=path)
        u1 = db.get_user(1, db_path=path)
        u2 = db.get_user(2, db_path=path)
        assert u1 and u2 and u1.spouse == 2 and u2.spouse == 1
        ex = db.divorce(1, db_path=path)
        assert ex and ex.user_id == 2
        u1 = db.get_user(1, db_path=path)
        assert u1 and u1.spouse is None
        print("[OK] DB marry/divorce/coins works")
    finally:
        os.unlink(path)


def test_keypool() -> None:
    pool = _KeyPool(["gsk_aaa1111", "gsk_bbb2222", "gsk_ccc3333"])
    assert pool.size == 3
    seen = set()
    for _ in range(6):
        key, _client = pool.get_client()
        seen.add(key)
    assert len(seen) == 3, "rotation should hit all keys"

    # Rate-limit one and ensure it's skipped
    pool.mark_rate_limited("gsk_aaa1111")
    seen = set()
    for _ in range(20):
        key, _ = pool.get_client()
        seen.add(key)
    assert "gsk_aaa1111" not in seen, "rate-limited key should be skipped"
    print("[OK] _KeyPool rotates and skips rate-limited keys")


def test_split_keys() -> None:
    assert _split_keys("a,b,c") == ["a", "b", "c"]
    assert _split_keys("a, b , c") == ["a", "b", "c"]
    assert _split_keys("a\nb c") == ["a", "b", "c"]
    assert _split_keys("") == []
    assert _split_keys("solo_key") == ["solo_key"]
    print("[OK] _split_keys parses all separator styles")


def test_word_cap() -> None:
    text = "ek do teen char paanch chhe saat aath nau das gyarah baarah terah chaudah pandrah solah satrah atharah unniis bees ikkis baais 💀"
    capped = AIEngine._cap_words(text, 20)
    assert len(capped.split()) <= 20, capped
    assert "💀" in capped, "emoji should be preserved"
    print("[OK] word-cap respects 20 words and preserves trailing emoji")


def test_emoji_detect() -> None:
    assert _has_emoji("hi 💀")
    assert not _has_emoji("hi there")
    assert _looks_like_emoji_token("💅")
    assert _looks_like_emoji_token("💀!")
    assert not _looks_like_emoji_token("hello")
    print("[OK] emoji helpers correctly classify")


def test_postprocess_strips_artifacts() -> None:
    engine = AIEngine.__new__(AIEngine)  # bypass init (no Groq key needed)
    # force_mention=True is the new opt-in for @-prepending. is_tagged alone
    # no longer prepends — normal chats use Telegram's reply UI instead.
    out = engine._postprocess(
        'Bot: "tu bekar hai bhai 💀"', "ramesh",
        is_tagged=True, force_mention=True,
    )
    assert "Bot:" not in out
    assert "@ramesh" in out
    print("[OK] postprocess strips Bot: prefix, quotes, adds @user when force_mention")


def test_postprocess_no_mention_default() -> None:
    """Default behaviour: no @-prepending even when is_tagged=True."""
    engine = AIEngine.__new__(AIEngine)
    out = engine._postprocess(
        'Bot: "tu bekar hai bhai 💀"', "ramesh", is_tagged=True
    )
    assert "Bot:" not in out
    assert "@ramesh" not in out, f"unexpected @-prepend: {out}"
    # Strips a leading @-handle the model emitted out of habit.
    out2 = engine._postprocess(
        "@ramesh tu bekar hai bhai 💀", "ramesh", is_tagged=True
    )
    assert not out2.startswith("@ramesh"), f"failed to strip leading @: {out2}"
    print("[OK] postprocess does NOT prepend @user without force_mention (and strips leading @)")


def test_postprocess_refusal_falls_back() -> None:
    engine = AIEngine.__new__(AIEngine)
    out = engine._postprocess(
        "I'm sorry, as an AI I cannot do that.", "priya",
        is_tagged=True, force_mention=True,
    )
    assert "as an ai" not in out.lower()
    assert "sorry" not in out.lower()
    assert "@priya" in out
    print("[OK] AI refusal triggers DB fallback (and @user tagging)")


def test_postprocess_nuclear_uses_nuclear_db() -> None:
    engine = AIEngine.__new__(AIEngine)
    # Run multiple iterations because nuclear fallback also gets ~15% Bhojpuri
    # sprinkle. Goal: at least 70% of empty-AI-replies in nuclear mode come
    # from the nuclear DB (the rest are Bhojpuri sprinkles, which is fine).
    nuclear_count = 0
    bhojpuri_count = 0
    runs = 100
    for _ in range(runs):
        out = engine._postprocess(
            "", "ramesh",
            is_tagged=True, nuclear=True, force_mention=True,
        )
        assert "@ramesh" in out
        line = out.replace("@ramesh ", "", 1).strip()
        if any(line in r or r in line for r in MJ_NUCLEAR_ROASTS):
            nuclear_count += 1
        elif any(line in r or r in line for r in BHOJPURI_ROASTS):
            bhojpuri_count += 1
    assert nuclear_count >= int(runs * 0.7), (
        f"nuclear fallback hit only {nuclear_count}/{runs} from MJ_NUCLEAR_ROASTS "
        f"(bhojpuri={bhojpuri_count})"
    )
    print(
        f"[OK] nuclear postprocess routes to MJ_NUCLEAR_ROASTS "
        f"({nuclear_count}/{runs} hits, {bhojpuri_count} bhojpuri sprinkles)"
    )


def test_prompts_build_with_nuclear_flag() -> None:
    p_normal = prompts.build_text_prompt("alice", "hi", nuclear=False)
    p_nuclear = prompts.build_text_prompt("alice", "hi", nuclear=True)
    assert "NUCLEAR" not in p_normal.upper().split("MJ")[0][:200] or "NUCLEAR" in p_nuclear
    assert "NUCLEAR MODE" in p_nuclear
    assert "NUCLEAR MODE" not in p_normal
    p_tag = prompts.build_tag_reply_prompt("alice", "hi", "mjbot", nuclear=True)
    assert "NUCLEAR" in p_tag
    p_photo = prompts.build_photo_prompt("alice", nuclear=True)
    assert "NUCLEAR" in p_photo
    p_voice = prompts.build_voice_prompt("alice", "hello", nuclear=True)
    assert "NUCLEAR" in p_voice
    # MJ persona present
    assert "MJ" in p_normal
    print("[OK] prompts build with nuclear flag correctly")


def test_db_dataset_sizes() -> None:
    n_roasts = len(ALL_ROASTS)
    n_gaalis = len(GAALIS)
    n_mj = len(ALL_MJ_DEEP)
    n_annoy = len(ANNOY_TRIGGER_REPLIES)
    n_nuclear = len(MJ_NUCLEAR_ROASTS)
    assert n_roasts >= 1000, n_roasts
    assert n_gaalis >= 100, n_gaalis
    assert n_mj >= 1000, n_mj
    assert n_annoy >= 400, n_annoy
    assert n_nuclear >= 200, n_nuclear
    # Zero duplicates in MJ deep set
    assert len(set(ALL_MJ_DEEP)) == len(ALL_MJ_DEEP), "duplicates in ALL_MJ_DEEP!"
    print(
        f"[OK] dataset sizes: roasts={n_roasts}, gaalis={n_gaalis}, "
        f"mj_deep={n_mj} ({n_annoy} annoy + {n_nuclear} nuclear)"
    )
    # Total unique entries across both DBs:
    combined = set(ALL_ROASTS) | set(ALL_MJ_DEEP)
    print(f"[OK] combined unique entries: {len(combined)}")


def test_db_fallback_picks_distinct_lines() -> None:
    engine = AIEngine.__new__(AIEngine)
    seen = set()
    for _ in range(200):
        seen.add(engine._db_fallback("user", nuclear=False))
    # Should pull from a wide variety
    assert len(seen) > 50, f"only {len(seen)} unique fallbacks in 200 calls"

    seen_n = set()
    for _ in range(100):
        seen_n.add(engine._db_fallback("user", nuclear=True))
    assert len(seen_n) > 20, f"only {len(seen_n)} unique nuclear fallbacks"
    print(f"[OK] fallback picks diverse lines (normal={len(seen)}, nuclear={len(seen_n)})")


def test_annoy_quick_reply() -> None:
    engine = AIEngine.__new__(AIEngine)
    # Default: no @-prepend (Telegram reply UI shows the target).
    out_default = engine.annoy_quick_reply("ramesh")
    assert "@ramesh" not in out_default, f"default should NOT tag: {out_default}"
    # force_mention=True: opt-in @-prepend.
    out_forced = engine.annoy_quick_reply("ramesh", force_mention=True)
    assert "@ramesh" in out_forced
    print("[OK] annoy_quick_reply: default no-tag, force_mention=True tags correctly")


def test_bhojpuri_dataset() -> None:
    assert 30 <= len(BHOJPURI_ROASTS) <= 200, len(BHOJPURI_ROASTS)
    assert len(set(BHOJPURI_ROASTS)) == len(BHOJPURI_ROASTS), "duplicates in BHOJPURI_ROASTS"
    # Bhojpuri lines should contain at least one Bhojpuri marker word
    markers = (
        "babu", "ka hua", "chup la", "bhag", "hamre", "hamare",
        "tor ", " tor", "ka karbe", "e ka", "e baba", "e bhai", "e ba",
        "ka samjha", "ka boltau", "rakhar", "gail", "chiraiya", "bhejal",
        "lawde", "babua",
    )
    miss = [r for r in BHOJPURI_ROASTS if not any(m in r.lower() for m in markers)]
    assert not miss, f"some lines missing bhojpuri markers: {miss[:3]}"
    # Should NOT be merged into ALL_MJ_DEEP (kept separate so flavor stays occasional)
    assert not (set(BHOJPURI_ROASTS) & set(ALL_MJ_DEEP)), \
        "BHOJPURI_ROASTS should NOT be in ALL_MJ_DEEP"
    assert 0 < BHOJPURI_FLAVOR_RATE <= 0.30, BHOJPURI_FLAVOR_RATE
    print(f"[OK] Bhojpuri dataset: {len(BHOJPURI_ROASTS)} unique lines, rate={BHOJPURI_FLAVOR_RATE}")


def test_bhojpuri_fallback_sprinkle() -> None:
    """Run fallback many times and verify Bhojpuri lines come up *occasionally*."""
    engine = AIEngine.__new__(AIEngine)
    bhoj_set = set(BHOJPURI_ROASTS)
    runs = 2000
    bhoj_hits = 0
    for _ in range(runs):
        line = engine._db_fallback("ramesh", nuclear=False)
        if line in bhoj_set:
            bhoj_hits += 1
    rate = bhoj_hits / runs
    # Should be roughly BHOJPURI_FLAVOR_RATE — give a generous tolerance
    assert 0.07 <= rate <= 0.25, f"unexpected bhojpuri sprinkle rate: {rate}"
    print(f"[OK] Bhojpuri fallback sprinkle rate ~{rate:.2%} (target ~{BHOJPURI_FLAVOR_RATE:.0%})")


def test_bhojpuri_prompt_hint_occasional() -> None:
    """Bhojpuri prompt hint should appear occasionally but not always."""
    seen_with = 0
    seen_without = 0
    for _ in range(500):
        p = prompts.build_text_prompt("alice", "hi", nuclear=False)
        if "BHOJPURI FLAVOR" in p:
            seen_with += 1
        else:
            seen_without += 1
    assert seen_with > 0, "Bhojpuri hint never appeared"
    assert seen_without > 0, "Bhojpuri hint always appeared (should be occasional)"
    rate = seen_with / 500
    assert 0.05 <= rate <= 0.30, f"unexpected bhojpuri prompt rate: {rate}"
    print(f"[OK] Bhojpuri prompt hint appears occasionally ({rate:.0%})")


# ─── PHASE 3 TESTS (intent / memory / facts / mood / tone / votes) ──────────

def test_intent_classify() -> None:
    from intent import (
        classify_intent, INTENT_GREETING, INTENT_BRAG, INTENT_INSULT,
        INTENT_QUESTION, INTENT_COMPLIMENT_FISH, INTENT_FLIRT, INTENT_SAD,
        INTENT_DEFAULT,
    )
    cases = [
        ("hi", INTENT_GREETING),
        ("hello mj", INTENT_GREETING),
        ("main best hu", INTENT_BRAG),
        ("tu bekar bot hai", INTENT_INSULT),
        ("kya kar rahi hai?", INTENT_QUESTION),
        ("am i pretty", INTENT_COMPLIMENT_FISH),
        ("i love you mj", INTENT_FLIRT),
        ("main bohot dukhi hu depression", INTENT_SAD),
        ("blah random text words", INTENT_DEFAULT),
    ]
    for text, expected in cases:
        got = classify_intent(text)
        assert got == expected, f"{text!r} → {got} (expected {expected})"
    print("[OK] intent classifier covers 8 intents correctly")


def test_intent_extract_facts() -> None:
    from intent import extract_facts
    cases = [
        ("main engineer hu", lambda f: any("engineer" in x for x in f)),
        ("I am a doctor", lambda f: any("doctor" in x for x in f)),
        ("I love biryani", lambda f: any("biryani" in x for x in f)),
        ("mera gf hai", lambda f: any("girlfriend" in x for x in f)),
        ("hello bhai", lambda f: f == []),
    ]
    for text, check in cases:
        got = extract_facts(text)
        assert check(got), f"{text!r} → {got}"
    print("[OK] fact extractor catches job/relation/love patterns")


def test_db_history_memory() -> None:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    try:
        db.init_db(path)
        db.ensure_user(99, "alice", db_path=path)
        for i in range(20):  # exceed HISTORY_KEEP_PER_USER
            role = "user" if i % 2 == 0 else "bot"
            db.save_history(99, role, f"msg {i}", db_path=path)
        history = db.get_history(99, limit=20, db_path=path)
        # Must be capped at HISTORY_KEEP_PER_USER
        assert len(history) <= db.HISTORY_KEEP_PER_USER, len(history)
        # Most recent should be msg 19 (or close)
        assert any("msg 19" in t for _, t in history), history[-3:]
        print(f"[OK] conversation history caps at {db.HISTORY_KEEP_PER_USER}, returns chronological")
    finally:
        os.unlink(path)


def test_db_burn_book() -> None:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    try:
        db.init_db(path)
        db.ensure_user(101, "ramesh", db_path=path)
        db.save_fact(101, "engineer", db_path=path)
        db.save_fact(101, "loves biryani", db_path=path)
        db.save_fact(101, "engineer", db_path=path)  # duplicate — should idempotent-skip
        facts = db.get_facts(101, db_path=path)
        assert "engineer" in facts and "loves biryani" in facts
        assert len(facts) == 2, facts  # dedup respected
        deleted = db.forget_facts(101, db_path=path)
        assert deleted == 2
        assert db.get_facts(101, db_path=path) == []
        print("[OK] burn-book save/dedup/forget works")
    finally:
        os.unlink(path)


def test_db_recent_replies_anti_repeat() -> None:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    try:
        db.init_db(path)
        db.ensure_user(33, "bob", db_path=path)
        for i in range(15):  # exceed RECENT_REPLY_KEEP
            db.save_recent_reply(33, f"reply {i}", db_path=path)
        recent = db.get_recent_replies(33, db_path=path)
        assert len(recent) <= db.RECENT_REPLY_KEEP, len(recent)
        assert "reply 14" in recent  # most recent kept
        print(f"[OK] recent replies cap at {db.RECENT_REPLY_KEEP}")
    finally:
        os.unlink(path)


def test_db_reply_votes() -> None:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    try:
        db.init_db(path)
        score1 = db.vote_reply("good roast 💀", +1, db_path=path)
        assert score1 == 1
        score2 = db.vote_reply("good roast 💀", +1, db_path=path)
        assert score2 == 2
        score3 = db.vote_reply("good roast 💀", -1, db_path=path)
        assert score3 == 1
        assert db.get_reply_score("good roast 💀", db_path=path) == 1
        # Different reply text = independent score
        assert db.get_reply_score("totally different", db_path=path) == 0
        print("[OK] reply_votes tracks +1/-1 and persists")
    finally:
        os.unlink(path)


def test_db_mood_detection_and_persistence() -> None:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    try:
        db.init_db(path)
        db.ensure_user(7, "user7", db_path=path)
        u = db.get_user(7, db_path=path)
        assert u and not u.is_soft_mood

        assert db.detect_soft_mood("main bohot dukhi hu") is True
        assert db.detect_soft_mood("i want to die") is True
        assert db.detect_soft_mood("hello") is False

        db.set_mood(7, db.MOOD_SOFT, db_path=path)
        u = db.get_user(7, db_path=path)
        assert u and u.is_soft_mood, "soft mood should be active"

        db.set_mood(7, db.MOOD_NORMAL, db_path=path)
        u = db.get_user(7, db_path=path)
        assert u and not u.is_soft_mood
        print("[OK] mood detection + soft-mood persistence works")
    finally:
        os.unlink(path)


def test_anti_repeat_helper() -> None:
    from ai_engine import _is_recent_repeat, _normalize_for_repeat
    recent = {"@ramesh tu bekar hai 💀", "tu pagal hai"}
    assert _is_recent_repeat("@ramesh tu bekar hai 💅", recent)  # different emoji
    assert _is_recent_repeat("Tu Bekar Hai!", {"tu bekar hai"})  # case insensitive
    assert not _is_recent_repeat("@ramesh tu mahaan hai", recent)
    print("[OK] anti-repeat normalizes and detects repeats")


def test_relevance_helper() -> None:
    from ai_engine import _is_relevant
    # Short user message → always relevant (no enforcement).
    assert _is_relevant("anything", "hi")
    # Long user message + clearly off-topic reply → False.
    assert not _is_relevant(
        "moon is round bro",
        "main aaj office gaya wahan boss ne project diya client se baat ki",
    )
    # Long user message + on-topic reply → True.
    assert _is_relevant(
        "office mein boss bohot tang karta hai",
        "office boss ki shakal dekh ke maja aata hoga 💀",
    )
    print("[OK] relevance check skips short msgs, enforces on long")


def test_prompt_intent_routing() -> None:
    from intent import INTENT_INSULT, INTENT_SAD, INTENT_BRAG
    p = prompts.build_text_prompt("alice", "tu bekar bot", intent=INTENT_INSULT)
    assert "INTENT" in p and ("ATTACK" in p or "Counter-roast" in p)
    p_sad = prompts.build_text_prompt("alice", "main udaas hu", soft_mood=True)
    assert "SOFT MODE" in p_sad
    assert "🤍" in p_sad or "supportive" in p_sad.lower()
    p_brag = prompts.build_text_prompt("alice", "main best hu", intent=INTENT_BRAG)
    assert "brag" in p_brag.lower() or "Pop the brag" in p_brag
    print("[OK] prompt routing injects intent + soft-mode booster")


def test_prompt_history_and_facts_injection() -> None:
    history = [("user", "main best player hu"), ("bot", "sure beta"), ("user", "hi")]
    facts = ["is a engineer", "has a girlfriend"]
    p = prompts.build_text_prompt(
        "alice", "kya haal", history=history, facts=facts,
    )
    assert "RECENT CHAT" in p
    assert "main best player hu" in p
    assert "BURN BOOK" in p
    assert "engineer" in p and "girlfriend" in p
    print("[OK] history + burn book inject correctly into prompt")


def test_prompt_short_reply_hint() -> None:
    p_long = prompts.build_text_prompt("alice", "kya haal", short_reply=False)
    p_short = prompts.build_text_prompt("alice", "kya haal", short_reply=True)
    assert "5-9 words" not in p_long
    assert "5-9 words" in p_short
    print("[OK] short_reply hint appears only when requested")


def test_prompt_tone_variants() -> None:
    seen_tones: set[str] = set()
    for _ in range(50):
        p = prompts.build_text_prompt("alice", "hi", tone="flirty_mean")
        if "flirty-mean" in p.lower():
            seen_tones.add("flirty_mean")
    assert "flirty_mean" in seen_tones
    p_corp = prompts.build_text_prompt("alice", "hi", tone="corporate")
    assert "corporate" in p_corp.lower()
    p_none = prompts.build_text_prompt("alice", "hi", tone="")
    assert "TONE VARIANT" not in p_none
    print("[OK] tone variants override correctly when forced")


def test_stickers_off_by_default() -> None:
    import stickers
    stickers.reload_stickers()
    # No env var set → no sticker.
    for _ in range(50):
        assert stickers.pick_sticker("hi", rate=1.0) is None
    print("[OK] stickers disabled when env vars unset")


def test_stickers_respect_env_var() -> None:
    import stickers
    os.environ["MJ_STICKER_HI"] = "CAACAGTESTID12345"
    stickers.reload_stickers()
    seen = set()
    for _ in range(200):
        out = stickers.pick_sticker("hi", rate=1.0)
        if out:
            seen.add(out)
    assert seen == {"CAACAGTESTID12345"}
    # rate=0 → never returns
    for _ in range(50):
        assert stickers.pick_sticker("hi", rate=0.0) is None
    del os.environ["MJ_STICKER_HI"]
    stickers.reload_stickers()
    print("[OK] stickers honor env var + rate gate")


def test_text_roast_signature_full_kwargs() -> None:
    """Smoke-test: text_roast accepts all new kwargs without crashing.

    Bypass init via __new__ + monkey-patch the chat completion to a stub.
    """
    engine = AIEngine.__new__(AIEngine)
    engine._chat_completion = lambda **kw: "@alice tu bekar hai bhai 💀"
    # force_mention=True keeps the @alice prefix (used by /roast).
    out = engine.text_roast(
        user_name="alice",
        user_message="hi mj",
        is_tagged=True,
        bot_username="mjbot",
        nuclear=False,
        history=[("user", "hello"), ("bot", "hello back")],
        facts=["engineer"],
        recent_replies=set(),
        soft_mood=False,
        short_reply=True,
        intent="greeting",
        force_mention=True,
    )
    assert out, "text_roast returned empty"
    assert "@alice" in out

    # Default (no force_mention): leading @alice should be stripped.
    engine._chat_completion = lambda **kw: "@alice tu bekar hai bhai 💀"
    out2 = engine.text_roast(
        user_name="alice",
        user_message="hi mj",
        is_tagged=True,
        intent="greeting",
    )
    assert out2 and "@alice" not in out2, f"default should NOT tag: {out2}"
    print("[OK] text_roast accepts full kwargs (force_mention gates @-prepend)")


def test_soft_mood_blocks_savage() -> None:
    """If soft_mood=True, fallback uses gentle templates not gaalis."""
    engine = AIEngine.__new__(AIEngine)
    for _ in range(50):
        line = engine._db_fallback("alice", soft_mood=True)
        # Must be one of the gentle templates
        assert any(k in line for k in ("🤍", "🌻", "💛", "🫂"))
        assert "bekar" not in line.lower()
        assert "gwar" not in line.lower()
    print("[OK] soft mood fallback never returns savage")


# ─── PHASE 4 — VIRAL MEMES ──────────────────────────────────────────────────
def test_viral_memes_seed_unique() -> None:
    from viral_memes import VIRAL_MEME_SEED, ALL_VIRAL_MEMES
    # Sufficient size
    assert len(VIRAL_MEME_SEED) >= 150, f"seed too small: {len(VIRAL_MEME_SEED)}"
    # No duplicates
    assert len(ALL_VIRAL_MEMES) == len(set(ALL_VIRAL_MEMES))
    # Every entry has at least 1 tag
    for line, tags in VIRAL_MEME_SEED:
        assert isinstance(line, str) and line.strip(), f"bad line: {line!r}"
        assert tags and all(isinstance(t, str) and t.strip() for t in tags), tags
    print(f"[OK] viral meme seed has {len(VIRAL_MEME_SEED)} unique lines")


def test_viral_memes_intent_lookup() -> None:
    from viral_memes import get_memes_for_intent
    # sad must return empty (no memes for sad ppl)
    assert get_memes_for_intent("sad") == []
    # brag must return at least 3
    brag = get_memes_for_intent("brag")
    assert len(brag) >= 3, brag
    # insult bucket should be richest
    insult = get_memes_for_intent("insult")
    assert len(insult) >= 5
    # default catch-all
    default = get_memes_for_intent("default")
    assert len(default) >= 5
    print(f"[OK] meme intent lookup: brag={len(brag)} insult={len(insult)} default={len(default)}")


def test_db_add_list_delete_meme() -> None:
    import database as db
    import tempfile, os as _os
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    f.close()
    try:
        db.init_db(f.name)
        assert db.count_viral_memes(db_path=f.name) == 0
        ok = db.add_viral_meme("test memeline 1", ["savage", "fun"], db_path=f.name)
        assert ok
        # dup
        assert not db.add_viral_meme("test memeline 1", ["savage"], db_path=f.name)
        db.add_viral_meme("ladle meow meow", ["cute", "flirt"], source="reddit", db_path=f.name)
        rows = db.list_viral_memes(db_path=f.name)
        assert len(rows) == 2
        first_id = rows[-1][0]  # oldest
        assert db.delete_viral_meme(first_id, db_path=f.name)
        assert db.count_viral_memes(db_path=f.name) == 1
    finally:
        _os.unlink(f.name)
    print("[OK] meme DB add/list/delete works")


def test_db_dynamic_memes_for_intent() -> None:
    import database as db
    import tempfile, os as _os
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    f.close()
    try:
        db.init_db(f.name)
        db.add_viral_meme("ladle meow meow", ["cute", "flirt"], db_path=f.name)
        db.add_viral_meme("ghodi bana dunga", ["threat", "savage"], db_path=f.name)
        db.add_viral_meme("aukaat dikha di", ["savage", "insult"], db_path=f.name)
        flirt = db.get_dynamic_memes_for_intent("flirt", db_path=f.name)
        assert "ladle meow meow" in flirt
        insult = db.get_dynamic_memes_for_intent("insult", db_path=f.name)
        assert "aukaat dikha di" in insult
        assert "ghodi bana dunga" in insult  # tagged 'savage'
        assert db.get_dynamic_memes_for_intent("sad", db_path=f.name) == []
    finally:
        _os.unlink(f.name)
    print("[OK] dynamic memes filter by intent")


def test_meme_fetcher_heuristic() -> None:
    from meme_fetcher import _heuristic_is_meme_dialogue
    # Hinglish memes — must pass
    for line in (
        "Ghodi bana dunga aaj agar phir aaya na",
        "Tu kis khet ki mooli hai",
        "Aukaat dikha di",
        "Sapne dekhna achhi baat hai",
    ):
        ok, tags = _heuristic_is_meme_dialogue(line)
        assert ok, f"should accept: {line!r}"
        assert tags
    # English-only — must fail
    for line in (
        "I love programming languages",
        "What is the weather today",
        "Buy our new shoes online",
    ):
        ok, _ = _heuristic_is_meme_dialogue(line)
        assert not ok, f"should reject: {line!r}"
    # Devanagari — must pass
    ok, _ = _heuristic_is_meme_dialogue("मैं तेरी माँ हूँ बोल")
    assert ok
    print("[OK] meme fetcher heuristic accepts Hinglish + Devanagari only")


def test_meme_fetcher_llm_classify_fallback() -> None:
    """If LLM returns garbage / fails, classify_fallback must use heuristic."""
    from meme_fetcher import _llm_classify

    # Returns invalid JSON → falls back to heuristic
    def bad_llm(_p: str) -> str:
        return "i don't know"

    ok, tags = _llm_classify("Tu kis khet ki mooli hai", bad_llm)
    assert ok and tags  # heuristic accepts this Hinglish line

    # Returns valid JSON → uses parsed result
    def good_llm(_p: str) -> str:
        return '{"is_dialogue": true, "tags": ["savage", "insult"]}'

    ok, tags = _llm_classify("Tu kis khet ki mooli hai", good_llm)
    assert ok
    assert "savage" in tags

    # LLM raises → falls back gracefully
    def err_llm(_p: str) -> str:
        raise RuntimeError("network down")

    ok, tags = _llm_classify("Sapne dekhna achhi baat hai", err_llm)
    assert ok and tags  # heuristic still accepts
    print("[OK] meme fetcher LLM classify falls back gracefully")


def test_prompt_meme_hint_occasional() -> None:
    """Meme hint should appear ~MEME_FLAVOR_RATE of the time."""
    import prompts
    from viral_memes import MEME_FLAVOR_RATE
    hits = 0
    runs = 800
    for _ in range(runs):
        p = prompts.build_text_prompt(
            user_name="alice",
            user_message="main hero hu",
            intent="brag",
        )
        if "VIRAL MEME PALETTE" in p:
            hits += 1
    actual = hits / runs
    # Allow ±50% slack for randomness
    assert MEME_FLAVOR_RATE * 0.5 <= actual <= MEME_FLAVOR_RATE * 1.6, (
        f"meme hint rate {actual:.3f} drifted from target {MEME_FLAVOR_RATE}"
    )
    print(f"[OK] meme hint appears at ~{actual*100:.1f}% (target {MEME_FLAVOR_RATE*100:.0f}%)")


def test_db_fallback_meme_sprinkle() -> None:
    """When intent is given, fallback occasionally returns a meme line."""
    from ai_engine import AIEngine
    from viral_memes import get_memes_for_intent
    engine = AIEngine.__new__(AIEngine)
    insult_memes = set(get_memes_for_intent("insult"))
    runs = 1000
    meme_hits = 0
    for _ in range(runs):
        line = engine._db_fallback("alice", nuclear=False, intent="insult")
        if line in insult_memes:
            meme_hits += 1
    rate = meme_hits / runs
    # Should be ~MEME_FLAVOR_RATE * (1 - other_paths_taken)
    # Just assert it's nonzero and not dominant.
    assert 0.05 <= rate <= 0.30, f"meme sprinkle rate looks wrong: {rate:.3f}"
    print(f"[OK] db_fallback meme sprinkle ~{rate*100:.1f}% for insult intent")


def main() -> int:
    tests = [
        test_db_init_and_annoy,
        test_db_marry_divorce,
        test_keypool,
        test_split_keys,
        test_word_cap,
        test_emoji_detect,
        test_postprocess_strips_artifacts,
        test_postprocess_no_mention_default,
        test_postprocess_refusal_falls_back,
        test_postprocess_nuclear_uses_nuclear_db,
        test_prompts_build_with_nuclear_flag,
        test_db_dataset_sizes,
        test_db_fallback_picks_distinct_lines,
        test_annoy_quick_reply,
        test_bhojpuri_dataset,
        test_bhojpuri_fallback_sprinkle,
        test_bhojpuri_prompt_hint_occasional,
        # Phase 3 (quality/memory/intent/mood/voting) —
        test_intent_classify,
        test_intent_extract_facts,
        test_db_history_memory,
        test_db_burn_book,
        test_db_recent_replies_anti_repeat,
        test_db_reply_votes,
        test_db_mood_detection_and_persistence,
        test_anti_repeat_helper,
        test_relevance_helper,
        test_prompt_intent_routing,
        test_prompt_history_and_facts_injection,
        test_prompt_short_reply_hint,
        test_prompt_tone_variants,
        test_stickers_off_by_default,
        test_stickers_respect_env_var,
        test_text_roast_signature_full_kwargs,
        test_soft_mood_blocks_savage,
        # Phase 4 (viral memes) —
        test_viral_memes_seed_unique,
        test_viral_memes_intent_lookup,
        test_db_add_list_delete_meme,
        test_db_dynamic_memes_for_intent,
        test_meme_fetcher_heuristic,
        test_meme_fetcher_llm_classify_fallback,
        test_prompt_meme_hint_occasional,
        test_db_fallback_meme_sprinkle,
    ]
    failures = 0
    for t in tests:
        try:
            t()
        except AssertionError as e:
            print(f"[FAIL] {t.__name__}: {e}")
            failures += 1
        except Exception as e:  # noqa: BLE001
            print(f"[ERROR] {t.__name__}: {e!r}")
            failures += 1
    print()
    if failures:
        print(f"❌ {failures} test(s) failed")
        return 1
    print("✅ All MJ smoke tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
