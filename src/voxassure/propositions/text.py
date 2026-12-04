"""Tokenising and folding transcript text.

Transcripts arrive in English, romanised Hindi (hi-en) and romanised Tamil (ta-en), with
ASR errors. Matching works on *folded* tokens so that common spelling variants of the same
spoken word compare equal:

- case is removed;
- runs of the same letter collapse ("nahii" -> "nahi", "baaki" -> "baki");
- a few romanisation variants are unified (w/v, z/j, q/k, "ph"/"f").

Every token keeps its character offsets into the original text, so any match can be
reported as an exact span of what the speaker said.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_RUN_RE = re.compile(r"(.)\1+")


@dataclass(frozen=True)
class Token:
    text: str  # original surface form
    folded: str  # normalised form used for matching
    start: int  # character offset into the original text
    end: int


def fold(word: str) -> str:
    """Normalise one word for matching (see module docstring)."""
    lowered = word.casefold()
    lowered = lowered.replace("ph", "f").replace("w", "v").replace("z", "j").replace("q", "k")
    return _RUN_RE.sub(r"\1", lowered)


def tokenize(text: str) -> list[Token]:
    """Split text into word tokens with offsets. Punctuation and symbols are dropped."""
    return [
        Token(text=m.group(0), folded=fold(m.group(0)), start=m.start(), end=m.end())
        for m in _TOKEN_RE.finditer(text)
    ]


def fold_phrase(phrase: str) -> tuple[str, ...]:
    """Fold a lexicon phrase into the token tuple it must match."""
    return tuple(token.folded for token in tokenize(phrase))


def deletions(word: str) -> set[str]:
    """All strings obtained by deleting exactly one character from `word`."""
    return {word[:i] + word[i + 1 :] for i in range(len(word))}


class FuzzyVocabulary:
    """Maps a possibly misspelled token to a known vocabulary token one edit away.

    Uses the symmetric-delete idea: a token matches a word if deleting at most one character
    from each makes them equal. That covers one insertion, deletion or substitution, and
    also one adjacent transposition ("paymnet" -> "payment"), which ASR often produces.
    Only words of at least `min_len` characters are corrected, since short words are too
    easy to confuse, and an ambiguous token (two candidate words) is left alone.
    """

    def __init__(self, vocabulary: set[str], min_len: int = 5) -> None:
        self._vocabulary = frozenset(vocabulary)
        self._min_len = min_len
        index: dict[str, set[str]] = {}
        for word in sorted(vocabulary):
            if len(word) < min_len:
                continue
            for key in {word} | deletions(word):
                index.setdefault(key, set()).add(word)
        self._index = index

    def correct(self, token: str) -> str | None:
        """Return the unique vocabulary word within distance 1, or None."""
        if token in self._vocabulary:
            return token
        if len(token) < self._min_len:
            return None
        candidates: set[str] = set()
        for key in {token} | deletions(token):
            candidates |= self._index.get(key, set())
        if len(candidates) == 1:
            return next(iter(candidates))
        return None  # ambiguous or unknown: do not guess
