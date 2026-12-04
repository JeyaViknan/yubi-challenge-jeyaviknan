"""A minimal compressed-sparse-row matrix: just what logistic regression needs."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]


@dataclass(frozen=True)
class Csr:
    data: Floats  # non-zero values, row by row
    indices: Ints  # column of each value
    indptr: Ints  # row r is data[indptr[r]:indptr[r + 1]]
    n_cols: int
    row_of: Ints  # row of each value (precomputed: both products below need it)

    @property
    def n_rows(self) -> int:
        return len(self.indptr) - 1

    @staticmethod
    def from_rows(rows: list[dict[int, float]], n_cols: int) -> Csr:
        indptr = [0]
        indices: list[int] = []
        data: list[float] = []
        for row in rows:
            for column in sorted(row):
                indices.append(column)
                data.append(row[column])
            indptr.append(len(indices))
        return Csr.build(
            np.asarray(data, dtype=np.float64),
            np.asarray(indices, dtype=np.int64),
            np.asarray(indptr, dtype=np.int64),
            n_cols,
        )

    @staticmethod
    def build(data: Floats, indices: Ints, indptr: Ints, n_cols: int) -> Csr:
        row_of = np.repeat(np.arange(len(indptr) - 1, dtype=np.int64), np.diff(indptr))
        return Csr(data, indices, indptr, n_cols, row_of)

    def dot(self, weights: Floats) -> Floats:
        """X @ w, one value per row (empty rows give 0)."""
        if self.n_rows == 0:
            return np.zeros(0)
        products = np.append(self.data * weights[self.indices], 0.0)
        starts = np.minimum(self.indptr[:-1], len(products) - 1)
        sums = np.add.reduceat(products, starts)
        sums[self.indptr[1:] == self.indptr[:-1]] = 0.0  # reduceat gives a value for empty rows
        out: Floats = sums
        return out

    def tdot(self, values: Floats) -> Floats:
        """X.T @ v, one value per column."""
        per_value = self.data * values[self.row_of]
        return np.bincount(self.indices, weights=per_value, minlength=self.n_cols)

    def take_rows(self, rows: Ints) -> Csr:
        """A new matrix made of the given rows, in the given order."""
        starts = self.indptr[rows]
        lengths = self.indptr[rows + 1] - starts
        indptr = np.concatenate(([0], np.cumsum(lengths))).astype(np.int64)
        # Position of every kept value in the source arrays.
        offsets = np.repeat(starts - indptr[:-1], lengths)
        positions = offsets + np.arange(int(indptr[-1]), dtype=np.int64)
        return Csr.build(self.data[positions], self.indices[positions], indptr, self.n_cols)
