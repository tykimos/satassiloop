"""Condition evaluator for workflow branching.

Evaluates expressions like:
  "$cloud_seg.output.cloud_ratio < 0.30"
  "$ship_detect.output.count == 0"
  "$inputs.sar_image == null"

Security: NO eval() or exec(). Only whitelisted operators on resolved values.
"""
from __future__ import annotations

import logging
import operator
import re
from typing import Any

from plugins.workflow_engine.variable import ExecutionContext, VariableResolver

logger = logging.getLogger(__name__)

# Whitelisted operators
OPERATORS = {
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "==": operator.eq,
    "!=": operator.ne,
}

# Pattern: value operator value, with optional && / || chaining
COMPARISON_PATTERN = re.compile(
    r'^\s*(.+?)\s+(==|!=|<=|>=|<|>)\s+(.+?)\s*$'
)

LOGICAL_SPLIT = re.compile(r'\s*(&&|\|\|)\s*')


class ConditionEvaluationError(Exception):
    """Raised when a condition expression cannot be evaluated."""


class ConditionEvaluator:
    """Evaluate condition expressions safely without eval()."""

    @staticmethod
    def evaluate(expression: str, context: ExecutionContext) -> bool:
        """Evaluate a condition expression and return True/False.

        Supports:
          - Simple comparisons: "$a.output.x < 0.3"
          - Null checks: "$inputs.sar_image == null"
          - Logical AND/OR: "$a < 0.3 && $b > 0.5"
        """
        # First resolve all variables in the expression
        resolved = VariableResolver.resolve_expression(expression, context)
        logger.debug(f"Condition resolved: '{expression}' -> '{resolved}'")

        # Split by logical operators
        parts = LOGICAL_SPLIT.split(resolved)

        if len(parts) == 1:
            return ConditionEvaluator._evaluate_comparison(parts[0])

        # Evaluate chained logical expressions
        result = ConditionEvaluator._evaluate_comparison(parts[0])
        i = 1
        while i < len(parts) - 1:
            logical_op = parts[i]
            next_result = ConditionEvaluator._evaluate_comparison(parts[i + 1])
            if logical_op == "&&":
                result = result and next_result
            elif logical_op == "||":
                result = result or next_result
            i += 2

        return result

    @staticmethod
    def _evaluate_comparison(expr: str) -> bool:
        """Evaluate a single comparison expression."""
        expr = expr.strip()
        match = COMPARISON_PATTERN.match(expr)
        if not match:
            raise ConditionEvaluationError(
                f"Invalid comparison expression: '{expr}'"
            )

        left_str, op_str, right_str = match.groups()
        left = ConditionEvaluator._parse_value(left_str.strip())
        right = ConditionEvaluator._parse_value(right_str.strip())
        op_func = OPERATORS.get(op_str)
        if not op_func:
            raise ConditionEvaluationError(f"Unknown operator: '{op_str}'")

        try:
            return op_func(left, right)
        except TypeError as e:
            raise ConditionEvaluationError(
                f"Cannot compare {type(left).__name__} {op_str} {type(right).__name__}: {e}"
            )

    @staticmethod
    def _parse_value(value_str: str) -> Any:
        """Parse a string token into a typed Python value."""
        # null
        if value_str == "null" or value_str == "None":
            return None
        # boolean
        if value_str == "true" or value_str == "True":
            return True
        if value_str == "false" or value_str == "False":
            return False
        # quoted string
        if (value_str.startswith('"') and value_str.endswith('"')) or \
           (value_str.startswith("'") and value_str.endswith("'")):
            return value_str[1:-1]
        # numeric
        try:
            if "." in value_str:
                return float(value_str)
            return int(value_str)
        except ValueError:
            pass
        # Unresolved variable reference or raw string
        return value_str
