"""L2-regularised, class-balanced logistic regression trained by full-batch gradient descent.

Deterministic: no random initialisation, no shuffling, a fixed number of steps. Classes are
weighted so positives and negatives contribute equally ("balanced"), because violations
are rare. Nesterov momentum keeps the step count small.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from voxassure.fuzzy.sparse import Csr, Floats


@dataclass(frozen=True)
class LogisticModel:
    weights: Floats
    bias: float

    def decision(self, x: Csr) -> Floats:
        return x.dot(self.weights) + self.bias

    def probability(self, x: Csr) -> Floats:
        return _sigmoid(self.decision(x))


def _sigmoid(z: Floats) -> Floats:
    out: Floats = 1.0 / (1.0 + np.exp(-np.clip(z, -35.0, 35.0)))
    return out


def train_logistic(
    x: Csr, y: Floats, l2: float = 1e-4, steps: int = 300, learning_rate: float = 2.0
) -> LogisticModel:
    n = x.n_rows
    positives = float(y.sum())
    negatives = float(n - positives)
    if positives == 0 or negatives == 0:
        raise ValueError("training data needs both classes")
    sample_weight = np.where(y > 0, n / (2 * positives), n / (2 * negatives)) / n
    w = np.zeros(x.n_cols)
    b = 0.0
    w_prev = w.copy()
    b_prev = b
    for step in range(steps):
        momentum = step / (step + 3)
        w_look = w + momentum * (w - w_prev)
        b_look = b + momentum * (b - b_prev)
        residual = (_sigmoid(x.dot(w_look) + b_look) - y) * sample_weight
        grad_w = x.tdot(residual) + l2 * w_look
        grad_b = float(residual.sum())
        w_prev, b_prev = w, b
        w = w_look - learning_rate * grad_w
        b = b_look - learning_rate * grad_b
    return LogisticModel(w, b)
