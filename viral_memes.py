"""
=============================================================================
  viral_memes.py — Manual seed of viral Hindi/Hinglish meme dialogues.

  Each entry is a tuple: (dialogue, [context_tags]).

  MJ uses these in two ways:
   1. Triggered mode: when the user message intent matches one of the tags
      (e.g., user brags → bot picks a tag="brag" meme), bot has ~20% chance
      to drop a meme line as part of the reply.
   2. Spice palette: the prompt occasionally seeds the model with 5-6 meme
      dialogues so the AI itself can riff off them organically.

  Tags vocabulary (keep stable so trigger logic stays simple):
   - greeting          (hi/hello energy)
   - brag              (user thinks they're great)
   - delusion          (user is dreaming / unrealistic)
   - insult            (user insulted bot)
   - flirt             (user flirting / fishing)
   - compliment_fish   (user fishing for compliments)
   - sleep / boring
   - drama / accusation
   - threat / fight    (mock challenge)
   - scam / shady
   - poverty / broke
   - rich / showoff
   - cute              (cutesy energy)
   - savage / roast    (general savage drop)
   - disrespect        (don't underestimate me)
   - sad               (light-touch, NOT used in soft-mood)
   - office / work
   - exam / school
   - relationship / breakup
   - food
   - bollywood         (movie reference)
   - generic           (catch-all sprinkle)

  IMPORTANT:
   - Dialogues are KEPT IN ROMAN HINDI (Hinglish), NOT Devanagari.
   - No slurs, no caste/religion lines.
   - Approximate length 3-12 words each (meme-ish, not full sentences).
=============================================================================
"""

from __future__ import annotations

from typing import List, Tuple


