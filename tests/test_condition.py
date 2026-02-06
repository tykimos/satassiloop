"""Tests for condition evaluation."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from plugins.workflow_engine.condition import ConditionEvaluator, ConditionEvaluationError
from plugins.workflow_engine.variable import ExecutionContext


@pytest.fixture
def context():
    ctx = ExecutionContext(
        inputs={"sar_image": None},
        params={"cloud_threshold": 0.30},
    )
    ctx.set_step_result("cloud_seg", {"cloud_ratio": 0.25, "count": 0}, "success")
    ctx.set_step_result("ship_detect", {"count": 5}, "success")
    return ctx


class TestConditionEvaluator:
    def test_less_than_true(self, context):
        result = ConditionEvaluator.evaluate(
            "$cloud_seg.output.cloud_ratio < $params.cloud_threshold", context
        )
        assert result is True

    def test_less_than_false(self, context):
        context.params["cloud_threshold"] = 0.10
        result = ConditionEvaluator.evaluate(
            "$cloud_seg.output.cloud_ratio < $params.cloud_threshold", context
        )
        assert result is False

    def test_equals_zero(self, context):
        result = ConditionEvaluator.evaluate(
            "$cloud_seg.output.count == 0", context
        )
        assert result is True

    def test_not_equals(self, context):
        result = ConditionEvaluator.evaluate(
            "$ship_detect.output.count != 0", context
        )
        assert result is True

    def test_greater_equal(self, context):
        result = ConditionEvaluator.evaluate(
            "$cloud_seg.output.cloud_ratio >= 0.20", context
        )
        assert result is True

    def test_null_check(self, context):
        result = ConditionEvaluator.evaluate(
            "$inputs.sar_image == null", context
        )
        assert result is True

    def test_logical_and(self, context):
        result = ConditionEvaluator.evaluate(
            "$cloud_seg.output.cloud_ratio < 0.30 && $ship_detect.output.count > 0", context
        )
        assert result is True

    def test_logical_or(self, context):
        result = ConditionEvaluator.evaluate(
            "$cloud_seg.output.count > 10 || $ship_detect.output.count > 0", context
        )
        assert result is True

    def test_string_comparison(self, context):
        result = ConditionEvaluator.evaluate(
            '$cloud_seg.status == "success"', context
        )
        assert result is True

    def test_invalid_expression(self, context):
        with pytest.raises(ConditionEvaluationError):
            ConditionEvaluator.evaluate("invalid expression", context)
