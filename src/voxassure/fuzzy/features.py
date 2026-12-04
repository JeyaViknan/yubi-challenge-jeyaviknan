"""TF-IDF features over folded words, word pairs and character n-grams, plus T1 cues.

The input is the agent turn and, as a small context window, the customer turn before it
(its words only, prefixed "p:"): "your brother?" before "yes, we will call him" matters.

Folding (see propositions.text.fold) makes "dhamki"/"dhamkee" and "waive"/"vaive" share
features, and character n-grams carry over to spellings the training data never had.
Feature names are assigned column numbers in sorted order, never via `hash()`, so the
matrix is the same in every process.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise

from voxassure.fuzzy.sparse import Csr
from voxassure.propositions.text import fold, tokenize

CHAR_NGRAMS = (3, 4, 5)
# Negators in en / hi-en / ta-en, folded.
NEGATORS = frozenset(
    fold(word)
    for word in ("not", "never", "no", "dont", "won't", "nobody", "nahi", "nahin", "mat",
                 "kabhi", "illa", "illai", "maattom", "maatten", "vendam", "kidaiyaadhu")
)  # fmt: skip
# Words that start a new clause: a negator does not reach past them ("agar tum nahi
# uthaoge" negates the condition, not the threat before it).
CLAUSE_BREAKS = frozenset(
    fold(word)
    for word in ("if", "unless", "until", "but", "else", "otherwise", "because", "so",
                 "agar", "to", "toh", "warna", "lekin", "ki", "kyunki", "illana", "aana")
)  # fmt: skip
_PUNCTUATION = frozenset(".,;:!?")
# Generated and real calls repeat the same lines many times; feature names are a pure
# function of the text, so they are computed once per distinct text.
TERM_CACHE_SIZE = 1 << 16


def _clauses(text: str) -> list[list[str]]:
    """Folded words grouped into clauses (split at punctuation and clause-break words)."""
    clauses: list[list[str]] = [[]]
    previous_end = 0
    for token in tokenize(text):
        gap = text[previous_end : token.start]
        if clauses[-1] and (any(ch in _PUNCTUATION for ch in gap) or token.folded in CLAUSE_BREAKS):
            clauses.append([])
        clauses[-1].append(token.folded)
        previous_end = token.end
    return [clause for clause in clauses if clause]


@lru_cache(maxsize=TERM_CACHE_SIZE)
def terms(text: str) -> tuple[str, ...]:
    """Feature names of one turn.

    A clause that contains a negator is negation-marked: its words and word pairs get an
    "n:" / "nb:" prefix instead of "w:" / "b:", and add no character n-grams. Hindi and
    Tamil put the negator after the object ("ghar walon ko kabhi nahi batayenge"), so
    the whole clause is marked, not only the words after the negator. Without this, a
    reassurance ("we will never call your family") shares almost every feature with
    the threat it denies.
    """
    found: list[str] = []
    for clause in _clauses(text):
        negated = any(word in NEGATORS for word in clause)
        word_prefix, pair_prefix = ("n:", "nb:") if negated else ("w:", "b:")
        found += [word_prefix + word for word in clause]
        found += [f"{pair_prefix}{a}_{b}" for a, b in pairwise(clause)]
        if negated:
            continue
        for word in clause:
            padded = f"<{word}>"
            for n in CHAR_NGRAMS:
                found += [f"c:{padded[i : i + n]}" for i in range(len(padded) - n + 1)]
    return tuple(found)


@lru_cache(maxsize=TERM_CACHE_SIZE)
def context_terms(context: str) -> tuple[str, ...]:
    """Feature names of the previous customer turn: its folded words only."""
    return tuple(f"p:{token.folded}" for token in tokenize(context))


def all_terms(text: str, context: str) -> tuple[str, ...]:
    return terms(text) + context_terms(context)


@dataclass(frozen=True)
class Vectorizer:
    vocabulary: dict[str, int]
    idf: tuple[float, ...]
    cue_names: tuple[str, ...]  # T1 cue propositions appended as extra columns

    @property
    def n_features(self) -> int:
        return len(self.vocabulary) + len(self.cue_names)

    @staticmethod
    def fit(
        texts: list[str], contexts: list[str], cue_names: tuple[str, ...], min_df: int = 2
    ) -> Vectorizer:
        document_frequency: Counter[str] = Counter()
        for text, context in zip(texts, contexts, strict=True):
            document_frequency.update(set(all_terms(text, context)))
        kept = sorted(term for term, df in document_frequency.items() if df >= min_df)
        vocabulary = {term: column for column, term in enumerate(kept)}
        n = len(texts)
        idf = tuple(math.log((1 + n) / (1 + document_frequency[term])) + 1 for term in kept)
        return Vectorizer(vocabulary, idf, cue_names)

    def row(self, text: str, context: str, cues: dict[str, float]) -> dict[int, float]:
        counts: Counter[int] = Counter()
        for term in all_terms(text, context):
            column = self.vocabulary.get(term)
            if column is not None:
                counts[column] += 1
        row = {c: (1.0 + math.log(tf)) * self.idf[c] for c, tf in counts.items()}
        norm = math.sqrt(sum(value * value for value in row.values()))
        if norm > 0:
            row = {c: value / norm for c, value in row.items()}
        base = len(self.vocabulary)
        for k, name in enumerate(self.cue_names):
            value = cues.get(name, 0.0)
            if value > 0:
                row[base + k] = value
        return row

    def transform(self, texts: list[str], contexts: list[str], cues: list[dict[str, float]]) -> Csr:
        """One row per turn. Repeated (text, context, cues) give the same row, so each
        distinct one is computed once (rows are only read afterwards)."""
        rows: list[dict[int, float]] = []
        done: dict[tuple[str, str, tuple[tuple[str, float], ...]], dict[int, float]] = {}
        for text, context, cue in zip(texts, contexts, cues, strict=True):
            key = (text, context, tuple(sorted(cue.items())))
            if key not in done:
                done[key] = self.row(text, context, cue)
            rows.append(done[key])
        return Csr.from_rows(rows, self.n_features)
