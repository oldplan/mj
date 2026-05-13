"""
=============================================================================
  handlers.py — Telegram message/command handlers for Savage Queen bot.
  Aiogram v3 + Hinglish AI engine + SQLite persistence.

  Tag-reply behaviour:
    - In groups, bot only replies if user TAGS it (mention) or REPLIES to it.
    - In private chat, bot replies to every message.
    - Bot uses Telegram's native reply threading to show the target — it
      does NOT prepend "@username" to the reply text in normal chats.
    - Only /roast (and similar mention-required commands) explicitly write
      the target's @handle in the reply.
=============================================================================
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
import time
from typing import Optional

from aiogram import Bot, Dispatcher, F, Router, types
from aiogram.enums import ChatAction, ChatType
from aiogram.filters import Command, CommandObject

import database as db
from ai_engine import AIEngine
from hinglish_db import (
    ALL_ROASTS,
    BIRTHDAY_ROASTS,
    BREAKUP_ROASTS,
    DARE_ROASTS,
    EXAM_ROASTS,
    FAREWELL_ROASTS,
    PHOTO_ROASTS,
    QUEEN_LINES,
    SHAYARI_BURNS,
    SHAYARI_BURNS_2,
    SPAM_ROASTS,
    VOICE_ROASTS,
)
from intent import classify_intent, extract_facts
from mj_deep_savage import RAGEBAIT_CHAINS
from stickers import pick_sticker

log = logging.getLogger("handlers")
router = Router(name="savage_queen")


# Container so we can wire bot + AI engine in once and use everywhere
class HandlerContext:
    bot: Bot
    ai: AIEngine
    bot_username: str = "mjbot"

    @classmethod
    def init(cls, bot: Bot, ai: AIEngine, bot_username: str) -> None:
        cls.bot = bot
        cls.ai = ai
        cls.bot_username = bot_username


# ─── HELPERS ─────────────────────────────────────────────────────────────────

def _username_of(user: Optional[types.User]) -> str:
    if not user:
        return "anonymous"
    return user.username or user.first_name or f"user{user.id}"


def _mention(user: Optional[types.User]) -> str:
    if not user:
        return "@user"
    if user.username:
        return f"@{user.username}"
    return user.first_name or "user"


def _is_bot_tagged(message: types.Message) -> bool:
    """True if the bot was @-mentioned OR the message is a reply to the bot."""
    bot_uname = HandlerContext.bot_username.lower()
    text = (message.text or message.caption or "").lower()
    if "@" + bot_uname in text:
        return True
    if message.reply_to_message and message.reply_to_message.from_user:
        if message.reply_to_message.from_user.username and (
            message.reply_to_message.from_user.username.lower() == bot_uname
        ):
            return True
    return False


def _strip_bot_mention(text: str) -> str:
    """Remove the @bot_username token from a message so the AI sees the actual content."""
    if not text:
        return text
    bot_uname = "@" + HandlerContext.bot_username
    cleaned = text.replace(bot_uname, "").replace(bot_uname.lower(), "").strip()
    return cleaned or text


# ─── COMMAND HANDLERS ────────────────────────────────────────────────────────

@router.message(Command("start"))
async def start_cmd(message: types.Message) -> None:
    user = message.from_user
    if not user:
        return
    db.ensure_user(user.id, _username_of(user))
    name = _mention(user)
    await message.answer(
        f"💅 *MJ — Hinglish Savage Queen Bot* 🔥\n\n"
        f"Aaja {name}, ab teri band bajegi yahan 😈\n"
        f"_Tu zyada annoy karega? Mai nuclear mode mein chali jaaungi 💣_\n\n"
        f"*Commands:*\n"
        f"`/roast` — Aaja, mujhse roast khaa\n"
        f"`/shayari` — Hinglish savage shayari sun\n"
        f"`/profile` — Apna pathetic data dekh\n"
        f"`/shop` — Meri rahem khareed (coins se)\n"
        f"`/beg` — Coins maang (har 12 ghante)\n"
        f"`/gamble <amount>` — Apne coins luta\n"
        f"`/marry` — (kisi ko reply kar) Toxic shaadi\n"
        f"`/divorce` — Apne spouse ke aadhe coins le ja\n"
        f"`/dare` — Mujhse dare le, agar himmat hai\n"
        f"`/like` — Reply pe karke mere roast ko upvote kar (+1 🪙)\n"
        f"`/dislike` — Reply pe karke roast ko downvote kar\n"
        f"`/cooloff` — Nuclear mode reset kar\n"
        f"`/forgetme` — Tera saara data wipe (privacy)\n"
        f"`/help` — Yeh menu phir se dekh\n\n"
        f"_Group mein mujhe @-tag kar ya mujhe reply kar — main reply kar dungi 💅_",
        parse_mode="Markdown",
    )


@router.message(Command("help"))
async def help_cmd(message: types.Message) -> None:
    await start_cmd(message)


@router.message(Command("profile"))
async def profile_cmd(message: types.Message) -> None:
    user = message.from_user
    if not user:
        return
    u = db.ensure_user(user.id, _username_of(user))
    text = (
        f"💅 *@{u.username} ki Official File*\n"
        f"Status: `{u.relationship_rank}`\n"
        f"Coins: {u.coins} 🪙\n"
        f"Roasts khaaye: {u.roasts_received}\n\n"
        f"_Queen ka note:_ {u.burn_file}"
    )
    await message.answer(text, parse_mode="Markdown")


@router.message(Command("shop"))
async def shop_cmd(message: types.Message) -> None:
    user = message.from_user
    if not user:
        return
    u = db.ensure_user(user.id, _username_of(user))
    await message.answer(
        f"💎 *Queen ka Shop* — Tere coins: {u.coins} 🪙\n\n"
        f"👑 *VIP Status* — 500 🪙 → `/buy vip`\n"
        f"🔇 *Kisi ko 1 ghante chup karwa* — 300 🪙 → `/buy silence` (reply karke)\n"
        f"🐾 *Kisi ko apna pet bana* — 200 🪙 → `/buy pet` (reply karke)\n"
        f"🧹 *Burn file mita* — 100 🪙 → `/buy wipe`\n\n"
        f"_Soch ke kharch karna, waise tu kharch karne layak nahi 💅_",
        parse_mode="Markdown",
    )


@router.message(Command("buy"))
async def buy_cmd(message: types.Message, command: CommandObject) -> None:
    user = message.from_user
    if not user:
        return
    u = db.ensure_user(user.id, _username_of(user))

    if not command.args:
        await message.answer(
            "Khareedna kya hai bhai? `/buy vip`, `/buy silence`, `/buy pet`, `/buy wipe` 💅",
            parse_mode="Markdown",
        )
        return

    item = command.args.lower().strip()

    if item == "vip":
        if u.coins < 500:
            await message.answer(
                f"500 chahiye 🪙, tera total {u.coins} hai. Broke rakhna mat 💸"
            )
            return
        db.add_coins(u.user_id, -500)
        db.set_field(u.user_id, "relationship_rank", "👑 VIP")
        await message.answer("Theek hai, VIP ban gaya 👑 ab cheekh mat zyada 💅")
        return

    if item == "wipe":
        if u.coins < 100:
            await message.answer(
                f"100 🪙 chahiye, tu broke hai 💸 secrets reh jaayenge files mein 😈"
            )
            return
        db.add_coins(u.user_id, -100)
        db.update_burn_file(u.user_id, "Burn file abhi-abhi mitayi gayi.")
        await message.answer("File mita di, abhi ke liye 🔥 phir naya banayegi queen 😈")
        return

    if item == "silence":
        if not message.reply_to_message or not message.reply_to_message.from_user:
            await message.answer("Kisi ke message pe REPLY kar ke /buy silence chala 🙂")
            return
        if u.coins < 300:
            await message.answer(f"300 🪙 chahiye, tere paas {u.coins} hai 💸")
            return
        target = message.reply_to_message.from_user
        db.ensure_user(target.id, _username_of(target))
        db.add_coins(u.user_id, -300)
        db.silence_user(target.id, 3600)
        await message.answer(
            f"🔇 {_mention(target)} 1 ghante ke liye chup. Paisa wasool 💅"
        )
        return

    if item == "pet":
        if not message.reply_to_message or not message.reply_to_message.from_user:
            await message.answer("Kisi pe REPLY karke `/buy pet` use kar 🙂")
            return
        if u.coins < 200:
            await message.answer(f"200 🪙 chahiye, tere paas {u.coins} hai 💀")
            return
        target = message.reply_to_message.from_user
        db.ensure_user(target.id, _username_of(target))
        db.add_coins(u.user_id, -200)
        db.make_pet(target.id, u.user_id)
        await message.answer(f"🐾 {_mention(target)} ab tera pet hai. Iski tragedy 💅")
        return

    await message.answer(
        "Aisa item nahi milega yahan: `vip`, `silence`, `pet`, `wipe` try kar 🙂",
        parse_mode="Markdown",
    )


@router.message(Command("beg"))
async def beg_cmd(message: types.Message) -> None:
    user = message.from_user
    if not user:
        return
    u = db.ensure_user(user.id, _username_of(user))
    now = int(time.time())
    if now - u.last_begged < 43200:
        remaining = 43200 - (now - u.last_begged)
        h = remaining // 3600
        m = (remaining % 3600) // 60
        await message.answer(
            f"Begga toh hai pehle se 🤲 abhi {h}h {m}m baad aana, sharam thodi rakh 😒"
        )
        return
    alms = random.randint(10, 100)
    db.add_coins(u.user_id, alms)
    db.set_field(u.user_id, "last_begged", now)
    await message.answer(f"Le, {alms} 🪙. Ab nikal yahan se, izzat ka tamasha mat banaa 💅")


@router.message(Command("gamble"))
async def gamble_cmd(message: types.Message, command: CommandObject) -> None:
    user = message.from_user
    if not user:
        return
    u = db.ensure_user(user.id, _username_of(user))

    if not command.args or not command.args.strip().isdigit():
        await message.answer(
            "Amount bata, gadhe. Example: `/gamble 50` 🙂", parse_mode="Markdown"
        )
        return

    amount = int(command.args.strip())
    if amount <= 0 or amount > u.coins:
        await message.answer(f"Tere paas sirf {u.coins} 🪙 hain. Sapne mat dekh 😒")
        return

    if random.random() < 0.40:
        db.add_coins(u.user_id, amount)
        await message.answer(
            f"🎰 *JEET* +{amount} 🪙. Chal aaj kismat ne kuch toh diya 💅",
            parse_mode="Markdown",
        )
    else:
        db.add_coins(u.user_id, -amount)
        await message.answer(
            f"🎰 *HAAR* -{amount} 🪙 chala gaya. Garibon ka khel hai yeh 💀",
            parse_mode="Markdown",
        )


@router.message(Command("marry"))
async def marry_cmd(message: types.Message) -> None:
    user = message.from_user
    if not user:
        return
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await message.answer("Kisi par REPLY kar ke /marry chala bhai 🙏")
        return
    target = message.reply_to_message.from_user
    if target.id == user.id:
        await message.answer("Khud se shaadi? Top tier tragedy bhai 🤡")
        return
    db.ensure_user(user.id, _username_of(user))
    db.ensure_user(target.id, _username_of(target))
    db.marry(user.id, target.id)
    await message.answer(
        f"💍 *TOXIC SHAADI:* {_mention(user)} aur {_mention(target)} ab pati-patni 💀\n"
        f"Do 3/10 mil ke ek 6/10 ban gaye. Tragic.",
        parse_mode="Markdown",
    )


@router.message(Command("divorce"))
async def divorce_cmd(message: types.Message) -> None:
    user = message.from_user
    if not user:
        return
    u = db.ensure_user(user.id, _username_of(user))
    if not u.spouse:
        await message.answer("Tu shaadi-shudaa nahi hai. Kya hi divorce karega 💀")
        return
    spouse = db.divorce(user.id)
    if not spouse:
        await message.answer("Spouse data corrupt ho gaya. Single bana diya tujhe 🚪")
        return
    stolen = max(0, spouse.coins // 2)
    if stolen:
        db.add_coins(spouse.user_id, -stolen)
        db.add_coins(user.id, stolen)
    spouse_handle = f"@{spouse.username}" if spouse.username else f"user{spouse.user_id}"
    await message.answer(
        f"💔 *DIVORCED.* {_mention(user)} ne {spouse_handle} se {stolen} 🪙 lutaa 💅",
        parse_mode="Markdown",
    )


@router.message(Command("roast"))
async def roast_cmd(message: types.Message) -> None:
    """/roast — scans target's chat memory + burn book and delivers a personal roast.

    - Reply karke /roast bhejo → us banda ka roast (nuclear).
    - Agar tu MJ ke khilaf /roast use kare (bot ke message pe reply karke ya
      apne msg mein @mj/mj likh ke), MJ EXTRA-NUCLEAR mode mein chali jaati hai
      aur user ko hi roast karti hai (apne aap ko nahi roast karti queen).
    """
    user = message.from_user
    if not user:
        return
    db.ensure_user(user.id, _username_of(user))

    bot_uname = HandlerContext.bot_username.lower()
    target = None
    used_against_bot = False

    if message.reply_to_message and message.reply_to_message.from_user:
        rep_user = message.reply_to_message.from_user
        if rep_user.is_bot or (
            rep_user.username and rep_user.username.lower() == bot_uname
        ):
            # /roast used against MJ herself — flip it back, extra-nuclear.
            used_against_bot = True
            target = user
        else:
            target = rep_user
    else:
        text_low = (message.text or "").lower()
        if (
            f"@{bot_uname}" in text_low
            or " mj" in text_low
            or text_low.endswith(" mj")
            or "mj ko" in text_low
            or "mjbot" in text_low
        ):
            # /roast mj — flip it back, extra-nuclear.
            used_against_bot = True
            target = user
        else:
            target = user

    if not target:
        target = user

    db.ensure_user(target.id, _username_of(target))
    name = _username_of(target)

    # Load target's chat history + burn book for personalized roast.
    history = db.get_history(target.id, limit=24)
    facts = db.get_facts(target.id)
    recent_replies = db.get_recent_replies(target.id)

    # Build a context hint from their data.
    context_parts: list[str] = []
    if facts:
        context_parts.append("User facts: " + " | ".join(facts[:6]))
    if history:
        recent_msgs = [msg for role, msg in history[-6:] if role == "user"]
        if recent_msgs:
            context_parts.append("Recent msgs: " + " | ".join(recent_msgs))
    if used_against_bot:
        context_parts.append(
            "WARNING: user ne MJ ke khilaf /roast use kiya — apne aap ko roast "
            "MAT kar; isi user ko EXTRA-NUCLEAR roast de, uske chats + facts "
            "use karke uski auqaat dikha."
        )
    context = "; ".join(context_parts) if context_parts else ""

    if used_against_bot:
        prompt_msg = (
            f"/roast mj — {name} ne mujh par /roast use kiya hai. Apne aap ko "
            f"mat roast kar — ISI {name} ko nuclear roast de uske chats + "
            f"facts dekh ke. Personal hit maar — uske own messages ka mazaak "
            f"uda. Iski aukaat zameen pe la."
        )
    else:
        prompt_msg = (
            f"/roast — {name} ko scan karke uski aukaat dikha. Iske chats "
            f"aur facts dekh ke uski personality, life, choti baatein use "
            f"karke ek personal nuclear roast de — generic mat reh."
        )

    reply = HandlerContext.ai.text_roast(
        user_name=name,
        user_message=prompt_msg,
        context=context,
        is_tagged=True,
        nuclear=True,
        bot_username=HandlerContext.bot_username,
        intent="insult",
        history=history,
        facts=facts,
        recent_replies=recent_replies,
        # /roast explicitly tags the target's @handle so the chat can see
        # WHO is being roasted (this is a top-level message.answer, not
        # a Telegram reply — there's no native threading hint).
        force_mention=True,
    )

    db.add_roast(target.id)
    db.add_coins(user.id, 5)
    db.save_history(target.id, "bot", reply)
    db.save_recent_reply(target.id, reply)
    await message.answer(reply)


@router.message(Command("shayari"))
async def shayari_cmd(message: types.Message) -> None:
    line = random.choice(SHAYARI_BURNS + SHAYARI_BURNS_2)
    await message.answer(line)


@router.message(Command("dare"))
async def dare_cmd(message: types.Message) -> None:
    line = random.choice(DARE_ROASTS)
    await message.answer(line)


# ─── FEEDBACK / MEMORY COMMANDS ──────────────────────────────────────────────

@router.message(Command("like"))
async def like_cmd(message: types.Message) -> None:
    """Reply to one of MJ's roasts with /like to upvote it (global ranking)."""
    user = message.from_user
    if not user:
        return
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await message.answer("Mere kisi reply pe REPLY karke /like maar 💅")
        return
    if message.reply_to_message.from_user.is_bot is False:
        await message.answer("Mere reply pe karna /like, kisi aur ka mat 💀")
        return
    target_text = (message.reply_to_message.text or "").strip()
    if not target_text:
        await message.answer("Yeh roast read nahi hua, ek aur try kar 🙂")
        return
    score = db.vote_reply(target_text, +1)
    db.add_coins(user.id, 1)
    await message.reply(f"Noted 💅 ab is line ka score: {score}")


