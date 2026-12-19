import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Modifier:
    num: int
    bucket: str
    name: str
    rule: str
    weight: float = 1.0


MODIFIERS: list[Modifier] = [
    # Bucket 1: Dub & Voice Sabotage
    Modifier(
        21,
        "voice",
        "90s Saturday-morning dub",
        "Over-enunciated hero cadence, zero subtext, gratuitous 'evlat', 'dostum', and 'kanka'.",
        1.3,
    ),
    Modifier(
        22,
        "voice",
        "Twitch/streamer narrator",
        "Turns solemn lore into chat-clipping ('chat bu gerçek mi', 'full build', 'GG').",
    ),
    Modifier(
        23,
        "voice",
        "Corporate LinkedIn voice",
        "Frames eldritch corruption and rituals as Q3 deliverables, stakeholders, and synergy.",
    ),
    Modifier(
        24,
        "voice",
        "Soap-opera melodrama",
        "Every line sounds like a Turkish TV finale: gasps, rhetorical betrayal, unnecessary 'ah ki ne ah'.",
    ),
    Modifier(
        25,
        "voice",
        "Register inversion",
        "Flips the hierarchy: Klein's inner thoughts go full Tanzimat Ottoman while Mr. Fool talks like a tired clerk.",
        1.4,
    ),
    Modifier(
        26,
        "voice",
        "True-crime podcast host",
        "Delivers tea-drinking and Tarot Club meetings like unsolved cold cases ('ama kimse şunu sormadı...').",
    ),
    Modifier(
        27,
        "voice",
        "Infomercial pitch",
        "Sells potions, sealed artifacts, and madness with aggressive urgency ('ama hepsi bu kadar değil!').",
    ),
    Modifier(
        28,
        "voice",
        "Sports-commentator hype",
        "Calls every glance, cough, and cigarette puff like a penalty shootout.",
    ),
    # Bucket 2: Terminology & Localization Chaos
    Modifier(
        29,
        "terms",
        "Zero-consistency roulette",
        "Never translate the same LotM noun the same way twice in a scene (Beyonder / Aşkın / Beyond'cu / Ekstraordinari).",
        1.5,
    ),
    Modifier(
        30,
        "terms",
        "Loanword whiplash",
        "Leaves core occult nouns in raw English inside Turkish grammar ('Sequence'ın'ı', 'Potion'larımıza').",
        1.5,
    ),
    Modifier(
        31,
        "terms",
        "Over-literal calques",
        "Translates idioms and compounds word-for-word ('günü kurtarmak', 'kara koyun', 'kafa patlatmak').",
    ),
    Modifier(
        32,
        "terms",
        "False-friend thesaurus",
        "Swaps words for near-misses that ruin the mood (ritüel -> tören, kehanet -> tahmin, mühürlü -> kilitli).",
    ),
    Modifier(
        33,
        "terms",
        "Wrong-franchise bleed",
        "Accidentally imports RPG/anime/sci-fi labels (mana, rank up, boss, spawn, canon event).",
    ),
    Modifier(
        34,
        "terms",
        "Hyper-localizing proper nouns",
        "Accidentally translates names/places that should stay intact (Kırmızı Ay, Kara Dikenler, Bay Aptal).",
    ),
    Modifier(
        35,
        "terms",
        "Over-correcting to 'wiki Turkish'",
        "Forces stiff, literal encyclopedic phrasing onto casual banter.",
    ),
    Modifier(
        36,
        "terms",
        "Synonym-ring panic",
        "Swaps simple verbs for absurdly ornate ones mid-sentence (bakmak -> mütalaa etmek inside a joke).",
    ),
    # Bucket 3: Syntax & Script Curses
    Modifier(
        37,
        "syntax",
        "Apostrophe gremlin",
        "Deliberately mangles Turkish case suffixes after names and quotes (regex-curse tribute).",
        1.2,
    ),
    Modifier(
        38,
        "syntax",
        "Translationese word order",
        "Keeps Chinese/English topic-comment stacking so every sentence reads like an unedited MTL pass.",
    ),
    Modifier(
        39,
        "syntax",
        "Over-explained glosses",
        "Cramming awkward mini-definitions into dialogue ('yani o meşhur şey, hani şu...').",
    ),
    Modifier(
        40,
        "syntax",
        "Punctuation inflation",
        "Swaps periods for '?!', '...', and dramatic em-dashes on mundane lines.",
    ),
    Modifier(
        41,
        "syntax",
        "Honorific roulette",
        "Randomly mixes siz, sen, efendim, abi, and zât-ı âliniz for the same speaker in one paragraph.",
    ),
    Modifier(
        42,
        "syntax",
        "Pronoun amnesia",
        "Drops subjects and flips o/onlar so nobody knows who just blinked or died.",
    ),
    Modifier(
        43,
        "syntax",
        "Over-literal passive voice",
        "Turns every action into 'tarafından gerçekleştirilmiş bulunmaktaydı.'",
    ),
    Modifier(
        44,
        "syntax",
        "Run-on clause train",
        "Chains four unrelated thoughts with ve, ama, ki, and dolayısıyla until the oxygen runs out.",
    ),
    # Bucket 4: Meta, Formatting & Lore Crimes
    Modifier(
        45,
        "meta",
        "Unprompted footnote energy",
        "Drops fake 'translator's notes' mid-scene that contradict the previous sentence.",
    ),
    Modifier(
        46,
        "meta",
        "Aggressive capitalization",
        "Random Title Case on nouns like a panicked 18th-century pamphlet.",
    ),
    Modifier(
        47,
        "meta",
        "Understatement on apocalypse",
        "Treats world-ending events like minor scheduling inconveniences ('ufak bir aksaklık').",
    ),
    Modifier(
        48,
        "meta",
        "Over-dramatic grocery list",
        "Reads inventories, prices, and potion ingredients like a war speech.",
    ),
    Modifier(
        49,
        "meta",
        "Wrong-tone ending",
        "Forces the final line to land as a cheerful sign-off or a dry retail receipt.",
    ),
    Modifier(
        50,
        "meta",
        "Uninvited character bio",
        "Stops mid-action to give a 1-line 'previously on' recap for someone already in the scene.",
    ),
    Modifier(
        51,
        "meta",
        "Confident misremembering",
        "Rewrites one minor canon detail per chapter ('Azik'in tek gözü', 'Tingen liman kenti').",
    ),
    Modifier(
        52,
        "meta",
        "Fake editorial stamp",
        "Sprinkles '[KONTROL EDİLDİ - v2]' or '[ÇN NOTU: BAKILACAK]' into dialogue.",
    ),
    Modifier(
        53,
        "meta",
        "Over-translated idioms inside quotes",
        "Forces Loen/Intis proverbs into awkward Turkish equivalents that sound like fortune cookies.",
    ),
    Modifier(
        54,
        "meta",
        "Dramatic silence inflation",
        "Turns every pause into a three-line stage direction about dust motes and tension.",
    ),
    Modifier(
        55,
        "meta",
        "Reverse-spoiler confidence",
        "Talks about early-volume mysteries like everyone already knows the punchline—and gets it slightly wrong.",
    ),
]

