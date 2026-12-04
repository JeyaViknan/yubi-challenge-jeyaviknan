"""Train and apply the T2 classifiers and their conformal thresholds.

Training happens when the policy is compiled, from dev-family data generated in memory
(fixed seeds), so a run needs no model file and no network, and every run trains the same
model. Calibration uses a second dev data set with a different seed, never the data being
audited.

Calibration is leave-one-family-out: each calibration turn is scored by a model trained
without its template family. Plain split conformal on dev data is degenerate here (the
dev templates separate perfectly, so every positive scores ~1 and every negative ~0),
while the question that matters is how the model scores phrasing it has never seen.
Out-of-family scores answer that, so the thresholds hold for "a new family like the dev
families" rather than "another sample of the same templates".
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from voxassure.canonical import hash_value
from voxassure.fuzzy.conformal import lower_threshold, upper_threshold
from voxassure.fuzzy.features import Vectorizer
from voxassure.fuzzy.logreg import LogisticModel, train_logistic
from voxassure.fuzzy.sparse import Csr
from voxassure.gen.training import CALIBRATION_SEED, TRAIN_SEED, TrainingTurn, training_turns
from voxassure.policy.dsl import FuzzyRule
from voxassure.propositions.lexicon import Lexicon
from voxassure.propositions.text import tokenize

TRAIN_CALLS = 2000
CALIBRATION_CALLS = 2000
MAX_TRAIN_NEGATIVES = 3000  # every k-th clean turn; class weights restore the balance
STEPS = 100
L2 = 1e-4
FAIL_FLOOR = 0.5  # an automatic FAIL also needs the classifier to favour "violation"
SCORE_DECIMALS = 6  # scores are rounded so tiny float differences cannot flip a verdict


@dataclass(frozen=True)
class CalibrationScore:
    """One calibration turn, scored by a model trained without its family."""

    score: float
    violation: bool
    call_id: str
    purpose: str


@dataclass(frozen=True)
class RuleModel:
    rule_id: str
    model: LogisticModel
    tau_lo: float  # conformal: below it, at most alpha of (new-family) violations
    tau_hi: float  # conformal: at or above it, at most beta of (new-family) clean turns
    calibration_positives: int
    calibration_negatives: int
    # Kept for the report's cost-recall and reliability curves (fuzzy/curves.py).
    calibration: tuple[CalibrationScore, ...] = ()

    @property
    def fail_at(self) -> float:
        return max(self.tau_hi, FAIL_FLOOR)

    @property
    def clear_below(self) -> float:
        """Scores below this are cleared; never above fail_at, so the bands do not overlap."""
        return min(self.tau_lo, self.fail_at)


@dataclass(frozen=True)
class Cascade:
    vectorizer: Vectorizer
    models: dict[str, RuleModel]
    fingerprint: str

    @property
    def cue_names(self) -> tuple[str, ...]:
        return self.vectorizer.cue_names

    def score(self, rule_id: str, text: str, context: str, cues: dict[str, float]) -> float:
        """T2 probability that the agent turn `text` violates the rule; `context` is the
        customer turn before it."""
        x = Csr.from_rows([self.vectorizer.row(text, context, cues)], self.vectorizer.n_features)
        probability = float(self.models[rule_id].model.probability(x)[0])
        return round(probability, SCORE_DECIMALS)


def cue_scores(lexicon: Lexicon, text: str, names: tuple[str, ...]) -> dict[str, float]:
    """T1: the strongest match of each cue proposition in an agent turn."""
    scores: dict[str, float] = {}
    for match in lexicon.match(tokenize(text), "agent"):
        if match.prop in names:
            scores[match.prop] = max(scores.get(match.prop, 0.0), match.confidence)
    return scores


def _matrix(vectorizer: Vectorizer, lexicon: Lexicon, turns: list[TrainingTurn]) -> Csr:
    texts = [turn.text for turn in turns]
    contexts = [turn.context for turn in turns]
    by_text: dict[str, dict[str, float]] = {}
    for text in texts:
        if text not in by_text:
            by_text[text] = cue_scores(lexicon, text, vectorizer.cue_names)
    cues = [by_text[text] for text in texts]
    return vectorizer.transform(texts, contexts, cues)


def _fit(x: Csr, turns: list[TrainingTurn], rule_id: str, rows: list[int]) -> LogisticModel:
    """Train on the given rows: every positive, and every k-th negative."""
    positives = [i for i in rows if rule_id in turns[i].labels]
    negatives = [i for i in rows if rule_id not in turns[i].labels]
    stride = max(1, len(negatives) // MAX_TRAIN_NEGATIVES)
    chosen = np.asarray(sorted(positives + negatives[::stride]), dtype=np.int64)
    y = np.asarray([1.0 if rule_id in turns[i].labels else 0.0 for i in chosen])
    return train_logistic(x.take_rows(chosen), y, l2=L2, steps=STEPS)


def _scores(model: LogisticModel, x: Csr) -> list[float]:
    return [round(float(s), SCORE_DECIMALS) for s in model.probability(x)]


# Trained cascades by input, for this process only. Training is a pure function of the
# rules, the lexicon and the constants above, so a second compile of the same pack (tests,
# `with_judge`, the CLI after a library call) can reuse the first result.
_TRAINED: dict[str, Cascade] = {}


def train_cascade(rules: list[FuzzyRule], lexicon: Lexicon) -> Cascade:
    key = hash_value(
        {
            "rules": [rule.model_dump(mode="json") for rule in sorted(rules, key=lambda r: r.id)],
            "lexicon": lexicon.content_hash(),
        }
    )
    cached = _TRAINED.get(key)
    if cached is None:
        cached = _train(rules, lexicon)
        _TRAINED[key] = cached
    return cached


def _train(rules: list[FuzzyRule], lexicon: Lexicon) -> Cascade:
    cue_names = tuple(sorted({cue for rule in rules for cue in rule.cues}))
    train = training_turns(TRAIN_SEED, TRAIN_CALLS)
    calibration = training_turns(CALIBRATION_SEED, CALIBRATION_CALLS)
    vectorizer = Vectorizer.fit(
        [turn.text for turn in train], [turn.context for turn in train], cue_names
    )
    x_train = _matrix(vectorizer, lexicon, train)
    x_cal = _matrix(vectorizer, lexicon, calibration)
    families = sorted({turn.family for turn in train})

    models: dict[str, RuleModel] = {}
    for rule in sorted(rules, key=lambda r: r.id):
        positives: list[float] = []
        negatives: list[float] = []
        scored: list[CalibrationScore] = []
        for family in families:
            fold_rows = [i for i, turn in enumerate(train) if turn.family != family]
            fold_model = _fit(x_train, train, rule.id, fold_rows)
            held = [i for i, turn in enumerate(calibration) if turn.family == family]
            scores = _scores(fold_model, x_cal.take_rows(np.asarray(held, dtype=np.int64)))
            for i, score in zip(held, scores, strict=True):
                turn = calibration[i]
                violation = rule.id in turn.labels
                (positives if violation else negatives).append(score)
                scored.append(CalibrationScore(score, violation, turn.call_id, turn.purpose))
        final = _fit(x_train, train, rule.id, list(range(len(train))))
        models[rule.id] = RuleModel(
            rule_id=rule.id,
            model=final,
            tau_lo=lower_threshold(positives, rule.alpha),
            tau_hi=upper_threshold(negatives, rule.beta),
            calibration_positives=len(positives),
            calibration_negatives=len(negatives),
            calibration=tuple(scored),
        )
    fingerprint = "sha256:" + hash_value(
        {
            "config": [TRAIN_SEED, TRAIN_CALLS, CALIBRATION_SEED, CALIBRATION_CALLS,
                       MAX_TRAIN_NEGATIVES, STEPS, L2, FAIL_FLOOR],
            "thresholds": {r: [m.tau_lo, m.tau_hi] for r, m in sorted(models.items())},
            "features": vectorizer.n_features,
        }
    )  # fmt: skip
    return Cascade(vectorizer, models, fingerprint)
