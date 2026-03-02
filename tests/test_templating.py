"""Tests for the templating module."""

from darkfactory.http_client import StepResponse
from darkfactory.templating import render_json_templates, render_template, resolve_dotted_path


def test_render_template_simple():
    responses = [
        StepResponse(status=200, json_body={"session_id": "abc-123", "name": "test"}, body_text="", headers={}),
    ]
    result = render_template("/api/sessions/{{steps.0.session_id}}/resume", responses)
    assert result == "/api/sessions/abc-123/resume"


def test_render_template_nested_path():
    responses = [
        StepResponse(status=200, json_body={"data": {"user": {"id": "u42"}}}, body_text="", headers={}),
    ]
    result = render_template("/api/users/{{steps.0.data.user.id}}", responses)
    assert result == "/api/users/u42"


def test_render_template_missing_step():
    responses = []
    result = render_template("/api/items/{{steps.0.id}}", responses)
    assert result == "/api/items/"


def test_render_template_no_placeholders():
    result = render_template("/api/health", [])
    assert result == "/api/health"


def test_render_template_numeric_value():
    responses = [
        StepResponse(status=200, json_body={"count": 42}, body_text="", headers={}),
    ]
    result = render_template("count={{steps.0.count}}", responses)
    assert result == "count=42"


def test_render_json_templates():
    responses = [
        StepResponse(status=201, json_body={"id": "item-1"}, body_text="", headers={}),
    ]
    value = {"item_id": "{{steps.0.id}}", "nested": {"ref": "{{steps.0.id}}"}, "list": ["{{steps.0.id}}"]}
    result = render_json_templates(value, responses)
    assert result == {"item_id": "item-1", "nested": {"ref": "item-1"}, "list": ["item-1"]}


def test_render_json_templates_non_string():
    result = render_json_templates(42, [])
    assert result == 42


def test_resolve_dotted_path_simple():
    data = {"a": {"b": {"c": "deep"}}}
    assert resolve_dotted_path(data, "a.b.c") == "deep"


def test_resolve_dotted_path_missing():
    data = {"a": {"b": 1}}
    assert resolve_dotted_path(data, "a.x.y") is None


def test_resolve_dotted_path_top_level():
    data = {"name": "test"}
    assert resolve_dotted_path(data, "name") == "test"
