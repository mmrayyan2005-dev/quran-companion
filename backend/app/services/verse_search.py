"""
Topic / question search over the English translation.

Why this exists: the old "Ask" search stripped stopwords, chopped words to a
crude prefix, and counted how many keywords a verse contained. That gave poor
rankings because it ignored how rare a word is, how long the verse is, and
whether the verse covers *everything* the person asked about.

This module is a small, classic information-retrieval engine with no AI
service and no heavy dependency:

1. Real stemming (snowball) instead of cutting letters off.
2. BM25 ranking: rare words count more than common ones, and short, focused
   verses are not drowned out by long ones.
3. Concept expansion: "I feel anxious" also searches for grieve / fear not /
   comfort / relief, because verses rarely use the word the person typed.
4. A coverage boost for verses that contain all of the typed topic words.
5. Light pseudo-relevance feedback: terms that are frequent in the best hits
   are added at a low weight to pull in closely related verses.

Pure Python, no DB, no FastAPI: unit-tested in tests/test_verse_search.py.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

import snowballstemmer

_stemmer = snowballstemmer.stemmer("english")
_WORD_RE = re.compile(r"[a-z]+(?:'[a-z]+)?")

# Words that carry no topic. Includes question phrasing ("what does the quran
# say about ...") and words that appear in thousands of verses.
STOPWORDS = frozenset(
    """
    a about above after again all also am an and any are as at be because been before being but by can could
    did do does doing for from had has have having he her here him his how i if in into is it its just me
    more most my no nor of on or our out over own say says said she should so some such than that the their
    them then there these they this those to too under until up us very was we were what when where which
    while who whom why will with would you your yours quran qur'an quranic koran allah verse verses ayah
    ayat ayahs islam islamic muslim muslims tell show give find want need like please explain mention
    mentioned regarding concerning related way ways thing things get got make makes made much many
    feel feels feeling feelings felt treat treats treated treatment deal deals dealing happen happens
    happened happening people importance important allow allowed really actually
    """.split()
)

# Words that name the disconnected letters opening some surahs (Alif, Lam, Meem ...).
# They are not topic words: a person searching "sad" is not looking for the letter Sad.
LETTER_WORDS = frozenset(
    """alif lam meem mim sad kaf ha ya ayn ta sin seen qaf nun ra dad ghayn jeem hamza
    ta ha ya seen ain""".split()
)

# Each entry: words a person might TYPE  ->  words the translation might USE.
# Typed words are matched after stemming. Edit freely; add a new line to teach
# the search a new topic. Keep related words specific to the topic.
CONCEPTS: list[tuple[list[str], list[str]]] = [
    (["patience", "patient", "sabr", "perseverance", "persevere", "steadfast"],
     ["patient", "patience", "steadfast", "persevere", "endure", "constant", "persevering", "bear"]),
    (["hardship", "difficulty", "difficult", "struggle", "struggling", "trouble", "problem", "problems", "tough", "suffering", "calamity", "affliction"],
     ["hardship", "difficulty", "ease", "trial", "adversity", "distress", "affliction", "relief", "calamity", "patient"]),
    (["sad", "sadness", "depressed", "depression", "grief", "grieving", "anxiety", "anxious", "worry", "worried", "stress", "stressed", "upset", "unhappy", "sorrow"],
     ["grieve", "sorrow", "fear", "distress", "anxiety", "comfort", "relief", "hope", "despair", "tranquility", "remembrance", "hearts", "rest"]),
    (["loss", "lost", "mourning", "bereavement", "bereaved", "passed"],
     ["calamity", "return", "patient", "grieve", "death", "comfort", "belong"]),
    (["lonely", "loneliness"],
     ["near", "closer", "with", "companion", "answer", "responsive", "grieve"]),
    (["hope", "hopeless", "despair", "despairing", "giveup"],
     ["despair", "mercy", "hope", "forgive", "relief", "ease", "turn"]),
    (["forgive", "forgiveness", "forgiving", "sin", "sins", "sinner", "repent", "repentance", "tawbah", "mistake", "mistakes", "guilt", "guilty"],
     ["forgive", "forgiving", "repent", "repentance", "pardon", "mercy", "sins", "return", "oft-forgiving", "wrongdoing"]),
    (["mercy", "merciful", "compassion", "compassionate", "kindness"],
     ["mercy", "merciful", "compassion", "kind", "gentle", "kindness", "forgiving"]),
    (["parent", "parents", "mother", "father", "mom", "dad"],
     ["parents", "mother", "father", "kindness", "kind", "honor", "humility", "obey", "grow", "old"]),
    (["child", "children", "kids", "son", "sons", "daughter", "daughters", "offspring", "baby"],
     ["children", "sons", "daughters", "offspring", "wealth", "righteous", "descendants", "mother"]),
    (["orphan", "orphans"],
     ["orphan", "orphans", "guardian", "wealth", "kindly", "oppress", "feed"]),
    (["marriage", "marry", "married", "spouse", "husband", "wife", "wives", "spouses"],
     ["spouse", "wives", "husband", "wife", "mates", "tranquility", "affection", "mercy", "marry", "marriage"]),
    (["divorce", "divorced", "separation"],
     ["divorce", "waiting", "wives", "separate", "reconcile", "maintenance", "period"]),
    (["woman", "women", "female"],
     ["women", "wives", "believing", "dowry", "inheritance", "rights", "men"]),
    (["inheritance", "inherit", "bequest", "heirs"],
     ["inheritance", "share", "bequest", "heirs", "relatives", "debt", "inherit"]),
    (["prayer", "pray", "praying", "salah", "salat", "namaz"],
     ["prayer", "pray", "establish", "worship", "bow", "prostrate", "remembrance", "prostration"]),
    (["fasting", "fast", "ramadan", "roza", "sawm"],
     ["fast", "fasting", "ramadan", "month", "days", "prescribed", "dawn", "night"]),
    (["hajj", "pilgrimage", "umrah", "kaaba", "makkah", "mecca"],
     ["pilgrimage", "hajj", "umrah", "sacred", "house", "kaaba", "mecca", "circumambulate"]),
    (["charity", "zakat", "zakah", "sadaqah", "donate", "donation", "giving", "poor", "needy", "beggar"],
     ["charity", "spend", "alms", "zakah", "poor", "needy", "orphans", "wealth", "give", "freely"]),
    (["justice", "fairness", "fair", "oppression", "oppress", "injustice", "unjust", "oppressor", "zulm"],
     ["justice", "just", "equity", "fairly", "oppress", "wrongdoers", "wrong", "witness", "transgress"]),
    (["honesty", "honest", "truth", "truthful", "lying", "lie", "liar", "lies", "deceive", "deceit", "cheat", "cheating"],
     ["truthful", "truth", "honest", "lie", "liars", "falsehood", "deceive", "false", "fulfil"]),
    (["trust", "tawakkul", "rely", "reliance", "tawakul"],
     ["trust", "rely", "reliance", "sufficient", "guardian", "disposer", "affairs"]),
    (["gratitude", "grateful", "thankful", "thanks", "shukr", "thank", "ungrateful", "blessing", "blessings"],
     ["grateful", "thankful", "thank", "gratitude", "bounties", "favor", "favors", "increase", "ungrateful"]),
    (["death", "dying", "die", "died", "grave", "mortality"],
     ["death", "die", "taste", "return", "soul", "grave", "every"]),
    (["paradise", "heaven", "jannah", "jannat", "reward", "rewards"],
     ["paradise", "gardens", "rivers", "reward", "bliss", "eternal", "dwell", "beneath"]),
    (["hell", "hellfire", "jahannam", "punishment", "torment"],
     ["fire", "hell", "punishment", "torment", "blaze", "severe", "painful"]),
    (["judgment", "judgement", "resurrection", "reckoning", "qiyamah", "hereafter", "akhirah", "afterlife", "akhirat"],
     ["judgment", "resurrection", "reckoning", "hour", "account", "scales", "hereafter", "return", "gathered"]),
    (["anger", "angry", "rage", "temper", "furious", "wrath"],
     ["anger", "wrath", "restrain", "forgive", "pardon", "repel", "evil", "good"]),
    (["pride", "arrogance", "arrogant", "ego", "humility", "humble", "proud", "boast"],
     ["arrogant", "pride", "boast", "humble", "humility", "proud", "haughty", "strut"]),
    (["backbiting", "gossip", "slander", "ridicule", "mock", "mocking", "insult", "tongue", "speech", "speak"],
     ["backbite", "suspicion", "spy", "ridicule", "mock", "slander", "speech", "word", "good"]),
    (["wealth", "money", "rich", "riches", "rizq", "rizk", "provision", "livelihood", "sustenance", "income", "poverty"],
     ["provision", "sustenance", "wealth", "provide", "rich", "provider", "bounty", "spend", "lawful"]),
    (["usury", "interest", "riba", "loan", "debt", "borrow"],
     ["usury", "interest", "debt", "loan", "writing", "witness", "ease", "creditor", "devour"]),
    (["trade", "business", "transaction", "selling", "buying", "measure", "weights"],
     ["trade", "sale", "fair", "measure", "weights", "scales", "deficient", "mutual", "consent"]),
    (["knowledge", "learn", "learning", "study", "wisdom", "wise", "education", "educated", "understand", "intellect", "think", "ponder", "reflect"],
     ["knowledge", "learn", "wisdom", "understand", "reflect", "ponder", "intellect", "know", "reason", "ones"]),
    (["creation", "nature", "universe", "sky", "heavens", "earth", "sun", "moon", "stars", "rain", "signs"],
     ["creation", "heavens", "earth", "signs", "night", "day", "sun", "moon", "rain", "created", "sky"]),
    (["friend", "friends", "friendship", "companion", "companions", "company"],
     ["friend", "friends", "companion", "allies", "company", "close", "brothers"]),
    (["brother", "brotherhood", "unity", "united", "disunity", "divide", "reconcile", "peacemaking"],
     ["brothers", "reconcile", "unity", "divide", "disunity", "believers", "ties", "peace"]),
    (["neighbor", "neighbour", "neighbors", "neighbours", "relatives", "kinship"],
     ["neighbor", "kindness", "relatives", "parents", "orphans", "ties", "kin"]),
    (["fear", "afraid", "scared", "terror", "frightened", "courage", "brave"],
     ["fear", "afraid", "terror", "security", "safe", "grieve", "courage", "steadfast"]),
    (["guidance", "guide", "guided", "misguided", "lost", "path", "astray", "direction", "purpose"],
     ["guide", "guidance", "straight", "path", "astray", "way", "light", "right"]),
    (["faith", "belief", "believe", "iman", "believer", "believers", "doubt"],
     ["believe", "believers", "faith", "belief", "certain", "conviction", "doubt", "assured"]),
    (["disbelief", "disbeliever", "disbelievers", "atheist", "atheism", "kafir", "kuffar", "deny"],
     ["disbelieve", "disbelievers", "deny", "rejecters", "reject", "reject"]),
    (["oneness", "tawheed", "tawhid", "shirk", "idol", "idols", "god", "creator", "monotheism"],
     ["one", "god", "partners", "associate", "worship", "idols", "alone", "none", "equal"]),
    (["worship", "ibadah", "devotion", "devout", "serve", "servant"],
     ["worship", "serve", "devotion", "prostrate", "glorify", "servants", "obey"]),
    (["remembrance", "dhikr", "zikr", "remember", "remembering", "mindful"],
     ["remember", "remembrance", "mention", "hearts", "tranquility", "glorify", "praise", "remembers"]),
    (["dua", "supplication", "supplicate", "ask", "asking", "invoke", "pray", "answered"],
     ["supplicate", "supplication", "invoke", "call", "answer", "near", "respond", "ask", "responsive"]),
    (["food", "eat", "eating", "halal", "haram", "lawful", "forbidden", "pork", "meat", "diet"],
     ["eat", "lawful", "forbidden", "good", "pure", "pork", "carrion", "blood", "slaughtered"]),
    (["alcohol", "wine", "intoxicant", "intoxicants", "drinking", "drunk", "gambling", "drugs"],
     ["intoxicants", "wine", "gambling", "intoxicated", "abomination", "devil", "avoid", "drink"]),
    (["war", "fight", "fighting", "jihad", "violence", "aggression", "terrorism", "kill", "killing", "murder"],
     ["fight", "aggression", "transgress", "peace", "strive", "cause", "kill", "slay", "soul", "retribution"]),
    (["peace", "calm", "safety", "security", "tranquility", "serenity", "relax", "peaceful"],
     ["peace", "security", "tranquility", "safe", "reconcile", "inclined", "calm"]),
    (["world", "worldly", "dunya", "life", "materialism", "temporary", "distraction"],
     ["worldly", "life", "world", "hereafter", "deception", "amusement", "play", "enjoyment", "adornment"]),
    (["success", "successful", "succeed", "prosper", "prosperity", "victory", "win", "winning", "failure"],
     ["successful", "succeed", "prosper", "success", "triumph", "victory", "felicity", "attain"]),
    (["leader", "leadership", "rule", "ruler", "govern", "government", "authority", "consult", "consultation", "politics"],
     ["consultation", "consult", "authority", "govern", "judge", "justice", "command", "obey", "leaders"]),
    (["satan", "shaitan", "devil", "temptation", "whisper", "whispers", "jinn", "evil"],
     ["satan", "devil", "whisper", "evil", "enemy", "jinn", "refuge", "tempt", "follow"]),
    (["angel", "angels", "gabriel", "jibril"],
     ["angels", "gabriel", "messenger", "bow", "record", "guard"]),
    (["test", "tested", "trial", "trials", "tribulation", "tribulations"],
     ["test", "tested", "trial", "afflict", "patient", "try", "tries"]),
    (["righteous", "righteousness", "deeds", "deed", "goodness", "virtue", "virtuous", "character", "manners", "akhlaq", "ethics"],
     ["righteous", "good", "deeds", "righteousness", "reward", "kind", "virtue", "goodness", "piety"]),
    (["sincerity", "sincere", "ikhlas", "intention", "intentions", "hypocrisy", "hypocrite", "hypocrites", "showoff"],
     ["sincere", "sincerity", "devotion", "hypocrites", "hypocrisy", "pretend", "seen", "people", "purely"]),
    (["modesty", "modest", "hijab", "veil", "dress", "clothing", "gaze", "chastity", "chaste", "adultery", "zina", "fornication"],
     ["modesty", "lower", "gaze", "chastity", "chaste", "cover", "bosoms", "garments", "adultery", "unlawful"]),
    (["theft", "steal", "stealing", "thief", "robbery"],
     ["theft", "thief", "steal", "hand", "punishment", "wealth", "falsely"]),
    (["promise", "promises", "covenant", "oath", "oaths", "pledge", "contract", "agreement", "commitment"],
     ["promise", "covenant", "oath", "fulfil", "contracts", "pledge", "oaths", "bound"]),
    (["cleanliness", "purity", "pure", "wudu", "ablution", "clean", "wash", "purify", "hygiene"],
     ["purify", "clean", "ablution", "wash", "faces", "hands", "purity", "pure", "purified"]),
    (["travel", "traveler", "traveller", "journey", "wayfarer", "migrate", "hijrah"],
     ["travel", "journey", "earth", "travellers", "wayfarer", "emigrate", "migrate"]),
    (["health", "sick", "sickness", "illness", "ill", "disease", "healing", "heal", "cure", "shifa"],
     ["heal", "healing", "ill", "sick", "cure", "disease", "cures", "breasts", "mercy"]),
    (["soul", "nafs", "desire", "desires", "lust", "temptations", "self", "whims", "discipline"],
     ["soul", "desire", "whims", "self", "restrain", "temptation", "lust", "inclined", "evil"]),
    (["waste", "wasteful", "extravagance", "extravagant", "excess", "moderation", "balance", "balanced", "miser", "stingy"],
     ["extravagance", "wasteful", "squander", "moderate", "excess", "spend", "balance", "middle", "stingy"]),
    (["freedom", "compulsion", "force", "forced", "choice", "choose", "tolerance", "coexistence"],
     ["compulsion", "religion", "free", "choose", "wills", "believe", "disbelieve", "tolerance", "forgive"]),
    (["sleep", "dream", "dreams"],
     ["sleep", "dream", "night", "rest", "slumber"]),
    (["love", "loved", "beloved", "loving"],
     ["love", "loves", "beloved", "affection", "follow", "loved"]),
    (["bee", "bees", "animal", "animals", "cattle", "camel", "camels", "birds", "bird"],
     ["bees", "cattle", "camels", "beasts", "birds", "animals", "created"]),
]

# Exact wordings that answer a topic well. When a verse contains the phrase
# (words next to each other, in order, after stemming) it gets a bonus even if it
# never uses the word the person typed: "do not grieve" answers "I am sad".
# Each entry: words a person might TYPE -> [(phrase in the translation, bonus)].
# Bonus is on the BM25 scale (a strong keyword hit is roughly 10-25). Use 7-9 for a
# phrase that is nearly one verse's own wording, 3-5 for one that appears in many.
PHRASES: list[tuple[list[str], list[tuple[str, float]]]] = [
    (["anxious", "anxiety", "sad", "sadness", "depressed", "depression", "grief", "grieving", "worry",
      "worried", "stress", "stressed", "upset", "sorrow", "unhappy", "fear", "afraid", "scared",
      "hopeless", "lonely", "loneliness", "overwhelmed", "tension"],
     [("do not grieve", 8), ("hearts are assured", 9), ("does not charge a soul", 8),
      ("sufficient for us is Allah", 8), ("do not despair", 7), ("I am near", 7),
      ("your Lord has not taken leave of you", 9), ("do not weaken", 5), ("fear not", 4),
      ("no fear concerning them", 4), ("will make for him a way out", 8), ("relief from Allah", 6)]),
    (["hardship", "difficulty", "difficult", "struggle", "struggling", "trouble", "problem", "problems",
      "tough", "suffering", "calamity", "affliction", "test", "tested", "trial", "trials"],
     [("intends for you ease", 8), ("intend to make difficulty", 8), ("does not charge a soul", 8),
      ("will make for him a way out", 8), ("sufficient for us is Allah", 5)]),
    (["forgive", "forgiveness", "forgiving", "sin", "sins", "sinner", "repent", "repentance", "tawbah",
      "mistake", "mistakes", "guilt", "guilty", "hope", "despair", "hopeless", "mercy"],
     [("forgives all sins", 9), ("who have transgressed against themselves", 9), ("do not despair", 8),
      ("relief from Allah", 5), ("mercy of Allah", 3)]),
    (["parent", "parents", "mother", "father", "mom", "dad"],
     [("to parents", 6), ("wing of humility", 8)]),
    (["honesty", "honest", "truth", "truthful", "lying", "lie", "liar", "lies"],
     [("those who are true", 9)]),
    (["justice", "fairness", "fair", "oppression", "injustice", "unjust"],
     [("orders justice", 8)]),
    (["marriage", "marry", "married", "spouse", "spouses", "husband", "wife", "wives", "love"],
     [("affection and mercy", 9), ("tranquillity in them", 9), ("clothing for you", 8),
      ("live with them in kindness", 8)]),
    (["anger", "angry", "rage", "temper", "furious", "wrath"],
     [("restrain anger", 9)]),
    (["gratitude", "grateful", "thankful", "thanks", "shukr", "thank", "blessing", "blessings"],
     [("if you are grateful I will surely increase you", 9)]),
    (["trust", "tawakkul", "rely", "reliance", "tawakul"],
     [("sufficient for us is Allah", 7), ("rely upon Allah", 5)]),
    (["dua", "supplication", "supplicate", "ask", "asking", "invoke", "answered"],
     [("call upon Me", 8), ("I am near", 8)]),
    (["death", "dying", "die", "died", "mortality", "loss", "mourning", "bereavement", "bereaved"],
     [("taste death", 7), ("we belong to Allah", 6)]),
    (["wealth", "money", "rich", "riches", "rizq", "rizk", "provision", "livelihood", "sustenance", "income",
      "financial", "financially", "finances", "broke", "unemployed", "job", "jobs"],
     [("best of providers", 6), ("will make for him a way out", 6)]),
]

# --- inheritance topic (added) ---
# The verses that actually explain how inheritance is divided (4:11, 4:12, 4:176)
# are long, and plain keyword ranking prefers short verses that merely contain
# the word "inherit". These exact wordings pull the real rulings to the top.
PHRASES.append((
    ["inheritance", "inheritances", "inherit", "inheriting", "heir", "heirs", "bequest",
     "bequeath", "distribute", "distribution", "estate"],
    [("instructs you concerning your children", 9),
     ("share of two females", 9),
     ("what your wives leave", 9),
     ("after any bequest", 8),
     ("neither ascendants nor descendants", 7),
     ("neither descendants nor ascendants", 8)],
))

BM25_K1 = 1.2
BM25_B = 0.75
CONCEPT_WEIGHT = 0.45
FEEDBACK_WEIGHT = 0.2
FEEDBACK_DOCS = 5
FEEDBACK_TERMS = 4
FEEDBACK_MAX_DF_RATIO = 0.06  # ignore terms that appear in more than 6% of verses
COVERAGE_BONUS = 1.5  # all typed topics present -> score x2.5; half present -> x1.4


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens (keeps inner apostrophes: oft-forgiving is split on '-')."""
    text = text.lower().replace("’", "'").replace("-", " ")
    return _WORD_RE.findall(text)


