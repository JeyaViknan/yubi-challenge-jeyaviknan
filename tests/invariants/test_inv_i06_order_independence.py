"""I6 - shuffled or out-of-order delivery of turns and events gives the same verdict."""

from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import audit_one
from tests.strategies import calls


@given(calls(), st.randoms(use_true_random=False))
def test_inv_i06_permuted_delivery_gives_identical_verdict(call: dict[str, Any], rnd: Any) -> None:
    shuffled = dict(call)
    shuffled["turns"] = list(call["turns"])
    rnd.shuffle(shuffled["turns"])
    if call.get("events") is not None:
        shuffled["events"] = list(call["events"])
        rnd.shuffle(shuffled["events"])
    assert audit_one(shuffled) == audit_one(call)
