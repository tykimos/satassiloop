"""Variable reference resolver for workflow step data binding.

Resolves $-prefixed references like:
  $inputs.field          -> workflow input values
  $params.field          -> workflow/step parameters
  $step_id.output.field  -> output from a previous step
  $step_id.status        -> execution status of a previous step
"""
from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

VARIABLE_PATTERN = re.compile(r"\$([a-zA-Z_][a-zA-Z0-9_.]*)")


class VariableResolutionError(Exception):
    """Raised when a variable reference cannot be resolved."""


class ExecutionContext:
    """Holds all resolvable data during workflow execution."""

    def __init__(
        self,
        inputs: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ):
        self.inputs = inputs or {}
        self.params = params or {}
        self._step_outputs: dict[str, dict[str, Any]] = {}
        self._step_statuses: dict[str, str] = {}

    def set_step_result(self, step_id: str, output: dict[str, Any], status: str) -> None:
        """Record a step's output and status for future reference."""
        self._step_outputs[step_id] = output
        self._step_statuses[step_id] = status

    def get_step_output(self, step_id: str) -> dict[str, Any]:
        """Get a step's output."""
        if step_id not in self._step_outputs:
            raise VariableResolutionError(f"No output for step '{step_id}'")
        return self._step_outputs[step_id]

    def get_step_status(self, step_id: str) -> str:
        """Get a step's status."""
        return self._step_statuses.get(step_id, "pending")


class VariableResolver:
    """Resolves $variable references in step inputs and expressions."""

    @staticmethod
    def resolve_value(ref: str, context: ExecutionContext) -> Any:
        """Resolve a single $-prefixed reference to its actual value.

        Examples:
            $inputs.optical_image -> context.inputs["optical_image"]
            $params.cloud_threshold -> context.params["cloud_threshold"]
            $cloud_seg.output.cloud_ratio -> context._step_outputs["cloud_seg"]["cloud_ratio"]
            $cloud_seg.status -> context._step_statuses["cloud_seg"]
        """
        if not isinstance(ref, str) or not ref.startswith("$"):
            return ref

        path = ref.lstrip("$").split(".")
        if not path:
            raise VariableResolutionError(f"Empty variable reference: {ref}")

        root = path[0]

        if root == "inputs":
            return VariableResolver._navigate(context.inputs, path[1:], ref)
        elif root == "params":
            return VariableResolver._navigate(context.params, path[1:], ref)
        else:
            # Assume it's a step_id reference
            step_id = root
            if len(path) < 2:
                raise VariableResolutionError(
                    f"Step reference must have at least 2 parts: {ref}"
                )
            accessor = path[1]
            if accessor == "output":
                output = context.get_step_output(step_id)
                return VariableResolver._navigate(output, path[2:], ref)
            elif accessor == "status":
                return context.get_step_status(step_id)
            else:
                # Try as direct output field
                output = context.get_step_output(step_id)
                return VariableResolver._navigate(output, path[1:], ref)

    @staticmethod
    def _navigate(data: Any, path: list[str], original_ref: str) -> Any:
        """Navigate nested dict/list by path segments."""
        current = data
        for segment in path:
            if isinstance(current, dict):
                if segment in current:
                    current = current[segment]
                else:
                    raise VariableResolutionError(
                        f"Key '{segment}' not found in {original_ref}"
                    )
            elif isinstance(current, (list, tuple)):
                try:
                    idx = int(segment)
                    current = current[idx]
                except (ValueError, IndexError):
                    raise VariableResolutionError(
                        f"Invalid index '{segment}' in {original_ref}"
                    )
            else:
                raise VariableResolutionError(
                    f"Cannot navigate into {type(current).__name__} at '{segment}' in {original_ref}"
                )
        return current

    @staticmethod
    def resolve_inputs(
        input_map: dict[str, str], context: ExecutionContext
    ) -> dict[str, Any]:
        """Resolve all $-references in a step's input mapping."""
        resolved = {}
        for key, ref in input_map.items():
            if isinstance(ref, str) and ref.startswith("$"):
                resolved[key] = VariableResolver.resolve_value(ref, context)
            else:
                resolved[key] = ref
        return resolved

    @staticmethod
    def resolve_expression(expression: str, context: ExecutionContext) -> str:
        """Resolve all $-references within an expression string.

        Replaces each $ref with its stringified resolved value.
        Returns the expression with values substituted.
        """
        def replace_match(match: re.Match) -> str:
            ref = "$" + match.group(1)
            try:
                value = VariableResolver.resolve_value(ref, context)
                if value is None:
                    return "null"
                if isinstance(value, bool):
                    return "true" if value else "false"
                if isinstance(value, str):
                    return f'"{value}"'
                return str(value)
            except VariableResolutionError:
                logger.warning(f"Cannot resolve {ref} in expression, keeping as-is")
                return ref

        return VARIABLE_PATTERN.sub(replace_match, expression)