@router.message(Command("dislike"))
async def dislike_cmd(message: types.Message) -> None:
    """Reply to one of MJ's roasts with /dislike to downvote it."""
    user = message.from_user
    if not user:
        return
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await message.answer("Mere kisi reply pe REPLY karke /dislike maar 🙄")
        return
    target_text = (message.reply_to_message.text or "").strip()
    if not target_text:
        await message.answer("Yeh roast read nahi hua, ek aur try kar 🙂")
        return
    score = db.vote_reply(target_text, -1)
    await message.reply(f"Hmph, fine. Score ab {score} 😒")


@router.message(Command("forgetme"))
async def forgetme_cmd(message: types.Message) -> None:
    """Wipe everything MJ remembers about this user (privacy opt-out)."""
    user = message.from_user
    if not user:
        return
    db.ensure_user(user.id, _username_of(user))
    deleted = db.forget_facts(user.id)
    # Also clear conversation history + recent replies for this user.
    with db._connect() as conn:
        conn.execute("DELETE FROM conversation_history WHERE user_id = ?", (user.id,))
        conn.execute("DELETE FROM recent_replies WHERE user_id = ?", (user.id,))
    await message.answer(
        f"🧹 Tera saara data wipe kar diya — {deleted} burn-book entries gone. "
        f"Ab nayi shuruaat se roast karungi 💅"
    )


