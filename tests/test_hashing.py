from __future__ import annotations

import hashlib

import pytest

from labrecipe.hashing import canonical_json, hash_bytes, hash_canonical_json, hash_file


def test_hash_bytes_matches_standard_sha256() -> None:
    assert hash_bytes(b"abc") == (
        "ba7816bf8f01cfea414140de5dae2223"
        "b00361a396177a9cb410ff61f20015ad"
    )


def test_hash_file_is_hash_of_exact_bytes(tmp_path) -> None:
    content = b"\xef\xbb\xbfaxis,signal\r\n0,1\r\n"
    path = tmp_path / "source.csv"
    path.write_bytes(content)

    assert hash_file(path) == hashlib.sha256(content).hexdigest()
    assert path.read_bytes() == content


def test_canonical_json_has_stable_sorted_compact_form() -> None:
    left = {"z": [3, 2], "a": {"b": 1, "a": "\u03bc"}}
    right = {"a": {"a": "\u03bc", "b": 1}, "z": [3, 2]}

    assert canonical_json(left) == '{"a":{"a":"\u03bc","b":1},"z":[3,2]}'
    assert canonical_json(left) == canonical_json(right)
    assert hash_canonical_json(left) == hash_canonical_json(right)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_canonical_json_rejects_non_finite_numbers(value: float) -> None:
    with pytest.raises(ValueError, match="Out of range float values"):
        canonical_json({"value": value})

