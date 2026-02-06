"""Tests for workflow engine data models."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from plugins.workflow_engine.models import (
    Step, StepType, Workflow, WorkflowResult,
    ExecutionStatus, ErrorStrategy, ErrorRule, InputSpec,
    StepResult, LogEntry,
)


def test_step_type_enum():
    assert StepType.SKILL == "skill"
    assert StepType.CONDITION == "condition"
    assert StepType.PARALLEL == "parallel"
    assert StepType.LOOP == "loop"


def test_execution_status_enum():
    assert ExecutionStatus.PENDING == "pending"
    assert ExecutionStatus.SUCCESS == "success"
    assert ExecutionStatus.FAILED == "failed"


def test_step_creation():
    step = Step(id="test_step", skill="ship-detection-optical")
    assert step.id == "test_step"
    assert step.skill == "ship-detection-optical"
    assert step.type == StepType.SKILL
    assert step.inputs == {}
    assert step.params == {}


def test_step_with_condition():
    step = Step(
        id="branch",
        type=StepType.CONDITION,
        expression="$cloud_seg.output.cloud_ratio < 0.30",
        on_true=[Step(id="opt", skill="ship-detection-optical")],
        on_false=[Step(id="sar", skill="ship-detection-sar")],
    )
    assert step.type == StepType.CONDITION
    assert len(step.on_true) == 1
    assert len(step.on_false) == 1
    assert step.on_true[0].skill == "ship-detection-optical"


def test_workflow_creation():
    wf = Workflow(
        name="test workflow",
        inputs={"image": InputSpec(type="GeoTIFF")},
        steps=[Step(id="s1", skill="test-skill")],
        outputs={"result": "$s1.output"},
    )
    assert wf.name == "test workflow"
    assert len(wf.steps) == 1
    assert "image" in wf.inputs


def test_workflow_result():
    result = WorkflowResult(workflow_name="test")
    assert result.status == ExecutionStatus.PENDING
    assert result.execution_id  # UUID should be generated
    assert len(result.execution_id) == 36  # UUID format


def test_error_rule():
    rule = ErrorRule(
        condition="$step.status == failed",
        action=ErrorStrategy.FALLBACK,
        fallback_chain=[{"skill": "alt-skill", "params": {}}],
    )
    assert rule.action == ErrorStrategy.FALLBACK
    assert len(rule.fallback_chain) == 1


def test_step_result():
    sr = StepResult(step_id="s1")
    assert sr.status == ExecutionStatus.PENDING
    assert sr.output == {}
    assert sr.error is None


def test_log_entry():
    log = LogEntry(message="test log")
    assert log.level == "INFO"
    assert log.message == "test log"
    assert log.timestamp is not None