@router.message(Command("cooloff"))
async def cooloff_cmd(message: types.Message) -> None:
    """Reset annoyance score to 0 (exit nuclear mode)."""
    user = message.from_user
    if not user:
        return
    db.ensure_user(user.id, _username_of(user))
    db.cool_off_annoy(user.id)
    db.set_mood(user.id, db.MOOD_NORMAL)
    await message.answer("Theek hai, peace 🤝 nuclear mode off — par next time dhyaan rakh 💅")


# ─── ADMIN: VIRAL MEMES ──────────────────────────────────────────────────────
def _is_admin(user_id: int) -> bool:
    """User is admin if their id appears in config.ADMIN_IDS."""
    try:
        import config
    except ImportError:
        return False
    admin_ids = getattr(config, "ADMIN_IDS", []) or []
    try:
        return int(user_id) in {int(x) for x in admin_ids}
    except (TypeError, ValueError):
        return False


@router.message(Command("addmeme"))
async def addmeme_cmd(message: types.Message, command: CommandObject) -> None:
    """Admin: add a viral meme dialogue to the dynamic DB.

    Usage: /addmeme <dialogue> | <tag1,tag2,...>
    Example: /addmeme jhol nahi karne ka | scam,shady
    """
    user = message.from_user
    if not user or not _is_admin(user.id):
        return  # silent ignore for non-admins
    args = (command.args or "").strip()
    if not args or "|" not in args:
        await message.answer(
            "Use: `/addmeme <dialogue> | <tag1,tag2,...>`\n"
            "Eg: `/addmeme jhol nahi karne ka | scam,shady`"
        )
        return
    dialogue, tags_part = args.split("|", 1)
    dialogue = dialogue.strip()
    tags = [t.strip().lower() for t in tags_part.split(",") if t.strip()]
    if not dialogue or not tags:
        await message.answer("Dialogue ya tags missing hai 🙄")
        return
    inserted = db.add_viral_meme(dialogue, tags, source="manual")
    if inserted:
        await message.answer(f"✅ Saved meme — '{dialogue}' tags={tags}")
    else:
        await message.answer("⚠️ Yeh meme already DB mein hai (duplicate).")