def stem(word: str) -> str:
    return _stemmer.stemWord(word.replace("'", ""))


def _build_concept_lookup() -> dict[str, list[str]]:
    lookup: dict[str, list[str]] = {}
    for typed, related in CONCEPTS:
        related_stems = [stem(w) for w in related]
        for w in typed:
            lookup.setdefault(stem(w), []).extend(related_stems)
    return lookup


_CONCEPT_LOOKUP = _build_concept_lookup()


def _stem_phrase(phrase: str) -> tuple[str, ...]:
    return tuple(stem(t) for t in tokenize(phrase))


def _build_phrase_lookup() -> dict[str, list[tuple[tuple[str, ...], float]]]:
    lookup: dict[str, list[tuple[tuple[str, ...], float]]] = {}
    for typed, phrases in PHRASES:
        stemmed = [(_stem_phrase(p), float(w)) for p, w in phrases]
        for w in typed:
            bucket = lookup.setdefault(stem(w), [])
            for item in stemmed:
                if item not in bucket:
                    bucket.append(item)
    return lookup


_PHRASE_LOOKUP = _build_phrase_lookup()


@dataclass(frozen=True)
class QueryTerm:
    stem: str
    weight: float
    typed: bool  # True if this is (a spelling variant of) a word the person typed
    group: str = ""  # the typed word this term belongs to; variants share one group


