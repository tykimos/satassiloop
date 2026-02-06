"""Tests for the workflow YAML parser."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from plugins.workflow_engine.parser import WorkflowParser, WorkflowParseError
from plugins.workflow_engine.models import StepType


class TestWorkflowParser:
    def test_load_scenario_2_1(self):
        wf = WorkflowParser.load("workflows/scenario_2_1_drifting_ship.yaml")
        assert wf.name == "표류 선박 탐지"
        assert "optical_image" in wf.inputs
        assert "report_location" in wf.inputs
        assert "static_data" in wf.inputs
        assert len(wf.steps) == 4  # tile_clip, ship_detect, match, report

    def test_load_scenario_2_2(self):
        wf = WorkflowParser.load("workflows/scenario_2_2_cloud_fallback.yaml")
        assert wf.name == "구름 기반 분석 실패 → SAR 전환"
        assert len(wf.steps) == 3  # cloud_seg, branch, report
        branch = wf.steps[1]
        assert branch.type == StepType.CONDITION
        assert branch.expression is not None
        assert len(branch.on_true) == 1
        assert len(branch.on_false) == 1

    def test_load_scenario_2_3(self):
        wf = WorkflowParser.load("workflows/scenario_2_3_marine_composite.yaml")
        assert wf.name == "해양 환경 복합 분석"
        parallel = wf.steps[0]
        assert parallel.type == StepType.PARALLEL
        assert len(parallel.steps) == 4

    def test_load_scenario_2_4(self):
        wf = WorkflowParser.load("workflows/scenario_2_4_cloud_condition.yaml")
        assert wf.name == "구름 비율 기반 조건 분기"
        condition = wf.steps[1]
        assert condition.type == StepType.CONDITION
        assert len(condition.on_true) == 1
        assert len(condition.on_false) == 0

    def test_parse_dict(self):
        data = {
            "workflow": {
                "name": "test",
                "steps": [
                    {"id": "s1", "skill": "test-skill", "inputs": {"x": "$inputs.y"}}
                ],
            }
        }
        wf = WorkflowParser.parse(data)
        assert wf.name == "test"
        assert wf.steps[0].inputs["x"] == "$inputs.y"

    def test_validate_warns_duplicate_ids(self):
        data = {
            "workflow": {
                "name": "test",
                "steps": [
                    {"id": "s1", "skill": "a"},
                    {"id": "s1", "skill": "b"},
                ],
            }
        }
        wf = WorkflowParser.parse(data)
        warnings = WorkflowParser.validate(wf)
        assert any("Duplicate" in w for w in warnings)

    def test_validate_optional_input(self):
        wf = WorkflowParser.load("workflows/scenario_2_2_cloud_fallback.yaml")
        assert wf.inputs["sar_image"].optional is True
        assert wf.inputs["optical_image"].optional is False

    def test_error_handling_rules_parsed(self):
        wf = WorkflowParser.load("workflows/scenario_2_1_drifting_ship.yaml")
        assert len(wf.error_handling) == 2
        assert "선박 미탐지" in wf.error_handling[0].message