@router.message(Command("listmemes"))
async def listmemes_cmd(message: types.Message) -> None:
    """Admin: show recent dynamic memes."""
    user = message.from_user
    if not user or not _is_admin(user.id):
        return
    rows = db.list_viral_memes(limit=20)
    total = db.count_viral_memes()
    if not rows:
        await message.answer("Dynamic meme DB abhi khali hai. /addmeme se add kar 💅")
        return
    lines = [f"📓 Total: {total} memes\n"]
    for mid, dialogue, tags, source, score in rows:
        lines.append(f"#{mid} [{source}] {dialogue} ({tags}) score={score}")
    out = "\n".join(lines)
    if len(out) > 3500:
        out = out[:3490] + "\n…"
    await message.answer(out)


@router.message(Command("delmeme"))
async def delmeme_cmd(message: types.Message, command: CommandObject) -> None:
    """Admin: delete a meme by id. Usage: /delmeme 7"""
    user = message.from_user
    if not user or not _is_admin(user.id):
        return
    args = (command.args or "").strip()
    if not args.isdigit():
        await message.answer("Use: `/delmeme <id>`")
        return
    deleted = db.delete_viral_meme(int(args))
    await message.answer("🗑️ Deleted." if deleted else "ID nahi mila.")


@router.message(Command("fetchmemes"))
async def fetchmemes_cmd(message: types.Message) -> None:
    """Admin: trigger an immediate Reddit meme fetch (otherwise runs daily)."""
    user = message.from_user
    if not user or not _is_admin(user.id):
        return
    try:
        from meme_fetcher import run_fetch
    except ImportError:
        await message.answer("Meme fetcher module load nahi hua.")
        return
    await message.answer("🌾 Reddit se meme harvest shuru ho raha hai...")
    try:
        # Synchronous network call — keep heuristic-only (no LLM) for speed.
        stats = run_fetch()
        await message.answer(
            f"Done! fetched={stats['fetched']} kept={stats['kept']} "
            f"dup={stats['dup']} errors={stats['errors']}"
        )
    except Exception as e:  # noqa: BLE001
        log.exception("fetchmemes failed: %s", e)
        await message.answer(f"⚠️ Fetch failed: {e}")


