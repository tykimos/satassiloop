"""Workflow engine facade - single entry point composing all internal modules."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from plugins.workflow_engine.models import (
    ExecutionStatus,
    Workflow,
    WorkflowResult,
)
from plugins.workflow_engine.parser import WorkflowParser
from plugins.workflow_engine.variable import ExecutionContext
from plugins.workflow_engine.condition import ConditionEvaluator
from plugins.workflow_engine.error_handler import ErrorHandler
from plugins.workflow_engine.executor import WorkflowExecutor

logger = logging.getLogger(__name__)


class WorkflowEngine:
    """Facade over all workflow engine modules.

    This is the single entry point for:
    - Loading workflows from YAML
    - Executing workflows
    - Querying execution status
    - handle_query() orchestration (query-parser -> workflow selection -> execution)
    """

    def __init__(
        self,
        registry: Any = None,
        workflows_dir: str | Path | None = None,
    ):
        self._registry = registry
        self._workflows_dir = Path(workflows_dir) if workflows_dir else None
        self._error_handler = ErrorHandler()
        self._executions: dict[str, WorkflowResult] = {}

    def load(self, path: str | Path) -> Workflow:
        """Load a workflow from a YAML file."""
        workflow = WorkflowParser.load(path)
        warnings = WorkflowParser.validate(workflow)
        for w in warnings:
            logger.warning(f"Workflow validation: {w}")
        return workflow

    async def execute(
        self,
        workflow: Workflow,
        inputs: dict[str, Any],
        params: dict[str, Any] | None = None,
    ) -> WorkflowResult:
        """Execute a loaded workflow with given inputs."""
        result = WorkflowResult(
            workflow_name=workflow.name,
            status=ExecutionStatus.RUNNING,
            started_at=datetime.utcnow(),
        )
        self._executions[result.execution_id] = result

        # Validate required inputs
        self._validate_inputs(workflow, inputs)

        # Create execution context
        context = ExecutionContext(
            inputs=inputs,
            params=params or {},
        )

        # Create executor with skill invoker
        executor = WorkflowExecutor(
            skill_invoker=self._invoke_skill,
            error_handler=self._error_handler,
        )

        try:
            # Execute all steps
            await executor.execute_steps(workflow.steps, context, result)

            # Evaluate workflow-level error rules
            if workflow.error_handling:
                def eval_condition(expr: str) -> bool:
                    return ConditionEvaluator.evaluate(expr, context)

                resolutions = self._error_handler.evaluate_workflow_rules(
                    workflow.error_handling, eval_condition
                )
                for res in resolutions:
                    if res.action == "notify":
                        result.errors.append(res.message)

            # Resolve output references
            result.outputs = self._resolve_outputs(workflow, context)

            # Determine final status
            failed_steps = [
                sr for sr in result.step_results.values()
                if sr.status == ExecutionStatus.FAILED
            ]
            skipped_steps = [
                sr for sr in result.step_results.values()
                if sr.status == ExecutionStatus.SKIPPED
            ]

            if failed_steps:
                result.status = ExecutionStatus.PARTIAL if skipped_steps or \
                    any(sr.status == ExecutionStatus.SUCCESS for sr in result.step_results.values()) \
                    else ExecutionStatus.FAILED
            elif skipped_steps:
                result.status = ExecutionStatus.PARTIAL
            else:
                result.status = ExecutionStatus.SUCCESS

        except Exception as e:
            result.status = ExecutionStatus.FAILED
            result.errors.append(str(e))
            logger.error(f"Workflow '{workflow.name}' execution failed: {e}")

        finally:
            result.completed_at = datetime.utcnow()
            # Include any notifications from error handler
            notifications = self._error_handler.notifications
            if notifications:
                result.errors.extend(notifications)
                self._error_handler.clear_notifications()

        logger.info(
            f"Workflow '{workflow.name}' completed: {result.status.value} "
            f"({len(result.step_results)} steps)"
        )
        return result

    def get_status(self, execution_id: str) -> Optional[WorkflowResult]:
        """Get the status of a workflow execution."""
        return self._executions.get(execution_id)

    async def handle_query(
        self,
        query: str,
        available_images: list[dict[str, Any]] | None = None,
        extra_inputs: dict[str, Any] | None = None,
    ) -> WorkflowResult:
        """Full pipeline: query -> workflow selection -> execution.

        This is the top-level orchestration method that:
        1. Builds serialized skill catalog from registry
        2. Invokes query-parser skill
        3. Loads the matched workflow YAML
        4. Executes the workflow
        """
        if not self._registry:
            raise RuntimeError("AlgorithmRegistry required for handle_query")

        # Build serialized skill catalog
        catalog = self._get_skill_catalog()

        # Invoke query-parser
        parse_result = await self._registry.invoke(
            "query-parser",
            inputs={
                "query": query,
                "available_images": available_images or [],
                "skill_catalog": catalog,
            },
            params={},
        )

        workflow_id = parse_result.get("workflow_id")
        if not workflow_id:
            raise ValueError(f"query-parser returned no workflow_id for query: {query}")

        # Load workflow
        workflow_path = self._find_workflow(workflow_id)
        workflow = self.load(workflow_path)

        # Build inputs from extra_inputs and available_images
        inputs = extra_inputs or {}
        if available_images:
            for img in available_images:
                if img.get("key"):
                    inputs[img["key"]] = img.get("path", img.get("data"))

        return await self.execute(workflow, inputs)

    def _get_skill_catalog(self) -> list[dict[str, Any]]:
        """Serialize the registry into a list of dicts for query-parser."""
        catalog = []
        for meta in self._registry.list_all():
            catalog.append({
                "id": meta.id,
                "name": meta.name,
                "category": meta.category,
                "tags": meta.tags,
                "sensor_type": meta.sensor_type,
            })
        return catalog

    def _find_workflow(self, workflow_id: str) -> Path:
        """Find a workflow YAML file by ID."""
        if self._workflows_dir:
            # Try exact match
            path = self._workflows_dir / f"{workflow_id}.yaml"
            if path.exists():
                return path
            # Try with scenario prefix
            for f in self._workflows_dir.glob("*.yaml"):
                if workflow_id in f.stem:
                    return f
        raise FileNotFoundError(f"Workflow not found: {workflow_id}")

    async def _invoke_skill(
        self,
        skill_id: str,
        inputs: dict[str, Any],
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """Invoke a skill through the algorithm registry."""
        if not self._registry:
            raise RuntimeError("AlgorithmRegistry required for skill invocation")
        return await self._registry.invoke(skill_id, inputs, params)

    @staticmethod
    def _validate_inputs(workflow: Workflow, inputs: dict[str, Any]) -> None:
        """Validate that required inputs are provided."""
        for name, spec in workflow.inputs.items():
            if not spec.optional and name not in inputs:
                raise ValueError(f"Missing required input: '{name}'")

    @staticmethod
    def _resolve_outputs(
        workflow: Workflow, context: ExecutionContext
    ) -> dict[str, Any]:
        """Resolve workflow output references to actual values."""
        from plugins.workflow_engine.variable import VariableResolver
        outputs = {}
        for key, ref in workflow.outputs.items():
            if isinstance(ref, str) and ref.startswith("$"):
                try:
                    outputs[key] = VariableResolver.resolve_value(ref, context)
                except Exception as e:
                    logger.warning(f"Cannot resolve output '{key}': {e}")
                    outputs[key] = None
            else:
                outputs[key] = ref
        return outputs
