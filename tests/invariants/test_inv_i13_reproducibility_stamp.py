"""I13 - every verdict carries policy_pack_hash, auditor_version and input_hash."""

import re
from typing import Any

from hypothesis import given

from tests.helpers import audit_one, policy
from tests.strategies import calls
from voxassure import __version__

HASH = re.compile(r"^sha256:[0-9a-f]{64}$")


@given(calls())
def test_inv_i13_every_verdict_is_stamped(call: dict[str, Any]) -> None:
    verdict = audit_one(call)
    assert HASH.match(verdict.policy_pack_hash)
    assert verdict.policy_pack_hash == policy().policy_hash
    assert HASH.match(verdict.input_hash)
    assert verdict.auditor_version == __version__


def test_inv_i13_pack_hash_changes_when_a_rule_changes() -> None:
    pack = policy().pack
    edited = pack.model_copy(update={"version": pack.version + "-edit"})
    assert edited.content_hash() != pack.content_hash()
