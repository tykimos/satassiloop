"""Error handling strategies for workflow execution.

Supports: fallback, retry, partial, notify.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Awaitable, Optional

from plugins.workflow_engine.models import ErrorRule, ErrorStrategy

logger = logging.getLogger(__name__)


@dataclass
class ErrorContext:
    """Context passed to error handler when a step fails."""
    step_id: str
    error: Exception
    attempt: int = 1
    max_retries: int = 2
    rule: Optional[ErrorRule] = None


@dataclass
class ErrorResolution:
    """Result of error handling."""
    action: str  # "retry", "fallback", "skip", "fail", "notify"
    message: str = ""
    fallback_skill: Optional[str] = None
    fallback_params: dict[str, Any] = field(default_factory=dict)
    partial_output: dict[str, Any] = field(default_factory=dict)


class ErrorHandler:
    """Handle step execution errors according to configured strategies."""

    def __init__(self):
        self._notifications: list[str] = []

    @property
    def notifications(self) -> list[str]:
        """Get accumulated notifications."""
        return list(self._notifications)

    def clear_notifications(self) -> None:
        """Clear accumulated notifications."""
        self._notifications.clear()

    def handle(self, ctx: ErrorContext) -> ErrorResolution:
        """Determine how to handle an error based on the error context and rules."""
        if not ctx.rule:
            return self._default_handling(ctx)

        strategy = ctx.rule.action

        if strategy == ErrorStrategy.RETRY:
            return self._handle_retry(ctx)
        elif strategy == ErrorStrategy.FALLBACK:
            return self._handle_fallback(ctx)
        elif strategy == ErrorStrategy.PARTIAL:
            return self._handle_partial(ctx)
        elif strategy == ErrorStrategy.NOTIFY:
            return self._handle_notify(ctx)
        else:
            return self._default_handling(ctx)

    def _handle_retry(self, ctx: ErrorContext) -> ErrorResolution:
        """Retry the step if within retry limit."""
        max_retries = ctx.rule.max_retries if ctx.rule else ctx.max_retries
        if ctx.attempt < max_retries:
            logger.info(
                f"Step '{ctx.step_id}' failed (attempt {ctx.attempt}/{max_retries}), retrying..."
            )
            return ErrorResolution(
                action="retry",
                message=f"Retrying step '{ctx.step_id}' (attempt {ctx.attempt + 1}/{max_retries})",
            )
        logger.warning(f"Step '{ctx.step_id}' exhausted retries ({max_retries})")
        return ErrorResolution(
            action="fail",
            message=f"Step '{ctx.step_id}' failed after {max_retries} attempts: {ctx.error}",
        )

    def _handle_fallback(self, ctx: ErrorContext) -> ErrorResolution:
        """Use fallback skill or parameter."""
        if ctx.rule and ctx.rule.fallback_chain:
            first_fallback = ctx.rule.fallback_chain[0]
            skill = first_fallback.get("skill")
            params = first_fallback.get("params", {})
            if skill:
                logger.info(f"Step '{ctx.step_id}' falling back to skill '{skill}'")
                return ErrorResolution(
                    action="fallback",
                    message=f"Falling back from '{ctx.step_id}' to '{skill}'",
                    fallback_skill=skill,
                    fallback_params=params,
                )
        if ctx.rule and ctx.rule.fallback_param:
            logger.info(
                f"Step '{ctx.step_id}' falling back to param '{ctx.rule.fallback_param}' "
                f"from source '{ctx.rule.source}'"
            )
            return ErrorResolution(
                action="fallback",
                message=f"Using fallback parameter '{ctx.rule.fallback_param}'",
                fallback_params={
                    "param": ctx.rule.fallback_param,
                    "source": ctx.rule.source,
                },
            )
        return self._default_handling(ctx)

    def _handle_partial(self, ctx: ErrorContext) -> ErrorResolution:
        """Allow partial results - skip the failed step."""
        logger.info(f"Step '{ctx.step_id}' failed, continuing with partial results")
        return ErrorResolution(
            action="skip",
            message=f"Step '{ctx.step_id}' skipped (partial result mode): {ctx.error}",
        )

    def _handle_notify(self, ctx: ErrorContext) -> ErrorResolution:
        """Notify user and skip the step."""
        message = ""
        if ctx.rule and ctx.rule.message:
            message = ctx.rule.message
        else:
            message = f"Step '{ctx.step_id}' failed: {ctx.error}"
        self._notifications.append(message)
        logger.info(f"Notification: {message}")
        return ErrorResolution(
            action="notify",
            message=message,
        )

    def _default_handling(self, ctx: ErrorContext) -> ErrorResolution:
        """Default: fail the workflow."""
        return ErrorResolution(
            action="fail",
            message=f"Step '{ctx.step_id}' failed: {ctx.error}",
        )

    def evaluate_workflow_rules(
        self,
        rules: list[ErrorRule],
        context_evaluator: Callable[[str], bool],
    ) -> list[ErrorResolution]:
        """Evaluate workflow-level error rules against current context.

        Returns resolutions for rules whose conditions are met.
        """
        resolutions = []
        for rule in rules:
            try:
                if context_evaluator(rule.condition):
                    resolution = ErrorResolution(
                        action=rule.action.value,
                        message=rule.message or f"Rule triggered: {rule.condition}",
                    )
                    if rule.action == ErrorStrategy.NOTIFY and rule.message:
                        self._notifications.append(rule.message)
                    resolutions.append(resolution)
            except Exception as e:
                logger.warning(f"Error evaluating rule condition '{rule.condition}': {e}")
        return resolutions
