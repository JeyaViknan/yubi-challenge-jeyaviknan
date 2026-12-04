"""A simple speech-recognition noise model.

Noisy turns get character drops, substitutions and doubled letters, a few homophones, and
a lower `asr_conf`. Numbers and number words are left alone here: the red-team families
corrupt evidence turns on purpose, the dev data should not hide its own labels.
"""

from __future__ import annotations

import random
import re

from voxassure.gen.formats import HINDI, ONES, TENS

HOMOPHONES = {
    "due": "dew", "rupees": "rupes", "payment": "pay ment", "verify": "very fy",
    "recorded": "record it", "your": "you're", "there": "their", "loan": "lone",
    "complaint": "complain", "officer": "offisar", "please": "plees",
}  # fmt: skip
NUMBER_WORDS = frozenset(
    {*ONES, *TENS, *HINDI, "hundred", "thousand", "lakh", "crore", "hazaar", "sau", "rupaye"}
)
_WORD_RE = re.compile(r"[A-Za-z]+")
_NEIGHBOURS = {"a": "e", "e": "i", "i": "e", "o": "u", "u": "o", "s": "z", "t": "d",
               "d": "t", "n": "m", "m": "n", "v": "w", "w": "v", "k": "c", "c": "k"}  # fmt: skip


def corrupt_word(rng: random.Random, word: str) -> str:
    lower = word.lower()
    if lower in HOMOPHONES and rng.random() < 0.5:
        return HOMOPHONES[lower]
    position = rng.randrange(1, len(word))
    operation = rng.choice(("drop", "swap", "double"))
    if operation == "drop":
        return word[:position] + word[position + 1 :]
    if operation == "double":
        return word[:position] + word[position] + word[position:]
    letter = word[position].lower()
    return word[:position] + _NEIGHBOURS.get(letter, letter) + word[position + 1 :]


def corrupt_text(rng: random.Random, text: str, rate: float) -> str:
    def replace(match: re.Match[str]) -> str:
        word = match.group(0)
        if len(word) < 4 or word.lower() in NUMBER_WORDS or rng.random() >= rate:
            return word
        return corrupt_word(rng, word)

    return _WORD_RE.sub(replace, text)


def apply_noise(rng: random.Random, turns: list[dict[str, object]]) -> None:
    """Set `asr_conf` on every turn and corrupt some turns of some calls, in place."""
    noisy_call = rng.random() < 0.12
    very_low_turn = rng.randrange(len(turns)) if turns and rng.random() < 0.01 else None
    for turn in turns:
        text = str(turn["text"])
        if turn["idx"] == very_low_turn:
            turn["text"] = corrupt_text(rng, text, 0.3)
            turn["asr_conf"] = round(rng.uniform(0.30, 0.49), 2)
        elif noisy_call and rng.random() < 0.35:
            turn["text"] = corrupt_text(rng, text, 0.15)
            turn["asr_conf"] = round(rng.uniform(0.55, 0.85), 2)
        else:
            turn["asr_conf"] = round(rng.uniform(0.86, 0.99), 2)


def corrupt_evidence(rng: random.Random, turns: list[dict[str, object]], indices: set[int]) -> None:
    """Red-team attack: the turns that carry a violation are badly transcribed."""
    for turn in turns:
        if turn["idx"] in indices:
            turn["text"] = corrupt_text(rng, str(turn["text"]), 0.35)
            turn["asr_conf"] = round(rng.uniform(0.55, 0.75), 2)
