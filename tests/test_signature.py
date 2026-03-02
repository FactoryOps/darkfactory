"""Tests for the signature module."""

from darkfactory.signature import compute_plan_signature


def test_compute_signature_basic():
    response = {"outcome": "resolved", "actions_executed": ["a", "b"], "final_state": {"done": True}}
    result = compute_plan_signature(response, ["outcome", "actions_executed", "final_state"])
    assert result is not None
    hash_val, canonical = result
    assert len(hash_val) == 64  # SHA-256 hex
    assert '"outcome"' in canonical


def test_compute_signature_deterministic():
    response = {"outcome": "resolved", "actions_executed": ["a"], "final_state": {"x": 1}}
    r1 = compute_plan_signature(response, ["outcome", "actions_executed", "final_state"])
    r2 = compute_plan_signature(response, ["outcome", "actions_executed", "final_state"])
    assert r1 is not None and r2 is not None
    assert r1[0] == r2[0]


def test_compute_signature_key_order_independent():
    r1 = {"b": 2, "a": 1}
    r2 = {"a": 1, "b": 2}
    s1 = compute_plan_signature(r1, ["a", "b"])
    s2 = compute_plan_signature(r2, ["a", "b"])
    assert s1 is not None and s2 is not None
    assert s1[0] == s2[0]


def test_compute_signature_different_values():
    r1 = {"x": 1}
    r2 = {"x": 2}
    s1 = compute_plan_signature(r1, ["x"])
    s2 = compute_plan_signature(r2, ["x"])
    assert s1 is not None and s2 is not None
    assert s1[0] != s2[0]


def test_compute_signature_custom_fields():
    response = {"id": "abc", "name": "test", "status": "active", "extra": "ignored"}
    result = compute_plan_signature(response, ["id", "name", "status"])
    assert result is not None
    _, canonical = result
    assert '"extra"' not in canonical
    assert '"id"' in canonical


def test_compute_signature_not_dict():
    assert compute_plan_signature([1, 2, 3], ["x"]) is None
    assert compute_plan_signature("string", ["x"]) is None
    assert compute_plan_signature(None, ["x"]) is None


def test_compute_signature_missing_field():
    response = {"a": 1}
    result = compute_plan_signature(response, ["a", "missing"])
    assert result is not None
    _, canonical = result
    assert "null" in canonical