# ─── MEDIA HANDLERS ──────────────────────────────────────────────────────────

@router.message(F.voice)
async def voice_handler(message: types.Message) -> None:
    user = message.from_user
    if not user:
        return
    u = db.ensure_user(user.id, _username_of(user))
    if u.is_silenced:
        return

    await HandlerContext.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    voice_file = await HandlerContext.bot.get_file(message.voice.file_id)
    local_path = f"/tmp/voice_{user.id}_{int(time.time())}.ogg"
    try:
        await HandlerContext.bot.download_file(voice_file.file_path, local_path)
        transcript = HandlerContext.ai.transcribe_voice(local_path)
        if not transcript:
            await message.reply(random.choice(VOICE_ROASTS))
            return
        u_now = db.get_user(user.id) or u
        reply = HandlerContext.ai.voice_roast(
            user_name=_username_of(user),
            transcription=transcript,
            nuclear=u_now.is_nuclear,
        )
        db.add_roast(user.id)
        db.add_coins(user.id, 10)
        await message.reply(f"👂 _heard:_ {transcript}\n\n{reply}")
    except Exception as e:  # noqa: BLE001
        log.exception("voice_handler crashed: %s", e)
        await message.reply(random.choice(VOICE_ROASTS))
    finally:
        if os.path.exists(local_path):
            try:
                os.remove(local_path)
            except OSError:
                pass


