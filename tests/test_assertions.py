"""Tests for the assertions module."""

from darkfactory.assertions import (
    eval_assert,
    eval_headers_contain,
    eval_json_compare,
    eval_json_contains,
    eval_json_has_keys,
    eval_status,
)
from darkfactory.http_client import StepResponse


def _resp(status=200, json_body=None, headers=None):
    return StepResponse(
        status=status,
        json_body=json_body,
        body_text="" if json_body is None else str(json_body),
        headers=headers or {},
    )


class TestStatusAssertion:
    def test_pass(self):
        assert eval_status({"status": 200}, _resp(200), "s1")

    def test_fail(self):
        assert not eval_status({"status": 200}, _resp(404), "s1")


class TestJsonHasKeys:
    def test_pass(self):
        assert eval_json_has_keys(
            {"json_has_keys": ["id", "name"]},
            _resp(json_body={"id": 1, "name": "x", "extra": True}),
            "s1",
        )

    def test_missing_key(self):
        assert not eval_json_has_keys(
            {"json_has_keys": ["id", "missing"]},
            _resp(json_body={"id": 1}),
            "s1",
        )

    def test_not_object(self):
        assert not eval_json_has_keys(
            {"json_has_keys": ["id"]},
            _resp(json_body=[1, 2, 3]),
            "s1",
        )


class TestJsonContains:
    def test_exact_match(self):
        assert eval_json_contains(
            {"json_contains": {"status": "active"}},
            _resp(json_body={"status": "active"}),
            "s1",
        )

    def test_substring_match(self):
        assert eval_json_contains(
            {"json_contains": {"message": "Hello"}},
            _resp(json_body={"message": "Hello World"}),
            "s1",
        )

    def test_dotted_path(self):
        assert eval_json_contains(
            {"json_contains": {"data.name": "test"}},
            _resp(json_body={"data": {"name": "test"}}),
            "s1",
        )

    def test_array_subset(self):
        assert eval_json_contains(
            {"json_contains": {"tags": ["a", "b"]}},
            _resp(json_body={"tags": ["a", "b", "c"]}),
            "s1",
        )

    def test_mismatch(self):
        assert not eval_json_contains(
            {"json_contains": {"status": "deleted"}},
            _resp(json_body={"status": "active"}),
            "s1",
        )

    def test_path_not_found(self):
        assert not eval_json_contains(
            {"json_contains": {"missing.path": "x"}},
            _resp(json_body={"other": 1}),
            "s1",
        )


class TestJsonCompare:
    def test_lte_pass(self):
        assert eval_json_compare(
            {"json_compare": {"duration_ms": {"lte": 5000}}},
            _resp(json_body={"duration_ms": 123}),
            "s1",
        )

    def test_lte_fail(self):
        assert not eval_json_compare(
            {"json_compare": {"duration_ms": {"lte": 100}}},
            _resp(json_body={"duration_ms": 200}),
            "s1",
        )

    def test_gte_pass(self):
        assert eval_json_compare(
            {"json_compare": {"count": {"gte": 1}}},
            _resp(json_body={"count": 5}),
            "s1",
        )

    def test_eq_pass(self):
        assert eval_json_compare(
            {"json_compare": {"total": {"eq": 42}}},
            _resp(json_body={"total": 42}),
            "s1",
        )

    def test_not_numeric(self):
        assert not eval_json_compare(
            {"json_compare": {"name": {"gte": 1}}},
            _resp(json_body={"name": "text"}),
            "s1",
        )


class TestHeadersContain:
    def test_pass(self):
        assert eval_headers_contain(
            {"headers_contain": {"Content-Type": "application/json"}},
            _resp(headers={"content-type": "application/json; charset=utf-8"}),
            "s1",
        )

    def test_case_insensitive(self):
        assert eval_headers_contain(
            {"headers_contain": {"content-type": "json"}},
            _resp(headers={"Content-Type": "application/json"}),
            "s1",
        )

    def test_missing_header(self):
        assert not eval_headers_contain(
            {"headers_contain": {"X-Custom": "value"}},
            _resp(headers={"Content-Type": "text/plain"}),
            "s1",
        )


class TestEvalAssert:
    def test_unknown_assertion_type(self):
        assert not eval_assert({"unknown_thing": True}, _resp(), "s1")

    def test_runner_handled_passthrough(self):
        # Runner-handled assertions return True from eval_assert
        assert eval_assert({"deterministic": {"compare": ["id"]}}, _resp(), "s1")
        assert eval_assert({"plan_signature_stable_across_runs": True}, _resp(), "s1")
        assert eval_assert({"baseline_plan_signature": True}, _resp(), "s1")

    def test_step_assert(self):
        step_responses = [
            _resp(status=201, json_body={"id": "new-1"}),
            _resp(status=200, json_body={"id": "new-1", "name": "test"}),
        ]
        assertion = {
            "step": 0,
            "step_assert": [
                {"status": 201},
                {"json_has_keys": ["id"]},
            ],
        }
        assert eval_assert(assertion, step_responses[1], "s1", step_responses=step_responses)

    def test_step_assert_fail(self):
        step_responses = [
            _resp(status=404, json_body={"error": "not found"}),
        ]
        assertion = {
            "step": 0,
            "step_assert": [{"status": 200}],
        }
        assert not eval_assert(assertion, step_responses[0], "s1", step_responses=step_responses)
