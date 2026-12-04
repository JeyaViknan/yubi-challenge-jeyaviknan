"""Load the cue lexicon and match it against tokenised turns.

The lexicon is data (`policies/lexicon.yaml`), so adding a phrase is a YAML edit. Matching
uses a first-token index: for each token position we only try phrases that start with
that token, which keeps the cost proportional to the turn length, not the lexicon size.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from voxassure.canonical import hash_value
from voxassure.propositions.text import FuzzyVocabulary, Token, fold, fold_phrase

FUZZY_PENALTY = 0.85  # confidence multiplier when a token was matched within one edit
NEGATION_WINDOW = 3  # tokens before a phrase that are checked for a negator


class LexiconEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    speaker: Literal["agent", "customer", "any"]
    phrases: dict[str, tuple[str, ...]]
    negatable: bool = False
    confidence: float = Field(default=1.0, gt=0, le=1)
    emits: str | None = None


class LexiconSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str
    negators: tuple[str, ...] = ()
    propositions: dict[str, LexiconEntry]


@dataclass(frozen=True)
class LexMatch:
    prop: str
    span: tuple[int, int]
    confidence: float


@dataclass(frozen=True)
class _Phrase:
    prop: str  # emitted proposition name
    tokens: tuple[str, ...]
    speaker: str
    negatable: bool
    confidence: float


class Lexicon:
    def __init__(self, spec: LexiconSpec) -> None:
        self.spec = spec
        self._negators = frozenset(fold(word) for word in spec.negators)
        self._by_first: dict[str, list[_Phrase]] = {}
        vocabulary: set[str] = set()
        for name in sorted(spec.propositions):
            entry = spec.propositions[name]
            for language in sorted(entry.phrases):
                for raw in entry.phrases[language]:
                    tokens = fold_phrase(raw)
                    if not tokens:
                        continue
                    phrase = _Phrase(
                        prop=entry.emits or name,
                        tokens=tokens,
                        speaker=entry.speaker,
                        negatable=entry.negatable,
                        confidence=entry.confidence,
                    )
                    self._by_first.setdefault(tokens[0], []).append(phrase)
                    vocabulary.update(tokens)
        self._vocabulary = FuzzyVocabulary(vocabulary)

    def content_hash(self) -> str:
        return "sha256:" + hash_value(self.spec.model_dump(mode="json"))

    def match(self, tokens: list[Token], speaker: str) -> list[LexMatch]:
        """Every phrase occurrence in `tokens` that applies to `speaker`."""
        canon: list[str] = []
        corrected: list[bool] = []
        for token in tokens:
            fixed = self._vocabulary.correct(token.folded)
            canon.append(fixed if fixed is not None else token.folded)
            corrected.append(fixed is not None and fixed != token.folded)

        matches: list[LexMatch] = []
        for i, first in enumerate(canon):
            for phrase in self._by_first.get(first, []):
                if phrase.speaker not in (speaker, "any"):
                    continue
                end = i + len(phrase.tokens)
                if tuple(canon[i:end]) != phrase.tokens:
                    continue
                if phrase.negatable and self._negated(canon, i):
                    continue
                confidence = phrase.confidence
                if any(corrected[i:end]):
                    confidence *= FUZZY_PENALTY
                span = (tokens[i].start, tokens[end - 1].end)
                matches.append(LexMatch(phrase.prop, span, confidence))
        return matches

    def _negated(self, canon: list[str], start: int) -> bool:
        window = canon[max(0, start - NEGATION_WINDOW) : start]
        return any(word in self._negators for word in window)


def load_lexicon(path: Path) -> Lexicon:
    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle)
    return Lexicon(LexiconSpec.model_validate(raw))
