# 💅 MJ — Hinglish Savage Queen Bot 🔥

PhD-in-roasting Telegram bot. **MJ** is a female savage queen — uska kaam hai
har wo banda jo use tag kare, uski aukaat zameen pe le aana. Hinglish
(Hindi + English mix, Roman script) replies, powered by Groq's LLaMA + a
local **3,750+ entry** Hinglish roast database.

> Ye repo `savage-bot-hinglish-fixed` ka **fixed + buffed** version hai —
> bugs gaye, persona zyada human + aggressive ho gayi, `/roast` ab user ke
> chats scan karke personal nuclear roast deti hai, aur 180+ extra toxic
> lines + 30+ naye sigma ragebait chains daale gaye hain.
>
> ✨ **Latest update (May 2026):**
> - **Sirf `/roast` pe `@username` aata hai.** Normal chats mein bot ab
>   Telegram ke native reply UI pe rely karta hai — wahin already dikha
>   deta hai kis ko reply hai. Group chat clean ho gaya, double-tagging
>   gone.
> - **`.env` system removed → `config.py`.** Sab settings ek hi Python
>   file mein. `cp config.example.py config.py` aur edit kar — bas.
>   Koi `dotenv`, koi env var, kuch nahi.

---

## What's New (vs the previous build)

### Bug Fixes
- **`/roast` no longer crashes**: `db.get_conversation_history` → `db.get_history`.
  Old build crashed on every `/roast` invocation because of a missing function.
- **AI never repeats the same line twice in one reply**: added
  internal-sentence dedupe in `ai_engine._postprocess`. Catches:
  - Sentence echoes (`"Tu bekar hai. Tu bekar hai 💀"` → `"Tu bekar hai 💀"`).
  - Whole-half mirror outputs (`"X X"` → `"X"`).
  - Word-bigram tail repeats (`"A B C A B C"` → `"A B C"`).
- **Sampling tightened**: `frequency_penalty` raised from `0.7` → `1.0` and
  `presence_penalty` from `0.5` → `0.7` so the model is far less likely to
  echo itself in the first place.

### Persona Upgrades (more human, more aggressive)
- New explicit "AGGRESSIVE TONE" rule + "ek hi line do baar mat likh" rule
  in the absolute system prompt.
- Persona description rewritten from "savage queen" → "real desi ladki, gussa
  with attitude, polite NAHI, direct vaar karti hai".
- `INTENT_INSULT` prompt now explicitly tells MJ to read the burn-book + chat
  history first and build a personal callback. References the user's own
  flavor lines (kutta-bhi-hagta, kash-us-raat-baap, is-gwar-ko) as tone
  exemplars (style-only, never verbatim).
- `_format_history` now describes itself as "ROAST AMMO" so the LLM treats
  past messages as ammunition rather than context.

### `/roast` got nuked
- Now reads target's last 24 chat-history rows + full burn-book + recent
  bot replies and builds a personalized prompt from them.
- **If you `/roast` MJ herself** (reply to her message with `/roast`, OR
  type something like `/roast mj` / `/roast @<botname>`), she **does NOT
  roast herself** — she roasts YOU back, EXTRA-NUCLEAR, using your chat
  memory. Queen apne aap ko roast nahi karti.
- Result is also written back to history + recent_replies so anti-repeat
  catches future repetition for the same target.

### 180+ extra toxic Hinglish lines
- New file `mj_user_style_toxic.py` (`MJ_USER_STYLE_TOXIC`) with **189**
  fresh lines in the exact flavor requested:
  - Kutta / suar / bandar dismissals
  - "Kash us raat tere baap ne condom use kiya hota" family-stinger banter
  - "Is gwar ko kya hi roast karu" dismissive flexes
  - Direct "tu woh banda hai jisko ..." takedowns
  - Chat-history shaming ("tere chats forensic level pe boring", etc.)
  - Sigma / NPC / mirror / IQ / dating / career / aukaat themes
  - Meta "AI ne mana kar diya" wallops
- Auto-merged (deduped) into `MJ_NUCLEAR_ROASTS` and `ALL_MJ_DEEP` at
  module load so `/roast`, nuclear-mode replies, and the DB-fallback all
  draw from them automatically. Smoke test (`_smoketest.py`) passes
  with zero duplicates.

