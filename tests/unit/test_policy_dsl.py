from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from tests.helpers import ROOT, policy
from voxassure.policy.compiler import compile_policy
from voxassure.policy.dsl import PolicyPack, load_pack

PACK = ROOT / "policies/rbi_recovery_2027.yaml"


def _raw() -> dict[str, object]:
    with PACK.open(encoding="utf-8") as handle:
        data: dict[str, object] = yaml.safe_load(handle)
    return data


def test_pack_loads_and_every_rule_cites_a_source() -> None:
    pack = load_pack(PACK)
    assert pack.rules
    for rule in pack.rules:
        assert rule.cite.strip()
        assert rule.applies_when.purpose


def test_unknown_keys_are_rejected() -> None:
    raw = _raw()
    rules = list(raw["rules"])  # type: ignore[call-overload]
    rules[0] = dict(rules[0], typo_field=1)
    with pytest.raises(ValidationError):
        PolicyPack.model_validate(dict(raw, rules=rules))


def test_unknown_kind_is_rejected() -> None:
    raw = _raw()
    rules = list(raw["rules"])  # type: ignore[call-overload]
    rules[0] = dict(rules[0], kind="telepathy")
    with pytest.raises(ValidationError):
        PolicyPack.model_validate(dict(raw, rules=rules))


def test_duplicate_rule_ids_are_rejected() -> None:
    raw = _raw()
    rules = list(raw["rules"])  # type: ignore[call-overload]
    with pytest.raises(ValidationError, match="duplicate rule ids"):
        PolicyPack.model_validate(dict(raw, rules=[*rules, rules[0]]))


def test_pack_hash_ignores_yaml_formatting(tmp_path: Path) -> None:
    reformatted = tmp_path / "pack.yaml"
    reformatted.write_text(yaml.safe_dump(_raw(), sort_keys=True), encoding="utf-8")
    assert load_pack(reformatted).content_hash() == load_pack(PACK).content_hash()


def test_new_rule_is_a_yaml_edit() -> None:
    raw = _raw()
    new_rule = {
        "id": "R11",
        "title": "No payment ask in reminder calls",
        "cite": "example",
        "applies_when": {"purpose": ["reminder"]},
        "severity": "minor",
        "kind": "absence",
        "forbid": ["payment_ask"],
    }
    rules = [*list(raw["rules"]), new_rule]  # type: ignore[call-overload]
    pack = PolicyPack.model_validate(dict(raw, rules=rules))
    compiled = compile_policy(pack, policy().lexicon)
    assert compiled.rule("R11") is not None