@router.message(F.photo)
async def photo_handler(message: types.Message) -> None:
    user = message.from_user
    if not user:
        return
    u = db.ensure_user(user.id, _username_of(user))
    if u.is_silenced:
        return

    await HandlerContext.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    photo = message.photo[-1]
    file = await HandlerContext.bot.get_file(photo.file_id)
    bot_token = HandlerContext.bot.token
    file_url = f"https://api.telegram.org/file/bot{bot_token}/{file.file_path}"

    try:
        u_now = db.get_user(user.id) or u
        reply = HandlerContext.ai.photo_roast(
            user_name=_username_of(user),
            photo_url=file_url,
            nuclear=u_now.is_nuclear,
        )
        db.add_roast(user.id)
        db.add_coins(user.id, 10)
        await message.reply(reply)
    except Exception as e:  # noqa: BLE001
        log.exception("photo_handler crashed: %s", e)
        await message.reply(random.choice(PHOTO_ROASTS))


# ─── CATCH-ALL TEXT HANDLER (must be last) ───────────────────────────────────
@router.message(F.text)
async def text_handler(message: types.Message) -> None:
    user = message.from_user
    if not user or not message.text:
        return

    u = db.ensure_user(user.id, _username_of(user))
    if u.is_silenced:
        return

    is_private = message.chat.type == ChatType.PRIVATE
    is_tagged = _is_bot_tagged(message)

    # In group chats, only respond if tagged or replied-to.
    if not is_private and not is_tagged:
        return

    await HandlerContext.bot.send_chat_action(message.chat.id, ChatAction.TYPING)

    user_text = _strip_bot_mention(message.text)
    name = _username_of(user)

    # ── RAGEBAIT CHECK: if user replied to a bot ragebait message, deliver punchline
    if message.reply_to_message and message.reply_to_message.from_user:
        replied_bot = message.reply_to_message.from_user
        if replied_bot.id == (await HandlerContext.bot.get_me()).id:
            chain_json = db.get_ragebait(message.chat.id, message.reply_to_message.message_id)
            if chain_json:
                chain_map = json.loads(chain_json)
                user_lower = user_text.strip().lower()
                punchline = chain_map.get("default", "")
                for keyword, punch in chain_map.items():
                    if keyword != "default" and keyword in user_lower:
                        punchline = punch
                        break
                db.delete_ragebait(message.chat.id, message.reply_to_message.message_id)
                if punchline:
                    # No @-prepend — Telegram reply threading already shows
                    # whose msg this is responding to.
                    final = punchline
                    db.add_roast(user.id)
                    db.save_history(user.id, "bot", final)
                    db.save_recent_reply(user.id, final)
                    await message.reply(final)
                    return

    # Score the user's annoyance (keywords / repeats / shouting), then re-fetch.
    db.bump_annoy(user.id, user_text)

    # Detect mood (sad / serious) — overrides nuclear if true.
    if db.detect_soft_mood(user_text):
        db.set_mood(user.id, db.MOOD_SOFT)

    u_after = db.get_user(user.id) or u
    nuclear = u_after.is_nuclear
    soft_mood = u_after.is_soft_mood

    # Intent classification (greeting, brag, insult, sad, etc.)
    intent = classify_intent(user_text)

    # Pull memory + burn-book + recent replies for this user.
    history = db.get_history(user.id)
    facts = db.get_facts(user.id)
    recent_replies = db.get_recent_replies(user.id)

    # Pull dynamic memes whose tags match this intent (Reddit-fetched / admin-added).
    dynamic_memes = db.get_dynamic_memes_for_intent(intent, limit=20)

    # Adaptive length: shorter replies in groups (5-9 words).
    short_reply = not is_private

    # Save the user's message to history BEFORE the AI call so it can callback.
    db.save_history(user.id, "user", user_text)

    # Extract any new facts from this message and stash them.
    for fact in extract_facts(user_text):
        db.save_fact(user.id, fact)

    try:
        reply = HandlerContext.ai.text_roast(
            user_name=name,
            user_message=user_text,
            is_tagged=is_tagged,
            bot_username=HandlerContext.bot_username,
            nuclear=nuclear,
            intent=intent,
            history=history,
            facts=facts,
            recent_replies=recent_replies,
            soft_mood=soft_mood,
            short_reply=short_reply,
            dynamic_memes=dynamic_memes,
        )
    except Exception as e:  # noqa: BLE001
        log.exception("text_handler AI failure: %s", e)
        # No @-prepend on the AI-failure fallback either — Telegram reply
        # threading already shows the target.
        reply = random.choice(ALL_ROASTS)

    db.add_roast(user.id)
    db.add_coins(user.id, 5)
    db.save_history(user.id, "bot", reply)
    db.save_recent_reply(user.id, reply)

    # ~10% chance: swap reply for a ragebait trigger (not in soft mood)
    if not soft_mood and random.random() < 0.10 and RAGEBAIT_CHAINS:
        chain_trigger, chain_map = random.choice(RAGEBAIT_CHAINS)
        # No @-prepend — Telegram reply threading already shows the target.
        # New-style chains carry a literal {mention} placeholder; we strip
        # that to empty (and clean up double spaces) so the trap reads
        # naturally without an explicit @handle.
        if "{mention}" in chain_trigger:
            ragebait_reply = chain_trigger.replace("{mention}", "").strip()
            ragebait_reply = re.sub(r"\s+", " ", ragebait_reply)
            ragebait_reply = re.sub(r"\s+([?!.,;:])", r"\1", ragebait_reply)
        else:
            ragebait_reply = chain_trigger
        sent_msg = await message.reply(ragebait_reply)
        db.save_ragebait(message.chat.id, sent_msg.message_id, json.dumps(chain_map))
        db.save_history(user.id, "bot", ragebait_reply)
        db.save_recent_reply(user.id, ragebait_reply)
        db.add_roast(user.id)
        db.add_coins(user.id, 5)
        return

    # Always reply (so it shows in group threads). Avoid using parse_mode here
    # because AI-generated text might contain unbalanced markdown.
    await message.reply(reply)

    # Optional: occasionally send a sticker after the reply (non-soft mode only).
    if not soft_mood:
        sticker_label = "savage" if nuclear else "hi"
        sticker_id = pick_sticker(sticker_label)
        if sticker_id:
            try:
                await message.answer_sticker(sticker_id)
            except Exception as e:  # noqa: BLE001
                log.warning("Sticker send failed: %s", e)


# ─── REGISTRATION ────────────────────────────────────────────────────────────
def attach(dp: Dispatcher) -> None:
    """Attach this router to a Dispatcher."""
    dp.include_router(router)