### 30+ new sigma ragebait chains
- New chains in `EXTRA_RAGEBAIT_CHAINS`, e.g.:
  - **`Sune tere baap ko pata kya? 😏`**
    - user replies *"kya"* → `Ki tu hijda hai 🤣`
    - user replies *"pata hai"* → `Pata hai fir bhi tujhe ghar mein kaise rehne dete hain 😒`
  - **`Sune chhod diya — sahi kara hai 🤷`**
    - user replies *"kon"* → `Teri bandi, aur kon? 😏`
- Each chain has a `default` punch as a fallback if the user's reply doesn't
  match any keyword. Trigger lines are sent as **Telegram replies**, so
  the chat client already shows whose message MJ is baiting — no inline
  `@handle` is added. (Internally chains may carry a `{mention}` token
  for backward compatibility; it's stripped to empty at send time.)

### Memory — already strong, now wired everywhere
- `conversation_history` (last 12 turns/user) and `user_facts` (the
  "burn book") are pulled into BOTH the normal `text_handler` and `/roast`.
- `/roast` against another user also writes the resulting roast to that
  target's recent_replies + history so anti-repeat catches future calls.

---

## Features (full list)

- **Savage Hinglish replies** in 8–15 words (max 20). Sub-second latency.
- **Group mode**: replies only when @-tagged or replied to. Shorter snappy replies (5–9 words).
- **Private chat**: replies to every message.
- **Anti-repeat**: per-user fuzzy match against last 8 replies + retry loop.
- **Internal-line dedupe**: AI cannot echo the same line twice in one reply.
- **Sigma personality**: ultra-toxic roast style — personal attacks, savage comebacks, street-smart desi humor.
- **Ragebait trap system** 🪤: ~10% of replies are "bait" messages that trick users into replying, then MJ delivers the punchline. **38 chains now**.
- **`/roast` with chat-memory scan**: personalized nuclear-level roast.
- **Self-defense flip**: `/roast` against MJ → user gets EXTRA-nuclear roasted instead.
- **Annoyance memory**: per-user score → NUCLEAR mode after threshold.
- **Conversation memory**: last 12 turns per user stored in SQLite.
- **Burn book** 📓: auto-extracts facts you reveal and uses them later.
- **Intent routing**: greeting / brag / insult / question / compliment-fishing / flirt / sad / default.
- **Tone variants**: flirty-mean, maternal-scolding, corporate-polite-savage, bratty-queen.
- **Mood-aware soft mode**: genuinely sad messages get gentle replies + helpline info. Auto-reverts after 30 min.
- **Multi-key Groq rotation**: hit 429 on one key → auto-rotate.
- **Bhojpuri flavour** 🌾: ~15% chance of village-elder Bhojpuri stingers.
- **Viral meme system** 🎬: 163-line curated seed + optional Reddit harvester.
- **Photo + Voice roasting**: send a photo or voice note, MJ roasts that too.
- **3,750+ unique roast entries** across the DBs (3,452 original + 189 user-style toxic + 150 sigma toxic, all deduped).

---

## Quick Setup

### 1. Clone

```bash
git clone https://github.com/oldplan/mj-ai-bot.git
cd mj-ai-bot
```

### 2. Install deps

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure `config.py`

Copy the example, then open `config.py` in any text editor and fill it in.
**No `.env`, no environment variables, no extra steps** — sab kuch ek hi
Python file mein hai.

```bash
cp config.example.py config.py
nano config.py    # or: code config.py / vim config.py
```

Minimum two values you MUST set:

```python
# ─── REQUIRED ──────────────────────────────────────────────────────────────
TELEGRAM_BOT_TOKEN = "123456:ABC-DEF-your-bot-token-from-botfather"

GROQ_API_KEYS = [
    "gsk_aaa...",   # multi-key rotation: rate-limit hone par auto fallback
    "gsk_bbb...",
    "gsk_ccc...",
]
```

Full settings reference:

| Field | Required | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | **Yes** | From [@BotFather](https://t.me/BotFather) |
| `GROQ_API_KEYS` | **Yes** | List of Groq API keys ([get here](https://console.groq.com/keys)) |
| `ADMIN_IDS` | No | List of Telegram user IDs that can run admin commands |
| `STICKERS` | No | Dict mapping `"hi"` / `"lmao"` / `"savage"` / `"vip"` → sticker file_id |
| `STICKER_RATE` | No | Sticker send probability (default `0.05`) |
| `ENABLE_SELF_EVAL` | No | LLM self-eval pass (default `False`) |
| `MEME_FETCH_ENABLED` | No | Daily Reddit meme harvester (default `False`) |
| `MEME_FETCH_INTERVAL_SEC` | No | Meme fetch interval (default `86400` = 24h) |
| `DB_PATH` | No | SQLite path override (default `"savage_queen.db"`) |

> `config.py` is in `.gitignore` so your real tokens never land on GitHub.
> Only `config.example.py` (the template) is checked in.

### 4. Disable group privacy (so MJ can read tagged messages)

In **@BotFather** → `/mybots` → select your bot → **Bot Settings** → **Group Privacy** → **Disable**.

### 5. Run

```bash
python3 bot.py
```

You should see:

```
MJ ready as @<your-bot> with 1 Groq key(s) — start roasting 🔥💅
```

### 6. (Optional) Run as a systemd service

```ini
# /etc/systemd/system/mj-bot.service
[Unit]
Description=MJ Savage Queen Telegram Bot
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/mj-ai-bot
ExecStart=/home/ubuntu/mj-ai-bot/.venv/bin/python bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now mj-bot
sudo journalctl -u mj-bot -f
```

---

## Commands

### User commands

| Command | Description |
|---|---|
| `/start` / `/help` | Welcome + command list |
| `/roast` | Aaja, mujhse roast khaa. Reply karke kisi pe — uske chats + burn-book scan ho jaate hain, personalized nuclear roast milta hai. **MJ ke khilaf use karega → MJ tujhe wapas extra-roast karegi**. |
| `/shayari` | Random savage Hinglish shayari |
| `/dare` | Get a dare from MJ |
| `/profile` | View your stats: rank, coins, roasts received |
| `/shop` | View items you can buy with coins |
| `/buy <item>` | `vip` (500🪙), `silence` (300🪙), `pet` (200🪙), `wipe` (100🪙) |
| `/beg` | Beg for coins (every 12h) |
| `/gamble <amount>` | Gamble coins (40% win) |
| `/marry` | Reply to someone → toxic shaadi |
| `/divorce` | Steal half your spouse's coins |
| `/like` | Reply to MJ's message → upvote (+1 🪙) |
| `/dislike` | Reply to MJ's message → downvote |
| `/cooloff` | Reset annoyance / nuclear mode |
| `/forgetme` | Wipe ALL data MJ has on you (privacy opt-out) |

### Admin commands (only for `MJ_ADMIN_IDS`)

| Command | Description |
|---|---|
| `/addmeme <dialogue> \| <tag1,tag2,...>` | Add a viral meme dialogue (e.g. `/addmeme jhol nahi karne ka \| scam,shady`) |
| `/listmemes` | List recent dynamic memes |
| `/delmeme <id>` | Delete by ID |
| `/fetchmemes` | Trigger immediate Reddit harvest |

---

## Usage guide

### Group chat
1. Add MJ to the group.
2. Make her admin (optional, but reduces deletion of her replies).
3. Disable group privacy in BotFather (see step 4 above).
4. Tag her: `@<botname> kya bol raha hai?` → MJ replies snappy roast.
5. Reply to her message → MJ replies again (with chain memory).

### Private chat
- Just message her — every message gets a reply.

### `/roast` flow
- **Reply to a user** + send `/roast` → MJ scans their last 24 messages +
  burn-book facts + recent replies and builds a *personal* nuclear roast.
- **Reply to MJ's own message** + `/roast` (or send `/roast mj`) → MJ flips
  it back: she roasts the sender even harder, using THEIR memory.

### Ragebait flow
- ~10% of replies are bait messages like *"Sune tere baap ko pata kya? 😏"*
  (sent as a Telegram reply, so the target is shown by the client itself).
- If the user replies (e.g. *"kya"*), MJ delivers the punchline:
  *"Ki tu hijda hai 🤣"*.
- Each bait has multiple keyword punchlines + a `default` fallback.

### Annoyance + nuclear mode
- Spam, ALL CAPS, repeats, or trigger words bump your `annoy_score`.
- At threshold (5), MJ flips to **NUCLEAR**: harsher tone, larger token
  budget, deep-savage pool. `/cooloff` resets you.

### Soft mode
- Genuine sadness keywords (depression, grief, suicidal thoughts) trigger
  **soft mode** for that user — MJ drops the savage and replies gently
  with helpline info (iCall, Vandrevala, AASRA). Auto-reverts after 30 min
  or via `/cooloff`.

### Privacy
- `/forgetme` deletes everything MJ remembers about you (facts, history,
  recent replies). She'll start from scratch.

---

## Multi-Key Groq Rotation

In `config.py`:

```python
GROQ_API_KEYS = [
    "gsk_key1...",
    "gsk_key2...",
    "gsk_key3...",
]
```

When one key hits 429, MJ rotates to the next. If all keys are exhausted,
she falls back to the local 3,750+ line Hinglish roast database (also
anti-repeat filtered).

---

## File Layout

```
├── bot.py                    # Entry point.
├── handlers.py               # Telegram message/command handlers (incl. self-defense /roast flip).
├── ai_engine.py              # Groq wrapper: multi-key, anti-repeat, INTERNAL-line dedupe, fuzzy match.
├── prompts.py                # Persona prompts: now more aggressive + anti-repeat rules.
├── intent.py                 # Rule-based intent classifier + fact extractor.
├── database.py               # SQLite: users, history, facts, mood, votes, memes, ragebait.
├── hinglish_db.py            # 1,393 curated Hinglish roasts + 448 gaalis.
├── mj_deep_savage.py         # 2,059 deep-savage replies + 50 Bhojpuri lines + 6 base ragebait chains. Auto-merges with mj_user_style_toxic.
├── mj_user_style_toxic.py    # NEW: 189 user-style toxic lines + 32 sigma ragebait chains.
├── viral_memes.py            # 163-line curated viral meme seed + intent→tag index.
├── meme_fetcher.py           # Optional daily Reddit harvester.
├── stickers.py               # Optional config-driven sticker hooks.
├── _smoketest.py             # Smoke tests (all passing — incl. zero duplicates check).
├── config.example.py         # Template — copy to config.py and edit.
├── config.py                 # Your local settings (gitignored).
├── requirements.txt
└── .gitignore
```

---

## How it works (bird's-eye)

1. User sends a message → intent classified.
2. Ragebait check → if user replied to a trap message, deliver punchline.
3. Annoyance score checked → maybe NUCLEAR mode.
4. Mood detection → maybe SOFT mode.
5. **AI engine** builds a prompt with: persona + intent + tone variant +
   chat history + burn-book facts + meme palette + Bhojpuri spice.
6. **Anti-repeat (cross-message)**: fuzzy word-overlap match vs recent
   replies for this user, retry up to 2x.
7. **Anti-repeat (in-message)**: `_dedupe_internal` strips any sentence
   the model echoed twice within one reply.
8. **Hinglish enforcement**: pure English replies → DB fallback.
9. Postprocess: strip artifacts, cap words, add emoji. **`@username` is
   only prepended on `/roast`** — normal replies use Telegram's native
   reply threading instead of inline mentions.
10. ~10% chance: send a ragebait trigger instead of normal reply.
11. **`/roast`**: load target's history + burn book → nuclear personal roast
    (or self-defense flip if used against MJ). Always tags `@target`.
12. **Fallback**: if all AI keys fail → pick from 3,750+ local lines (also
    anti-repeat filtered).

---

## Running tests

```bash
python3 _smoketest.py
```

Should end with `✅All MJ smoke tests passed.`

---

## Boundaries

The persona is allowed to be harsh, dismissive, and use family-stinger desi
banter (`"teri maa hu mai bol"` / `"ja tere baap se pooch ke aa"`). It is
NOT allowed to:
- Use caste / religion / sexuality slurs.
- Issue physical threats or violence.
- Engage in sexual content involving minors or anything age-related.

These guardrails are enforced in the system prompt at multiple layers
(rule #11 in the absolute rules + nuclear booster).

---

## License

Entertainment / personal use only. Use responsibly. Don't deploy this in
groups where the participants have not consented.
