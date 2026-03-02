"""Tests for patch path safety validation (Fix #3)."""

from darkfactory.controllers.repair_loop import _patch_path_is_unsafe


class TestPatchPathSafety:
    def test_normal_path_safe(self):
        assert _patch_path_is_unsafe("src/main.py") is None

    def test_nested_path_safe(self):
        assert _patch_path_is_unsafe("crates/api/src/handler.rs") is None

    def test_absolute_path_rejected(self):
        result = _patch_path_is_unsafe("/etc/passwd")
        assert result is not None
        assert "absolute" in result

    def test_absolute_path_deep_rejected(self):
        result = _patch_path_is_unsafe("/Users/someone/projects/src/main.py")
        assert result is not None
        assert "absolute" in result

    def test_traversal_rejected(self):
        result = _patch_path_is_unsafe("../../etc/passwd")
        assert result is not None
        assert "traversal" in result

    def test_traversal_mid_path_rejected(self):
        result = _patch_path_is_unsafe("src/../../secrets/key.pem")
        assert result is not None
        assert "traversal" in result

    def test_dotdot_in_filename_allowed(self):
        # "file..name.py" should NOT be rejected — ".." must be a path segment
        assert _patch_path_is_unsafe("src/file..name.py") is None

    def test_protected_spec_rejected(self):
        result = _patch_path_is_unsafe("spec/system.md")
        assert result is not None
        assert "protected" in result

    def test_protected_factory_spec_rejected(self):
        result = _patch_path_is_unsafe("factory/spec/acceptance.md")
        assert result is not None
        assert "protected" in result

    def test_protected_inputs_rejected(self):
        result = _patch_path_is_unsafe("inputs/scenario_pack.defaults.json")
        assert result is not None
        assert "protected" in result

    def test_protected_runs_rejected(self):
        result = _patch_path_is_unsafe("runs/20240101/summary.json")
        assert result is not None
        assert "protected" in result

    def test_holdout_rejected(self):
        result = _patch_path_is_unsafe("factory/inputs/holdout/pack.json")
        assert result is not None
        assert "holdout" in result

    def test_application_code_allowed(self):
        assert _patch_path_is_unsafe("src/api/handlers/resolve.rs") is None
        assert _patch_path_is_unsafe("app/models/product.py") is None
        assert _patch_path_is_unsafe("Cargo.toml") is None