# Curated seed of well-known Indian internet meme dialogues + tags.
# Sources: Bollywood, regional movies, viral reels, popular Twitter/X posts.
VIRAL_MEME_SEED: List[Tuple[str, List[str]]] = [
    # ─── Bollywood / Movie classics ─────────────────────────────────────────
    ("Kitne aadmi the?", ["question", "drama", "bollywood"]),
    ("Tera kya hoga Kaaliya?", ["threat", "drama", "bollywood"]),
    ("Mogambo khush hua", ["compliment_fish", "bollywood", "happy"]),
    ("Pushpa, jhukega nahi saala", ["disrespect", "bollywood", "savage"]),
    ("Maine pyaar kiya hai, chori nahi ki", ["flirt", "bollywood"]),
    ("Don ko pakadna mushkil hi nahi, namumkin hai", ["brag", "bollywood"]),
    ("Bade bade deshon mein aisi chhoti chhoti baatein hoti rehti hain", ["drama", "bollywood"]),
    ("Aaj khush toh bohot honge tum", ["drama", "bollywood", "savage"]),
    ("Mere paas maa hai", ["brag", "drama", "bollywood"]),
    ("Hum jahan khade ho jaate hain line wahin se shuru hoti hai", ["brag", "savage", "bollywood"]),
    ("Rishtey mein toh hum tumhare baap hote hain", ["disrespect", "savage", "bollywood"]),
    ("Aati kya khandala?", ["flirt", "bollywood"]),
    ("Picture abhi baaki hai mere dost", ["threat", "bollywood", "drama"]),
    ("Tareekh pe tareekh", ["frustration", "bollywood", "delay"]),
    ("Kameene", ["insult", "bollywood", "savage"]),

    # ─── 2010s+ viral reels / comedy ────────────────────────────────────────
    ("Sapne dekhna achhi baat hai, par jaag ke", ["brag", "delusion", "savage"]),
    ("Itni si baat", ["dismiss", "savage", "generic"]),
    ("Ghodi bana dunga", ["threat", "fight", "savage"]),
    ("Aukaat mein reh", ["insult", "disrespect", "savage"]),
    ("Aukaat dikha di", ["roast", "insult", "savage"]),
    ("Bachha samjha hai kya", ["disrespect", "savage"]),
    ("Tu kis khet ki mooli hai", ["disrespect", "savage", "insult"]),
    ("Rasode mein kaun tha", ["accusation", "drama", "savage"]),
    ("Yeh ladki haath se gayi", ["breakup", "drama", "savage"]),
    ("Mujhe aata hai, mujhe aata hai", ["brag", "savage"]),
    ("Omfoo dharrate kaat raha hai", ["sleep", "boring", "savage"]),
    ("Ladle meow meow", ["cute", "flirt", "compliment_fish"]),
    ("Babuji dheere chalna", ["scam", "shady", "savage"]),
    ("Ek number bhai", ["compliment", "agreement", "generic"]),
    ("Khatam tata bye bye", ["breakup", "dismiss", "savage"]),
    ("Galat baat hai", ["accusation", "drama", "generic"]),
    ("Bhag ja simran bhag", ["dismiss", "bollywood", "savage"]),
    ("Tum se na ho payega", ["disrespect", "savage", "insult"]),
    ("Yeh mera dil tumhe de chuka sanam", ["flirt", "drama", "bollywood"]),
    ("Sasti daru, mehngi yaadein", ["sad", "broke", "drama"]),

    # ─── Carryminati / popular YT references ────────────────────────────────
    ("Yalgaar ho", ["fight", "threat", "savage"]),
    ("Joh log na, joh log", ["accusation", "drama", "savage"]),
    ("Tu pagal hai bhai", ["insult", "savage"]),
    ("Beta tumse na ho payega", ["disrespect", "savage", "insult"]),
    ("Game khatam", ["dismiss", "savage", "threat"]),

    # ─── Indian household / aunty / uncle vibes ─────────────────────────────
    ("Sharam kar sharam", ["disrespect", "savage", "generic"]),
    ("Itna bada ho gaya, akal nahi aayi", ["disrespect", "savage", "school"]),
    ("Padhai likhai mein dhyaan de", ["school", "exam", "savage"]),
    ("Sharma ji ka beta dekho", ["brag", "comparison", "school"]),
    ("Roti bana le pehle", ["dismiss", "savage", "generic"]),
    ("Beta mai tujhse umar mein badi hu", ["disrespect", "savage", "generic"]),
    ("Chai pi le aaja", ["dismiss", "generic", "food"]),
    ("Khaana khaa ke ja", ["food", "generic", "caring"]),
    ("Sunte ho ji", ["drama", "relationship"]),
    ("Tera baap kaun hai", ["disrespect", "threat", "savage"]),

    # ─── Roadside Romeo / dating slang ──────────────────────────────────────
    ("Number de na", ["flirt", "compliment_fish"]),
    ("Aap ki age kya hai", ["flirt", "compliment_fish", "savage"]),
    ("Dil churaya tumne", ["flirt", "drama"]),
    ("Yeh kya scene hai", ["question", "generic"]),
    ("Tu mera, mai teri", ["flirt", "relationship"]),
    ("Pyaar hai mujhe tujhse", ["flirt", "drama"]),
    ("Tujhse na ho payega", ["disrespect", "savage"]),

    # ─── Drama / accusation memes ───────────────────────────────────────────
    ("Yeh sab tumhari planning thi", ["accusation", "drama"]),
    ("Mai tumhe maaf nahi karungi", ["drama", "breakup"]),
    ("Tumne mera dil toda", ["breakup", "drama"]),
    ("Aaj tum khush ho na", ["drama", "savage", "passive_aggressive"]),
    ("Mai chali jaungi", ["drama", "breakup"]),

    # ─── School / college memes ─────────────────────────────────────────────
    ("Exam ke 1 din pehle", ["exam", "school"]),
    ("Syllabus dekha hi nahi", ["exam", "school", "broke"]),
    ("Topper ke nakshe pe nakshe", ["school", "comparison"]),
    ("Backbench gang", ["school", "friendship"]),
    ("Pen de na yaar", ["school", "generic"]),
    ("Maths samajh nahi aata", ["school", "exam"]),
    ("Bunk maaro chalo", ["school", "fun"]),

    # ─── Office / work memes ────────────────────────────────────────────────
    ("Boss ne deadline de di", ["office", "stress"]),
    ("Monday ki feeling", ["office", "boring"]),
    ("Salary aate hi gaayab", ["broke", "office", "money"]),
    ("Work from home ka maza", ["office", "fun"]),
    ("Meeting could've been an email", ["office", "boring"]),
    ("Performance review aa raha hai", ["office", "stress"]),

    # ─── Money / broke memes ────────────────────────────────────────────────
    ("Account khali hai", ["broke", "money", "savage"]),
    ("EMI bhar de pehle", ["broke", "money"]),
    ("Sale aaye sale", ["money", "shopping"]),
    ("Bhai 100 udhaar de", ["broke", "money"]),
    ("Chai bhi nahi pee sakte", ["broke", "money"]),
    ("Tera bank balance dekha hai?", ["broke", "savage", "money"]),

    # ─── Twitter / X viral phrases ──────────────────────────────────────────
    ("Banta nahi hai bhai", ["dismiss", "savage", "generic"]),
    ("Yeh kya kar diya bhai", ["question", "drama", "savage"]),
    ("Cringe attack aa gaya", ["cringe", "savage"]),
    ("Bhai itna soch mat", ["generic", "philosophical"]),
    ("Vibe check fail", ["savage", "insult", "generic"]),
    ("Iss baar toh hadd ho gayi", ["drama", "savage"]),
    ("Game over bhai", ["dismiss", "savage", "threat"]),
    ("Maza aa gaya", ["compliment", "happy", "generic"]),
    ("Side characters bhi hum hi", ["self_deprecation", "sad", "savage"]),
    ("Mai toh thak gaya", ["sad", "tired", "broke"]),

    # ─── K-drama / anime / Korean wave influence ────────────────────────────
    ("Saranghae bolne lagi tu", ["flirt", "savage", "kdrama"]),
    ("Plot twist aa raha hai", ["drama", "anticipation"]),
    ("Side hero ban gaya tu", ["disrespect", "savage", "bollywood"]),

    # ─── Friendship / dosti ─────────────────────────────────────────────────
    ("Best friend mat bol mujhe", ["friendship", "drama"]),
    ("Tu mera bhai hai", ["friendship", "compliment"]),
    ("Yaari mein sab maaf", ["friendship", "generic"]),
    ("Dost ki shaadi mein", ["friendship", "wedding"]),
    ("Group photo le lo", ["friendship", "generic"]),

    # ─── Sleep / lazy memes ─────────────────────────────────────────────────
    ("Neend aa rahi hai", ["sleep", "boring"]),
    ("So ja, school hai kal", ["sleep", "school"]),
    ("Dharrate maar raha hai", ["sleep", "boring", "savage"]),
    ("Late night thoughts", ["sleep", "philosophical"]),
    ("Bistar se uth nahi pa raha", ["sleep", "boring", "broke"]),

    # ─── Food memes ─────────────────────────────────────────────────────────
    ("Maggi banao", ["food", "generic"]),
    ("Biryani party", ["food", "fun"]),
    ("Khaane mein kya hai aaj", ["food", "question"]),
    ("Pani-puri ke liye jaan jaye", ["food", "fun"]),
    ("Diet kal se", ["food", "delusion"]),

    # ─── More viral standalones ─────────────────────────────────────────────
    ("Bhasad mat macha", ["dismiss", "savage", "generic"]),
    ("Pakaa mat", ["boring", "dismiss", "savage"]),
    ("Tu chal hatt", ["dismiss", "savage"]),
    ("Tera dimag kaam karta hai?", ["insult", "savage"]),
    ("Tu hai kaun bey", ["disrespect", "savage", "threat"]),
    ("Jhol nahi karne ka", ["scam", "shady", "warning"]),
    ("Ulta seedha mat bol", ["dismiss", "savage"]),
    ("Iski toh aukaat hi nahi", ["disrespect", "savage", "insult"]),
    ("Kaand kar diya tune", ["accusation", "drama", "savage"]),
    ("Setting ho gayi", ["scam", "shady", "compliment"]),
    ("Bhai number do tujhe", ["disrespect", "savage", "insult"]),
    ("Tu na rehne de", ["dismiss", "savage"]),
    ("Tera baap aaya", ["disrespect", "savage", "threat"]),
    ("Mast scene hai", ["compliment", "generic", "fun"]),
    ("Mauj hai mauj", ["fun", "generic"]),
    ("Garmi nikal di", ["roast", "savage", "fight"]),
    ("Beizzati ka tehelka", ["roast", "savage", "insult"]),
    ("Itna tight nahi rakh", ["dismiss", "savage", "generic"]),
    ("Chumma dene aaye ho", ["dismiss", "savage", "flirt"]),
    ("Pakka hai bhai", ["agreement", "compliment"]),
    ("Setting karta hai", ["scam", "shady"]),
    ("Tu apni baat kar", ["dismiss", "savage"]),

    # ─── Newer viral ones (2023-2024) ──────────────────────────────────────
    ("Lemme buzz lemme buzz", ["fun", "generic", "compliment"]),
    ("Buddy tu ab bata", ["question", "savage"]),
    ("Are bhai rsko paas naa", ["dismiss", "generic"]),
    ("Tum gaye kaam se", ["threat", "savage"]),
    ("Boom shankar", ["compliment", "generic", "fun"]),
    ("Chappal khaayega kya", ["threat", "fight", "savage"]),
    ("Goli maaro bhejwa mein", ["dismiss", "savage", "threat"]),
    ("Tera baap pucchne wala hai", ["disrespect", "savage"]),
    ("Tujhe samajh nahi aayega", ["disrespect", "savage", "dismiss"]),
    ("2 minute mein samjha dunga", ["threat", "savage", "fight"]),
    ("Drama queen aa gayi", ["drama", "savage", "insult"]),
    ("Aukat ke andar reh", ["disrespect", "savage", "insult"]),
    ("Tujhe khel khelni hai", ["question", "challenge", "savage"]),
    ("Tu hai kaun guru", ["disrespect", "savage"]),
    ("Bahot chalaak banta hai", ["accusation", "savage"]),
    ("Set le bhai", ["dismiss", "compliment", "generic"]),
    ("Aag laga di", ["compliment", "savage", "fun"]),
    ("Aata-jaata kuch nahi hai", ["disrespect", "savage", "insult"]),
    ("Ekdum number 1", ["compliment", "fun"]),
    ("Yeh sab nautanki hai", ["drama", "savage", "accusation"]),

    # ─── Politics / news satire (kept light) ────────────────────────────────
    ("Ye baatein wo karte hain", ["accusation", "savage"]),
    ("Andolan jeevi", ["accusation", "savage", "generic"]),

    # ─── Random catch-all sprinkles ─────────────────────────────────────────
    ("Maja aa gaya", ["compliment", "fun"]),
    ("Zyada hi ho gaya", ["dismiss", "savage", "drama"]),
    ("Itna bhi mat soch", ["philosophical", "generic"]),
    ("Tension mat le", ["caring", "generic"]),
    ("Light le bhai", ["caring", "generic", "dismiss"]),
    ("Kismet hai bhai", ["philosophical", "sad"]),
    ("Bandobast ho gaya", ["compliment", "agreement"]),
    ("Aafat mol li tune", ["accusation", "savage", "threat"]),
    ("Itna bhi over mat ho", ["dismiss", "savage"]),
    ("Tum kis level pe ho bhai", ["disrespect", "savage", "question"]),
]