def _is_variant(a: str, b: str) -> bool:
    """patient / patienc(e), pray / prayer, grief / grieve: same word, different ending."""
    if a == b:
        return True
    common = 0
    for x, y in zip(a, b):
        if x != y:
            break
        common += 1
    return common >= max(4, min(len(a), len(b)) - 1)


def build_query(question: str) -> list[QueryTerm]:
    """Turn a question like 'how do I deal with anxiety?' into weighted stems."""
    tokens = tokenize(question)
    words = [w for w in tokens if w not in STOPWORDS and len(w) >= 2]
    if not words and "god" in tokens:
        words = ["god"]  # "who is God?" has nothing else to search for
    elif "god" in words and len(words) > 1:
        words.remove("god")  # "will God forgive me" means Allah: search the topic, not the word
    typed_stems: list[str] = []
    for w in words:
        s = stem(w)
        if s not in typed_stems:
            typed_stems.append(s)

    terms: dict[str, QueryTerm] = {s: QueryTerm(s, 1.0, True, s) for s in typed_stems}

    for s in typed_stems:
        for related in _CONCEPT_LOOKUP.get(s, []):
            if related in terms:
                continue
            if _is_variant(s, related):
                # another spelling of what the person typed: full weight, same group
                terms[related] = QueryTerm(related, 1.0, True, s)
            else:
                terms[related] = QueryTerm(related, CONCEPT_WEIGHT, False, "")
    return list(terms.values())


