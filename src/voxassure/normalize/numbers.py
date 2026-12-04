"""Find and normalise the quantities an agent says: money, percentages, dates, digit strings.

Handles Indian conventions that generic parsers miss:
- digit grouping "1,23,456", "Rs. 12,540/-", "₹12540.50";
- lakh and crore ("1.2 lakh" = 120000, "2 crore 50 lakh");
- English words, including the colloquial "twelve thousand four fifty" (= 12450);
- romanised Hindi words, including fractions: "saade baara hazaar" (= 12500),
  "dedh lakh" (= 150000), "sawa", "paune", "dhai";
- romanised Tamil words: "pannendu aayiram anju nooru" (= 12500);
- dates: "5 December", "December 5th", "05/12/2026", "paanch tareekh", "anju thethi".

All values are `Decimal`, so a one-rupee difference is never lost. Words are folded with
the same rules as the cue lexicon, so spelling variants ("baarah", "barah") agree.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from voxassure.propositions.text import fold

# --- vocabularies ----------------------------------------------------------------------

_ENGLISH = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}  # fmt: skip
_HINDI = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6,
    "chhah": 6, "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11,
    "gyaarah": 11, "baarah": 12, "barah": 12, "baara": 12, "bara": 12, "terah": 13,
    "chaudah": 14, "pandrah": 15, "solah": 16, "satrah": 17, "atharah": 18, "athaarah": 18,
    "unnis": 19, "unnees": 19, "bees": 20, "ikkis": 21, "ikkees": 21, "bais": 22,
    "baaees": 22, "baais": 22, "teis": 23, "teyis": 23, "chaubis": 24, "chaubees": 24,
    "pachchis": 25, "pachis": 25, "pachchees": 25, "pachees": 25, "chhabbis": 26,
    "chhabbees": 26, "sattais": 27, "sattaaees": 27, "athais": 28, "atthaaees": 28,
    "untis": 29, "untees": 29, "tees": 30, "ikattis": 31, "ikattees": 31, "battis": 32,
    "battees": 32, "taintis": 33, "taintees": 33, "chauntis": 34, "chauntees": 34,
    "paintis": 35, "paintees": 35, "chhattis": 36, "chhattees": 36, "saintis": 37,
    "saintees": 37, "adtis": 38, "adtees": 38, "artees": 38, "untalis": 39,
    "untaalees": 39, "chalis": 40, "chaalis": 40, "chaalees": 40, "iktalis": 41,
    "iktaalees": 41, "bayalis": 42, "bayaalees": 42, "taintalis": 43, "taintaalees": 43,
    "chavalis": 44, "chauvaalees": 44, "paintalis": 45, "paintaalees": 45, "chhiyalis": 46,
    "chhiyaalees": 46, "saintalis": 47, "saintaalees": 47, "adtalis": 48, "adtaalees": 48,
    "unchas": 49, "unchaas": 49, "pachaas": 50, "pachas": 50, "ikyavan": 51,
    "ikyaavan": 51, "bavan": 52, "baavan": 52, "tirpan": 53, "tirepan": 53, "chauvan": 54,
    "pachpan": 55, "chhappan": 56, "sattavan": 57, "sattaavan": 57, "athavan": 58,
    "atthaavan": 58, "unsath": 59, "saath": 60, "iksath": 61, "basath": 62, "baasath": 62,
    "tirsath": 63, "chausath": 64, "painsath": 65, "chhiyasath": 66, "chhiyaasath": 66,
    "sarsath": 67, "adsath": 68, "unhattar": 69, "sattar": 70, "ikhattar": 71,
    "bahattar": 72, "tihattar": 73, "chauhattar": 74, "pachattar": 75, "pachhattar": 75,
    "chhihattar": 76, "sathattar": 77, "athhattar": 78, "unasi": 79, "unaasi": 79,
    "assi": 80, "ikyasi": 81, "ikyaasi": 81, "bayasi": 82, "bayaasi": 82, "tirasi": 83,
    "tiraasi": 83, "chaurasi": 84, "chauraasi": 84, "pachasi": 85, "pachaasi": 85,
    "chhiyasi": 86, "chhiyaasi": 86, "sattasi": 87, "sattaasi": 87, "athasi": 88,
    "athaasi": 88, "navasi": 89, "navaasi": 89, "nabbe": 90, "ikyanve": 91,
    "ikyaanve": 91, "banve": 92, "baanve": 92, "tiranve": 93, "tiraanve": 93,
    "chauranve": 94, "chauraanve": 94, "pachanve": 95, "pachaanve": 95, "chhiyanve": 96,
    "chhiyaanve": 96, "sattanve": 97, "sattaanve": 97, "atthanve": 98, "atthaanve": 98,
    "ninyanve": 99, "ninyaanve": 99,
}  # fmt: skip
_TAMIL = {
    "onnu": 1, "ondru": 1, "rendu": 2, "moonu": 3, "munu": 3, "naalu": 4, "nalu": 4,
    "anju": 5, "aindhu": 5, "aaru": 6, "ezhu": 7, "ettu": 8, "onbadhu": 9, "pathu": 10,
    "padhu": 10, "pathinonnu": 11, "pannendu": 12, "pathimoonu": 13, "pathinaalu": 14,
    "pathinanju": 15, "pathinaaru": 16, "pathinezhu": 17, "pathinettu": 18,
    "pathonbadhu": 19, "iruvadhu": 20, "muppadhu": 30, "naarpadhu": 40, "aimbadhu": 50,
    "aruvadhu": 60, "ezhuvadhu": 70, "enbadhu": 80, "thonnooru": 90,
    "irunooru": 200, "munnooru": 300, "naanooru": 400, "ainooru": 500, "aranooru": 600,
    "ezhunooru": 700, "ennooru": 800, "tholaayiram": 900,
    # Common romanised spellings ("th" for "dh", "pannirendu" for "pannendu").
    "pannirendu": 12, "pannirandu": 12, "iruvathu": 20, "muppathu": 30, "naarpathu": 40,
    "aimpathu": 50, "arupathu": 60, "ezhupathu": 70, "enpathu": 80, "onpathu": 9,
}  # fmt: skip
_MULTIPLIERS = {
    "hundred": 100, "sau": 100, "nooru": 100, "thousand": 1000, "hazaar": 1000,
    "hazar": 1000, "hajar": 1000, "aayiram": 1000, "ayiram": 1000, "k": 1000,
    "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000, "latcham": 100_000,
    "laksham": 100_000, "million": 1_000_000, "crore": 10_000_000, "crores": 10_000_000,
    "karod": 10_000_000, "karor": 10_000_000, "kodi": 10_000_000,
}  # fmt: skip
_FRACTIONS = {"saade": Decimal("0.5"), "sade": Decimal("0.5"), "sawa": Decimal("0.25"),
              "paune": Decimal("-0.25")}  # fmt: skip
_WHOLE_FRACTIONS = {"dedh": Decimal("1.5"), "derh": Decimal("1.5"), "dhai": Decimal("2.5"),
                    "adhai": Decimal("2.5")}  # fmt: skip
_CURRENCY = {"₹", "rs", "inr", "rupees", "rupee", "rupaye", "rupaiye", "rupay", "roobai",
             "rubai", "rupai"}  # fmt: skip
_PERCENT = {"%", "percent", "pratishat", "sadhaveedham"}
_DAY_CUES = {"tareekh", "tarikh", "thethi", "tedhi", "date"}
_ORDINALS = {"st", "nd", "rd", "th"}
_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4,
    "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10, "nov": 11,
    "november": 11, "dec": 12, "december": 12,
}  # fmt: skip
_DIGIT_WORDS = {
    "zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "shunya": "0", "ek": "1",
    "do": "2", "teen": "3", "char": "4", "paanch": "5", "chhe": "6", "saat": "7",
    "aath": "8", "nau": "9", "poojiyam": "0", "onnu": "1", "rendu": "2", "moonu": "3",
    "naalu": "4", "anju": "5", "aaru": "6", "ezhu": "7", "ettu": "8", "onbadhu": "9",
}  # fmt: skip


def _folded(table: dict[str, int]) -> dict[str, int]:
    return {fold(word): value for word, value in table.items()}


# Folding can merge words from different languages ("teen" = 3 folds to "ten" = 10), so
# an exact (lower-cased) spelling is looked up first and the folded form only after it.
EXACT_VALUES = {w: v for table in (_TAMIL, _HINDI, _ENGLISH) for w, v in table.items()}
WORD_VALUES = _folded(_TAMIL) | _folded(_HINDI) | _folded(_ENGLISH)
MULTIPLIERS = _folded(_MULTIPLIERS)
FRACTIONS = {fold(w): v for w, v in _FRACTIONS.items()}
WHOLE_FRACTIONS = {fold(w): v for w, v in _WHOLE_FRACTIONS.items()}
CURRENCY = {fold(w) for w in _CURRENCY}
PERCENT = {fold(w) for w in _PERCENT}
DAY_CUES = {fold(w) for w in _DAY_CUES}
MONTHS = {fold(w): m for w, m in _MONTHS.items()}
DIGIT_WORDS = {fold(w): d for w, d in _DIGIT_WORDS.items()}
EXACT_DIGIT_WORDS = dict(_DIGIT_WORDS)
# Small words that are also ordinary words ("do", "saath" = "with"): only numbers in context.
_AMBIGUOUS = {fold(w) for w in ("do", "ek", "saath", "nau", "das", "teen", "onnu", "che")}

_SCAN_RE = re.compile(r"₹|%|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d[\d,]*(?:\.\d+)?|[^\W\d_]+")


@dataclass(frozen=True)
class Tok:
    raw: str
    word: str  # folded form for words; raw form for numbers and symbols
    start: int
    end: int


@dataclass(frozen=True)
class Quantity:
    kind: str  # "money" | "percent" | "date" | "number"
    value: Decimal | None  # money / percent / number
    day: int | None
    month: int | None
    year: int | None
    span: tuple[int, int]
    confidence: float


def scan(text: str) -> list[Tok]:
    tokens: list[Tok] = []
    for m in _SCAN_RE.finditer(text):
        raw = m.group(0)
        is_word = raw[0].isalpha()
        tokens.append(Tok(raw, fold(raw) if is_word else raw, m.start(), m.end()))
    return tokens


def _digits_value(raw: str) -> Decimal | None:
    cleaned = raw.replace(",", "")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def word_value(tok: Tok) -> int | None:
    """Value of a number word: exact spelling first, then the folded (fuzzy) spelling."""
    exact = EXACT_VALUES.get(tok.raw.lower())
    if exact is not None:
        return exact
    return WORD_VALUES.get(tok.word)


def digit_word(tok: Tok) -> str | None:
    exact = EXACT_DIGIT_WORDS.get(tok.raw.lower())
    if exact is not None:
        return exact
    if tok.raw.lower() in EXACT_VALUES:
        return None  # a number word that is not a digit, e.g. "ten"
    return DIGIT_WORDS.get(tok.word)


def _is_number_token(tok: Tok) -> bool:
    """True for digit runs and number words; dates written with / or - are not numbers."""
    if tok.raw[0].isdigit():
        return "/" not in tok.raw and "-" not in tok.raw
    w = tok.word
    return w in WORD_VALUES or w in MULTIPLIERS or w in FRACTIONS or w in WHOLE_FRACTIONS


@dataclass
class _Phrase:
    value: Decimal
    start_index: int
    end_index: int  # exclusive
    has_multiplier: bool
    words_only: bool
    tokens: list[Tok]


def _parse_phrase(tokens: list[Tok], i: int) -> _Phrase | None:
    """Parse the longest number phrase starting at tokens[i] (Indian place values)."""
    total = Decimal(0)
    current = Decimal(0)
    pending_fraction = Decimal(0)
    has_multiplier = False
    words_only = True
    j = i
    last_small: int | None = None  # value of the last bare word number in `current`
    last_was_number = False  # the previous token was a digit run or a number word
    while j < len(tokens):
        tok = tokens[j]
        w = tok.word
        if w == "and" and j > i and j + 1 < len(tokens) and _is_number_token(tokens[j + 1]):
            j += 1
            continue
        if not _is_number_token(tok):
            break
        if tok.raw[0].isdigit():
            if j > i and last_was_number:
                break  # "₹3,790, 6 November": two numbers side by side are not one amount
            value = _digits_value(tok.raw)
            if value is None:
                break
            words_only = False
            current += value + pending_fraction
            pending_fraction = Decimal(0)
            last_small = None
        elif w in FRACTIONS:
            pending_fraction = FRACTIONS[w]
        elif w in WHOLE_FRACTIONS:
            current += WHOLE_FRACTIONS[w]
        elif word_value(tok) is not None:
            value = Decimal(word_value(tok) or 0)
            if last_small is not None and 1 <= last_small <= 9 and 10 <= value <= 99:
                # Colloquial "four fifty" = 450.
                current += value + Decimal(last_small) * 99
                last_small = None
            else:
                current += value + pending_fraction
                last_small = int(value) if value < 10 else None
            pending_fraction = Decimal(0)
        elif w in MULTIPLIERS:
            mult = Decimal(MULTIPLIERS[w])
            has_multiplier = True
            last_small = None
            # "sava lakh" has no base number: the fraction applies to one unit.
            base = (current if current != 0 else Decimal(1)) + pending_fraction
            pending_fraction = Decimal(0)
            if mult == 100:
                current = base * mult
            else:
                total += base * mult
                current = Decimal(0)
        last_was_number = (
            tok.raw[0].isdigit() or w in WHOLE_FRACTIONS or word_value(tok) is not None
        )
        j += 1
    if j == i:
        return None
    value = total + current
    phrase_tokens = tokens[i:j]
    return _Phrase(value, i, j, has_multiplier, words_only, phrase_tokens)


def _neighbour(tokens: list[Tok], index: int) -> str:
    return tokens[index].word if 0 <= index < len(tokens) else ""


def extract_quantities(text: str) -> list[Quantity]:
    """All money amounts, percentages and dates in `text`, left to right."""
    tokens = scan(text)
    out: list[Quantity] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        numeric_date = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})$", tok.raw)
        if numeric_date:
            day, month, year = (int(part) for part in numeric_date.groups())
            if 1 <= day <= 31 and 1 <= month <= 12:
                year = year + 2000 if year < 100 else year
                out.append(Quantity("date", None, day, month, year, (tok.start, tok.end), 1.0))
            i += 1
            continue
        if tok.word in MONTHS:
            nxt = _parse_phrase(tokens, i + 1)
            if nxt is not None and nxt.value == int(nxt.value) and 1 <= nxt.value <= 31:
                end_index = nxt.end_index
                if _neighbour(tokens, end_index) in _ORDINALS:
                    end_index += 1
                span = (tok.start, tokens[end_index - 1].end)
                month = MONTHS[tok.word]
                out.append(Quantity("date", None, int(nxt.value), month, None, span, 1.0))
                i = end_index
                continue
        phrase = _parse_phrase(tokens, i) if _is_number_token(tok) else None
        if phrase is None:
            i += 1
            continue
        quantity = _classify(tokens, phrase)
        if quantity is not None:
            out.append(quantity)
        i = max(phrase.end_index, i + 1)
    return out


def _classify(tokens: list[Tok], phrase: _Phrase) -> Quantity | None:
    before = _neighbour(tokens, phrase.start_index - 1)
    after_index = phrase.end_index
    after = _neighbour(tokens, after_index)
    start = phrase.tokens[0].start
    end = phrase.tokens[-1].end
    value = phrase.value

    if after in PERCENT or (after == "per" and _neighbour(tokens, after_index + 1) == "cent"):
        end = tokens[after_index + (1 if after == "per" else 0)].end
        return Quantity("percent", value, None, None, None, (start, end), 1.0)

    ordinal = after in _ORDINALS
    day_index = after_index + 1 if ordinal else after_index
    if _neighbour(tokens, day_index) == "of":  # "5th of December"
        day_index += 1
    day_word = _neighbour(tokens, day_index)
    if value == int(value) and 1 <= value <= 31 and not phrase.has_multiplier:
        if day_word in MONTHS:
            span = (start, tokens[day_index].end)
            month = MONTHS[day_word]
            return Quantity("date", None, int(value), month, None, span, 1.0)
        if day_word in DAY_CUES:
            span = (start, tokens[day_index].end)
            return Quantity("date", None, int(value), None, None, span, 1.0)

    if before in CURRENCY or after in CURRENCY:
        if before in CURRENCY:
            start = tokens[phrase.start_index - 1].start
        else:
            end = tokens[after_index].end
        return Quantity("money", value, None, None, None, (start, end), 1.0)
    if phrase.has_multiplier and value >= 1000:
        # "twelve thousand", "1.2 lakh": in a collections call this is almost surely money.
        return Quantity("money", value, None, None, None, (start, end), 0.9)
    if phrase.words_only and len(phrase.tokens) == 1 and phrase.tokens[0].word in _AMBIGUOUS:
        return None
    return Quantity("number", value, None, None, None, (start, end), 1.0)


def digit_groups(text: str) -> list[list[tuple[str, tuple[int, int]]]]:
    """Groups of consecutive digit pieces, written or spoken one by one.

    A piece is one digit token ("98765") or one spoken digit word ("nine"); "double five"
    is one piece "55". Punctuation and spaces do not end a group, any other word does.
    Detectors then try every contiguous run of pieces inside a group, which finds a phone
    number read as "98765 43210" or "nine eight seven ..." without merging unrelated
    numbers that are separated by words.
    """
    groups: list[list[tuple[str, tuple[int, int]]]] = []
    current: list[tuple[str, tuple[int, int]]] = []
    repeat = 1
    repeat_start = -1
    for tok in scan(text):
        piece = ""
        if tok.raw[0].isdigit() and tok.raw.replace(",", "").isdigit():
            piece = tok.raw.replace(",", "")
        elif tok.word in ("double", "triple"):
            repeat = 2 if tok.word == "double" else 3
            repeat_start = tok.start
            continue
        elif digit_word(tok) is not None:
            piece = (digit_word(tok) or "") * repeat
        if piece:
            start = repeat_start if repeat > 1 and repeat_start >= 0 else tok.start
            current.append((piece, (start, tok.end)))
        elif current:
            groups.append(current)
            current = []
        repeat, repeat_start = 1, -1
    if current:
        groups.append(current)
    return groups
