"""Core data models for the workflow engine."""
from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class StepType(str, Enum):
    SKILL = "skill"
    CONDITION = "condition"
    PARALLEL = "parallel"
    LOOP = "loop"


class ExecutionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    SKIPPED = "skipped"


class ErrorStrategy(str, Enum):
    FALLBACK = "fallback"
    RETRY = "retry"
    NOTIFY = "notify"
    PARTIAL = "partial"


class InputSpec(BaseModel):
    type: str
    source: str = "user"
    optional: bool = False
    description: str = ""


class OutputSpec(BaseModel):
    type: str
    description: str = ""


class ErrorRule(BaseModel):
    condition: str
    action: ErrorStrategy
    fallback_param: Optional[str] = None
    source: Optional[str] = None
    message: Optional[str] = None
    max_retries: int = 2
    fallback_chain: list[dict[str, Any]] = Field(default_factory=list)


class Step(BaseModel):
    id: str
    skill: Optional[str] = None
    type: StepType = StepType.SKILL
    inputs: dict[str, str] = Field(default_factory=dict)
    params: dict[str, Any] = Field(default_factory=dict)
    on_true: list[Step] = Field(default_factory=list)
    on_false: list[Step] = Field(default_factory=list)
    expression: Optional[str] = None
    steps: list[Step] = Field(default_factory=list)
    error_handling: Optional[ErrorRule] = None


class Workflow(BaseModel):
    name: str
    version: str = "1.0"
    inputs: dict[str, InputSpec] = Field(default_factory=dict)
    outputs: dict[str, str] = Field(default_factory=dict)
    steps: list[Step] = Field(default_factory=list)
    error_handling: list[ErrorRule] = Field(default_factory=list)


class LogEntry(BaseModel):
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    step_id: Optional[str] = None
    level: str = "INFO"
    message: str
    data: dict[str, Any] = Field(default_factory=dict)


class StepResult(BaseModel):
    step_id: str
    status: ExecutionStatus = ExecutionStatus.PENDING
    output: dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    duration_ms: float = 0.0
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class WorkflowResult(BaseModel):
    execution_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    workflow_name: str = ""
    status: ExecutionStatus = ExecutionStatus.PENDING
    outputs: dict[str, Any] = Field(default_factory=dict)
    step_results: dict[str, StepResult] = Field(default_factory=dict)
    logs: list[LogEntry] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
