"""Workflow YAML parser - converts YAML definitions into Workflow objects."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from plugins.workflow_engine.models import (
    ErrorRule,
    ErrorStrategy,
    InputSpec,
    Step,
    StepType,
    Workflow,
)

logger = logging.getLogger(__name__)


class WorkflowParseError(Exception):
    """Raised when a workflow YAML is invalid."""


class WorkflowParser:
    """Parse YAML workflow definitions into Workflow model objects."""

    @staticmethod
    def load(path: str | Path) -> Workflow:
        """Load and parse a workflow YAML file."""
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Workflow file not found: {path}")
        with open(path) as f:
            data = yaml.safe_load(f)
        return WorkflowParser.parse(data)

    @staticmethod
    def parse(data: dict[str, Any]) -> Workflow:
        """Parse a workflow dict into a Workflow model."""
        wf_data = data.get("workflow", data)
        inputs = WorkflowParser._parse_inputs(wf_data.get("inputs", {}))
        steps = WorkflowParser._parse_steps(wf_data.get("steps", []))
        error_handling = WorkflowParser._parse_error_rules(
            wf_data.get("error_handling", [])
        )
        outputs = wf_data.get("outputs", {})
        return Workflow(
            name=wf_data.get("name", "unnamed"),
            version=wf_data.get("version", "1.0"),
            inputs=inputs,
            outputs=outputs,
            steps=steps,
            error_handling=error_handling,
        )

    @staticmethod
    def _parse_inputs(inputs_data: dict[str, Any]) -> dict[str, InputSpec]:
        """Parse input specifications."""
        result = {}
        for name, spec in inputs_data.items():
            if isinstance(spec, dict):
                result[name] = InputSpec(
                    type=spec.get("type", "string"),
                    source=spec.get("source", "user"),
                    optional=spec.get("optional", False),
                    description=spec.get("description", ""),
                )
            else:
                result[name] = InputSpec(type=str(spec))
        return result

    @staticmethod
    def _parse_steps(steps_data: list[dict[str, Any]]) -> list[Step]:
        """Parse workflow steps recursively."""
        steps = []
        for step_data in steps_data:
            step = WorkflowParser._parse_step(step_data)
            steps.append(step)
        return steps

    @staticmethod
    def _parse_step(data: dict[str, Any]) -> Step:
        """Parse a single step, handling nested on_true/on_false/steps."""
        step_type_str = data.get("type", "skill")
        try:
            step_type = StepType(step_type_str)
        except ValueError:
            raise WorkflowParseError(
                f"Invalid step type '{step_type_str}' in step '{data.get('id', '?')}'"
            )

        on_true = WorkflowParser._parse_steps(data.get("on_true", []))
        on_false = WorkflowParser._parse_steps(data.get("on_false", []))
        nested_steps = WorkflowParser._parse_steps(data.get("steps", []))

        error_handling = None
        if "error_handling" in data:
            eh = data["error_handling"]
            error_handling = ErrorRule(
                condition=eh.get("condition", ""),
                action=ErrorStrategy(eh.get("action", "notify")),
                fallback_param=eh.get("fallback_param"),
                source=eh.get("source"),
                message=eh.get("message"),
                max_retries=eh.get("max_retries", 2),
                fallback_chain=eh.get("fallback_chain", []),
            )

        return Step(
            id=data["id"],
            skill=data.get("skill"),
            type=step_type,
            inputs=data.get("inputs", {}),
            params=data.get("params", {}),
            on_true=on_true,
            on_false=on_false,
            expression=data.get("expression"),
            steps=nested_steps,
            error_handling=error_handling,
        )

    @staticmethod
    def _parse_error_rules(rules_data: list[dict[str, Any]]) -> list[ErrorRule]:
        """Parse workflow-level error handling rules."""
        rules = []
        for rule_data in rules_data:
            rules.append(ErrorRule(
                condition=rule_data.get("condition", ""),
                action=ErrorStrategy(rule_data.get("action", "notify")),
                fallback_param=rule_data.get("fallback_param"),
                source=rule_data.get("source"),
                message=rule_data.get("message"),
                max_retries=rule_data.get("max_retries", 2),
                fallback_chain=rule_data.get("fallback_chain", []),
            ))
        return rules

    @staticmethod
    def validate(workflow: Workflow) -> list[str]:
        """Validate a parsed workflow for common issues. Returns list of warnings."""
        warnings = []
        step_ids = set()
        for step in workflow.steps:
            WorkflowParser._collect_step_ids(step, step_ids, warnings)
        # Check output references
        for key, ref in workflow.outputs.items():
            if ref.startswith("$") and "." in ref:
                ref_step = ref.split(".")[0].lstrip("$")
                if ref_step not in step_ids and ref_step != "inputs" and ref_step != "params":
                    warnings.append(f"Output '{key}' references unknown step '{ref_step}'")
        return warnings

    @staticmethod
    def _collect_step_ids(
        step: Step, ids: set[str], warnings: list[str]
    ) -> None:
        """Recursively collect step IDs and check for duplicates."""
        if step.id in ids:
            warnings.append(f"Duplicate step ID: {step.id}")
        ids.add(step.id)
        for child in step.on_true + step.on_false + step.steps:
            WorkflowParser._collect_step_ids(child, ids, warnings)