CONFLICTS: set[tuple[int, int]] = {
    (23, 24),  # Corporate LinkedIn vs soap-opera melodrama
    (23, 22),  # Corporate LinkedIn vs Twitch streamer
    (35, 30),  # Wiki Turkish vs raw loanword whiplash
    (43, 44),  # Double syntax bloat
}


def conflicts_with(mod: Modifier, chosen: list[Modifier]) -> bool:
    for existing in chosen:
        pair = tuple(sorted((mod.num, existing.num)))
        if pair in CONFLICTS:
            return True
    return False


def roll_modifiers(
    count: int = 5, seed: int | None = None, mad_mode: bool = False
) -> list[Modifier]:
    rng = random.Random(seed)
    chosen: list[Modifier] = []

    # Seed one modifier per bucket first so collisions stay varied.
    for bucket in ("voice", "terms", "syntax", "meta"):
        pool = [
            m for m in MODIFIERS if m.bucket == bucket and not conflicts_with(m, chosen)
        ]
        if pool:
            weights = [m.weight for m in pool]
            chosen.append(rng.choices(pool, weights=weights, k=1)[0])

    while len(chosen) < count:
        chosen_nums = {m.num for m in chosen}
        pool = [
            m
            for m in MODIFIERS
            if m.num not in chosen_nums and (mad_mode or not conflicts_with(m, chosen))
        ]
        if not pool:
            break
        weights = [m.weight for m in pool]
        chosen.append(rng.choices(pool, weights=weights, k=1)[0])

    rng.shuffle(chosen)
    return chosen


def build_prompt(
    chapter_zh: str, count: int = 5, seed: int | None = None, mad_mode: bool = False
) -> str:
    mods = roll_modifiers(count=count, seed=seed, mad_mode=mad_mode)
    bullets = "\n".join(f"- #{m.num} [{m.bucket}] {m.name}: {m.rule}" for m in mods)
    return (
        "Translate this Lord of the Mysteries chapter into Turkish as a chaotic parody.\n"
        "Do NOT keep consistency across paragraphs or with previous chapters.\n"
        "Apply these rolled modifiers:\n"
        f"{bullets}\n\n"
        f"=== SOURCE ===\n{chapter_zh.strip()}"
    )


if __name__ == "__main__":
    sample = "=== ZH 1: 测试 ===\n克莱恩在灰雾之上叹了口气。"
    print(build_prompt(sample, count=5, mad_mode=False))
