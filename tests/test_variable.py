"""Tests for variable resolution."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from plugins.workflow_engine.variable import (
    ExecutionContext, VariableResolver, VariableResolutionError,
)


@pytest.fixture
def context():
    ctx = ExecutionContext(
        inputs={"optical_image": "/path/to/image.tif", "threshold": 0.5},
        params={"cloud_threshold": 0.30, "format": "json"},
    )
    ctx.set_step_result("cloud_seg", {"cloud_ratio": 0.25, "mask": "mask.tif"}, "success")
    ctx.set_step_result("ship_detect", {"count": 5, "features": []}, "success")
    return ctx


class TestVariableResolver:
    def test_resolve_input(self, context):
        val = VariableResolver.resolve_value("$inputs.optical_image", context)
        assert val == "/path/to/image.tif"

    def test_resolve_param(self, context):
        val = VariableResolver.resolve_value("$params.cloud_threshold", context)
        assert val == 0.30

    def test_resolve_step_output(self, context):
        val = VariableResolver.resolve_value("$cloud_seg.output.cloud_ratio", context)
        assert val == 0.25

    def test_resolve_step_status(self, context):
        val = VariableResolver.resolve_value("$cloud_seg.status", context)
        assert val == "success"

    def test_resolve_non_variable(self, context):
        val = VariableResolver.resolve_value("plain_string", context)
        assert val == "plain_string"

    def test_resolve_inputs_map(self, context):
        input_map = {
            "image": "$inputs.optical_image",
            "info": "$cloud_seg.output",
            "literal": "hello",
        }
        resolved = VariableResolver.resolve_inputs(input_map, context)
        assert resolved["image"] == "/path/to/image.tif"
        assert resolved["info"]["cloud_ratio"] == 0.25
        assert resolved["literal"] == "hello"

    def test_resolve_expression(self, context):
        expr = "$cloud_seg.output.cloud_ratio < $params.cloud_threshold"
        resolved = VariableResolver.resolve_expression(expr, context)
        assert "0.25" in resolved
        assert "0.3" in resolved

    def test_missing_step_raises(self, context):
        with pytest.raises(VariableResolutionError):
            VariableResolver.resolve_value("$nonexistent.output.x", context)

    def test_missing_key_raises(self, context):
        with pytest.raises(VariableResolutionError):
            VariableResolver.resolve_value("$inputs.nonexistent", context)
