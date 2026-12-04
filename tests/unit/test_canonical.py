from decimal import Decimal
from pathlib import Path

import pytest

from voxassure.canonical import canonical_json, hash_file, hash_value, sha256_hex, write_jsonl


def test_keys_are_sorted_and_separators_fixed() -> None:
    assert canonical_json({"b": 1, "a": [1, 2]}) == '{"a":[1,2],"b":1}'


def test_unicode_is_kept_raw() -> None:
    assert canonical_json({"t": "₹12,540 बकाया"}) == '{"t":"₹12,540 बकाया"}'


def test_decimal_is_normalised() -> None:
    assert canonical_json(Decimal("12540.00")) == '"12540"'
    assert canonical_json(Decimal("0.50")) == '"0.5"'


def test_sets_are_sorted() -> None:
    assert canonical_json({"s": {"R3", "R1"}}) == '{"s":["R1","R3"]}'


def test_nan_is_rejected() -> None:
    with pytest.raises(ValueError, match="Out of range"):
        canonical_json(float("nan"))


def test_unknown_types_are_rejected() -> None:
    with pytest.raises(TypeError, match="not JSON serialisable"):
        canonical_json(object())


def test_hash_is_independent_of_key_order() -> None:
    assert hash_value({"a": 1, "b": 2}) == hash_value({"b": 2, "a": 1})


def test_sha256_known_vector() -> None:
    assert sha256_hex("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_write_jsonl_and_hash_file(tmp_path: Path) -> None:
    path = tmp_path / "x.jsonl"
    write_jsonl(path, [{"b": 1, "a": 2}, {"c": 3}])
    assert path.read_text(encoding="utf-8") == '{"a":2,"b":1}\n{"c":3}\n'
    assert hash_file(path) == sha256_hex('{"a":2,"b":1}\n{"c":3}\n')
