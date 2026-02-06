"""Workflow step executor - handles sequential, parallel, condition, and loop execution."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from typing import Any, Callable, Awaitable

from plugins.workflow_engine.models import (
    ExecutionStatus,
    LogEntry,
    Step,
    StepResult,
    StepType,
    WorkflowResult,
)
from plugins.workflow_engine.variable import ExecutionContext, VariableResolver
from plugins.workflow_engine.condition import ConditionEvaluator
from plugins.workflow_engine.error_handler import ErrorContext, ErrorHandler

logger = logging.getLogger(__name__)

# Type alias for skill invocation function
SkillInvoker = Callable[[str, dict[str, Any], dict[str, Any]], Awaitable[dict[str, Any]]]


class StepExecutionError(Exception):
    """Raised when a step execution fails."""


class WorkflowExecutor:
    """Execute workflow steps with support for sequential, parallel, condition, and loop patterns."""

    def __init__(
        self,
        skill_invoker: SkillInvoker,
        error_handler: ErrorHandler | None = None,
    ):
        self._invoke_skill = skill_invoker
        self._error_handler = error_handler or ErrorHandler()

    async def execute_steps(
        self,
        steps: list[Step],
        context: ExecutionContext,
        result: WorkflowResult,
    ) -> None:
        """Execute a list of steps sequentially."""
        for step in steps:
            await self.execute_step(step, context, result)

    async def execute_step(
        self,
        step: Step,
        context: ExecutionContext,
        result: WorkflowResult,
    ) -> StepResult:
        """Execute a single step based on its type."""
        step_result = StepResult(step_id=step.id, started_at=datetime.utcnow())
        result.step_results[step.id] = step_result

        self._log(result, step.id, "INFO", f"Starting step '{step.id}' (type={step.type.value})")

        start_time = time.monotonic()
        try:
            if step.type == StepType.SKILL:
                await self._execute_skill_step(step, context, result, step_result)
            elif step.type == StepType.CONDITION:
                await self._execute_condition_step(step, context, result, step_result)
            elif step.type == StepType.PARALLEL:
                await self._execute_parallel_step(step, context, result, step_result)
            elif step.type == StepType.LOOP:
                await self._execute_loop_step(step, context, result, step_result)
            else:
                raise StepExecutionError(f"Unknown step type: {step.type}")

            if step_result.status == ExecutionStatus.PENDING:
                step_result.status = ExecutionStatus.SUCCESS

        except Exception as e:
            step_result.status = ExecutionStatus.FAILED
            step_result.error = str(e)
            self._log(result, step.id, "ERROR", f"Step '{step.id}' failed: {e}")

            # Handle error
            resolution = self._error_handler.handle(
                ErrorContext(
                    step_id=step.id,
                    error=e,
                    rule=step.error_handling,
                )
            )

            if resolution.action == "retry":
                # Retry the step
                step_result.status = ExecutionStatus.PENDING
                await self.execute_step(step, context, result)
                return step_result
            elif resolution.action == "fallback" and resolution.fallback_skill:
                # Execute fallback skill
                self._log(result, step.id, "INFO",
                          f"Executing fallback: {resolution.fallback_skill}")
                fallback_output = await self._invoke_skill(
                    resolution.fallback_skill,
                    VariableResolver.resolve_inputs(step.inputs, context),
                    resolution.fallback_params or step.params,
                )
                step_result.output = fallback_output
                step_result.status = ExecutionStatus.SUCCESS
                step_result.error = None
            elif resolution.action == "skip":
                step_result.status = ExecutionStatus.SKIPPED
                self._log(result, step.id, "WARN", resolution.message)
            elif resolution.action == "notify":
                step_result.status = ExecutionStatus.SKIPPED
                result.errors.append(resolution.message)
            else:
                raise

        finally:
            step_result.duration_ms = (time.monotonic() - start_time) * 1000
            step_result.completed_at = datetime.utcnow()
            # Record in context for downstream references
            context.set_step_result(
                step.id,
                step_result.output,
                step_result.status.value,
            )

        self._log(result, step.id, "INFO",
                  f"Step '{step.id}' completed: {step_result.status.value} "
                  f"({step_result.duration_ms:.1f}ms)")
        return step_result

    async def _execute_skill_step(
        self,
        step: Step,
        context: ExecutionContext,
        result: WorkflowResult,
        step_result: StepResult,
    ) -> None:
        """Execute a skill step by invoking the registered algorithm."""
        if not step.skill:
            raise StepExecutionError(f"Step '{step.id}' has type=skill but no skill ID")
        resolved_inputs = VariableResolver.resolve_inputs(step.inputs, context)
        # Merge step params with any resolved $-references
        resolved_params = {}
        for k, v in step.params.items():
            if isinstance(v, str) and v.startswith("$"):
                resolved_params[k] = VariableResolver.resolve_value(v, context)
            else:
                resolved_params[k] = v
        output = await self._invoke_skill(step.skill, resolved_inputs, resolved_params)
        step_result.output = output

    async def _execute_condition_step(
        self,
        step: Step,
        context: ExecutionContext,
        result: WorkflowResult,
        step_result: StepResult,
    ) -> None:
        """Evaluate condition expression and execute on_true or on_false branch."""
        if not step.expression:
            raise StepExecutionError(f"Condition step '{step.id}' has no expression")
        # Merge step-level params into context so $params.X references resolve
        if step.params:
            for k, v in step.params.items():
                if k not in context.params:
                    context.params[k] = v
        condition_result = ConditionEvaluator.evaluate(step.expression, context)
        step_result.output = {"condition_result": condition_result}
        self._log(result, step.id, "INFO",
                  f"Condition '{step.expression}' evaluated to {condition_result}")
        if condition_result:
            if step.on_true:
                await self.execute_steps(step.on_true, context, result)
        else:
            if step.on_false:
                await self.execute_steps(step.on_false, context, result)

    async def _execute_parallel_step(
        self,
        step: Step,
        context: ExecutionContext,
        result: WorkflowResult,
        step_result: StepResult,
    ) -> None:
        """Execute nested steps in parallel using asyncio.gather."""
        if not step.steps:
            raise StepExecutionError(f"Parallel step '{step.id}' has no sub-steps")
        tasks = [
            self.execute_step(sub_step, context, result)
            for sub_step in step.steps
        ]
        sub_results = await asyncio.gather(*tasks, return_exceptions=True)
        # Collect outputs
        outputs = {}
        for sub_step, sub_result in zip(step.steps, sub_results):
            if isinstance(sub_result, Exception):
                self._log(result, step.id, "ERROR",
                          f"Parallel sub-step '{sub_step.id}' failed: {sub_result}")
                outputs[sub_step.id] = {"error": str(sub_result)}
            else:
                outputs[sub_step.id] = sub_result.output
        step_result.output = outputs

    async def _execute_loop_step(
        self,
        step: Step,
        context: ExecutionContext,
        result: WorkflowResult,
        step_result: StepResult,
    ) -> None:
        """Execute nested steps in a loop over an iterable from params."""
        items = step.params.get("items", [])
        if isinstance(items, str) and items.startswith("$"):
            items = VariableResolver.resolve_value(items, context)
        if not isinstance(items, (list, tuple)):
            raise StepExecutionError(
                f"Loop step '{step.id}' requires 'items' param as list, got {type(items)}"
            )
        loop_var = step.params.get("loop_var", "item")
        all_outputs = []
        for i, item in enumerate(items):
            # Set loop variable in context params
            context.params[loop_var] = item
            context.params[f"{loop_var}_index"] = i
            for sub_step in step.steps:
                # Create unique step ID for each iteration
                original_id = sub_step.id
                sub_step.id = f"{original_id}_iter_{i}"
                await self.execute_step(sub_step, context, result)
                all_outputs.append(result.step_results[sub_step.id].output)
                sub_step.id = original_id  # Restore
        step_result.output = {"iterations": all_outputs, "count": len(items)}

    @staticmethod
    def _log(result: WorkflowResult, step_id: str, level: str, message: str) -> None:
        """Add a log entry to the workflow result."""
        result.logs.append(LogEntry(
            step_id=step_id,
            level=level,
            message=message,
        ))
        getattr(logger, level.lower(), logger.info)(message)