# Flat list of just the dialogues (for spice palette / random sprinkle).
ALL_VIRAL_MEMES: List[str] = [m[0] for m in VIRAL_MEME_SEED]


# Build a tag → dialogues index for fast lookup.
def _build_tag_index() -> dict[str, List[str]]:
    idx: dict[str, List[str]] = {}
    for line, tags in VIRAL_MEME_SEED:
        for tag in tags:
            idx.setdefault(tag, []).append(line)
    return idx


MEME_TAG_INDEX: dict[str, List[str]] = _build_tag_index()


# How often to inject a meme line in fallback / prompt (tuneable at runtime).
# 0.0 = never, 1.0 = always. Default ~18% — present but not overwhelming.
MEME_FLAVOR_RATE: float = 0.18


def get_memes_for_intent(intent: str) -> List[str]:
    """Return all meme dialogues whose tags match the given intent label.

    Mapping intent → meme tags (intent labels come from intent.py):
      greeting           → greeting, generic, fun
      brag               → brag, delusion
      insult             → insult, savage, disrespect
      question           → question, generic
      compliment_fish    → compliment_fish, flirt, cute
      flirt              → flirt, cute
      sad                → []  (skip — soft mode)
      default            → generic, fun, savage (small bucket)
    """
    intent_to_tags = {
        "greeting": ["greeting", "generic", "fun"],
        "brag": ["brag", "delusion"],
        "insult": ["insult", "savage", "disrespect"],
        "question": ["question", "generic"],
        "compliment_fish": ["compliment_fish", "flirt", "cute"],
        "flirt": ["flirt", "cute"],
        "sad": [],   # never roast a sad person
        "default": ["generic", "fun", "savage"],
    }
    tags = intent_to_tags.get(intent, ["generic"])
    out: List[str] = []
    seen: set[str] = set()
    for tag in tags:
        for line in MEME_TAG_INDEX.get(tag, []):
            if line not in seen:
                seen.add(line)
                out.append(line)
    return out