class VerseIndex:
    """BM25 index over (verse_id, english_text) pairs."""

    def __init__(self, docs: list[tuple[int, str]]):
        self.ids: list[int] = []
        self.texts: list[str] = []
        self.doc_len: list[int] = []
        self.doc_terms: list[dict[str, int]] = []
        self.postings: dict[str, list[tuple[int, int]]] = {}

        self.vocab: dict[str, int] = {}  # every word in the translation -> how often it appears (for spell-checking)
        self.doc_seq: list[list[str]] = []
        self._phrase_cache: dict[tuple[str, ...], list[int]] = {}

        for verse_id, text in docs:
            tokens = tokenize(text)
            start = 0
            while start < len(tokens) and tokens[start] in LETTER_WORDS:
                start += 1
            tokens = tokens[start:]  # drop the opening letters (Alif, Lam, Meem ...)
            if not tokens:
                continue  # the verse was only letters: nothing to search in it
            for tok in tokens:
                w = tok.replace("'", "")
                self.vocab[w] = self.vocab.get(w, 0) + 1
            seq = [stem(tok) for tok in tokens]
            tf: dict[str, int] = {}
            for s_ in seq:
                tf[s_] = tf.get(s_, 0) + 1
            idx = len(self.ids)
            self.ids.append(verse_id)
            self.texts.append(text)
            self.doc_len.append(len(seq))
            self.doc_terms.append(tf)
            self.doc_seq.append(seq)
            for s_, c in tf.items():
                self.postings.setdefault(s_, []).append((idx, c))

        self.n = len(self.ids)
        self.avg_len = (sum(self.doc_len) / self.n) if self.n else 1.0

    # -- scoring -----------------------------------------------------------
    def _idf(self, term: str) -> float:
        df = len(self.postings.get(term, ()))
        if df == 0:
            return 0.0
        return math.log(1.0 + (self.n - df + 0.5) / (df + 0.5))

    def _score(self, terms: list[QueryTerm]) -> dict[int, float]:
        scores: dict[int, float] = {}
        for qt in terms:
            idf = self._idf(qt.stem)
            if idf == 0.0:
                continue
            for doc, tf in self.postings[qt.stem]:
                norm = BM25_K1 * (1 - BM25_B + BM25_B * self.doc_len[doc] / self.avg_len)
                scores[doc] = scores.get(doc, 0.0) + qt.weight * idf * (tf * (BM25_K1 + 1)) / (tf + norm)
        return scores

    def _apply_coverage(self, scores: dict[int, float], typed: list[QueryTerm]) -> None:
        """Verses that contain ALL typed topic words beat verses with just one."""
        groups: dict[str, list[str]] = {}
        for qt in typed:
            groups.setdefault(qt.group, []).append(qt.stem)
        if len(groups) < 2:
            return
        for doc in scores:
            terms_in_doc = self.doc_terms[doc]
            hit = sum(1 for stems in groups.values() if any(s in terms_in_doc for s in stems))
            scores[doc] *= 1.0 + COVERAGE_BONUS * (hit / len(groups)) ** 2

    def _docs_with_phrase(self, phrase: tuple[str, ...]) -> list[int]:
        cached = self._phrase_cache.get(phrase)
        if cached is not None:
            return cached
        found: list[int] = []
        if phrase and all(w in self.postings for w in phrase):
            candidates = set.intersection(*({d for d, _ in self.postings[w]} for w in set(phrase)))
            n = len(phrase)
            for doc in candidates:
                seq = self.doc_seq[doc]
                if any(seq[i:i + n] == list(phrase) for i in range(len(seq) - n + 1)):
                    found.append(doc)
        self._phrase_cache[phrase] = found
        return found

    def _apply_phrases(self, scores: dict[int, float], typed: list[QueryTerm]) -> None:
        seen: set[tuple[str, ...]] = set()
        for qt in typed:
            for phrase, bonus in _PHRASE_LOOKUP.get(qt.stem, ()):
                if phrase in seen:
                    continue
                seen.add(phrase)
                for doc in self._docs_with_phrase(phrase):
                    scores[doc] = scores.get(doc, 0.0) + bonus

    def _feedback_terms(self, scores: dict[int, float], existing: set[str]) -> list[QueryTerm]:
        top = sorted(scores, key=scores.get, reverse=True)[:FEEDBACK_DOCS]
        if len(top) < 3:
            return []
        weight: dict[str, float] = {}
        for doc in top:
            for s, c in self.doc_terms[doc].items():
                if s in existing or len(s) < 3:
                    continue
                if len(self.postings[s]) > FEEDBACK_MAX_DF_RATIO * self.n:
                    continue
                weight[s] = weight.get(s, 0.0) + c * self._idf(s)
        best = sorted(weight, key=weight.get, reverse=True)[:FEEDBACK_TERMS]
        return [QueryTerm(s, FEEDBACK_WEIGHT, False) for s in best]

    # -- public ------------------------------------------------------------
    def search(self, question: str, limit: int = 15, feedback: bool = True) -> list["Hit"]:
        terms = build_query(question)
        if not terms or self.n == 0:
            return []
        typed = [t for t in terms if t.typed and self._idf(t.stem) > 0]

        scores = self._score(terms)
        self._apply_coverage(scores, typed)
        self._apply_phrases(scores, [t for t in terms if t.typed])
        if not scores:
            return []

        if feedback:
            extra = self._feedback_terms(scores, {t.stem for t in terms})
            if extra:
                fb_scores = self._score(extra)
                for doc, s in fb_scores.items():
                    # feedback may only re-rank verses that already matched the question
                    if doc in scores:
                        scores[doc] += s

        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], self.ids[kv[0]]))[:limit]
        weights = {t.stem: t.weight for t in terms}
        return [Hit(self.ids[d], sc, self._snippet(self.texts[d], weights)) for d, sc in ranked]

    @staticmethod
    def _snippet(text: str, weights: dict[str, float]) -> str:
        """~80 chars of context around the best matching word."""
        best = None  # (weight, -position, start, end)
        for m in re.finditer(r"[A-Za-z]+(?:['’][A-Za-z]+)?", text):
            w = weights.get(stem(m.group().lower().replace("’", "'")))
            if w is None:
                continue
            cand = (w, -m.start(), m.start(), m.end())
            if best is None or cand > best:
                best = cand
        if best is None:
            return text[:80]
        _, _, start, end = best
        return text[max(0, start - 40): end + 40]


@dataclass(frozen=True)
class Hit:
    verse_id: int
    score: float
    snippet: str
