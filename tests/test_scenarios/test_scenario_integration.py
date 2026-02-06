"""Integration tests for workflow scenarios 2.1-2.4 with mock backends."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import pytest
from plugins.workflow_engine.engine import WorkflowEngine
from plugins.workflow_engine.models import ExecutionStatus
from plugins.algorithm_registry.registry import AlgorithmRegistry
from skills.backend import MockBackend, set_backend


@pytest.fixture
def mock_backend():
    """Set up mock backend with deterministic outputs."""
    backend = MockBackend()
    # Cloud segmentation - low cloud
    backend.register_mock("cloud-segmentation", {
        "mask": "mock_cloud_mask.tif",
        "cloud_ratio": 0.15,
    })
    # Ship detection optical
    backend.register_mock("ship-detection-optical", {
        "detections": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [129.0, 35.0]},
                "properties": {"confidence": 0.85, "class": "ship", "lon": 129.0, "lat": 35.0},
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [129.01, 35.01]},
                "properties": {"confidence": 0.72, "class": "ship", "lon": 129.01, "lat": 35.01},
            },
        ],
        "count": 2,
    })
    # Ship detection SAR
    backend.register_mock("ship-detection-sar", {
        "detections": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [129.0, 35.0]},
                "properties": {"confidence": 0.78, "class": "ship", "lon": 129.0, "lat": 35.0},
            },
        ],
        "count": 1,
    })
    # Aquafarm detections
    backend.register_mock("aquafarm-detection-optical", {
        "detections": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [128.5, 34.5]},
                "properties": {"confidence": 0.90, "lon": 128.5, "lat": 34.5},
            },
        ],
        "count": 1,
    })
    backend.register_mock("aquafarm-detection-sar", {
        "detections": [],
        "count": 0,
    })
    # Land cover segmentation (stub)
    backend.register_mock("land-cover-segmentation", {
        "mask": "mock_landcover_mask.tif",
        "polygons": {"type": "FeatureCollection", "features": []},
        "classes": ["forest", "urban", "water", "agricultural"],
    })
    set_backend(backend)
    return backend


@pytest.fixture
def registry():
    """Set up algorithm registry with skill catalog."""
    reg = AlgorithmRegistry()
    catalog_path = Path(__file__).parent.parent.parent / "config" / "algorithm_catalog.yaml"
    if catalog_path.exists():
        reg.discover(
            skills_dir=Path(__file__).parent.parent.parent / "skills",
            catalog_path=catalog_path,
        )
    return reg


@pytest.fixture
def engine(registry):
    """Create workflow engine with registry."""
    return WorkflowEngine(
        registry=registry,
        workflows_dir=Path(__file__).parent.parent.parent / "workflows",
    )


class TestScenario21DriftingShip:
    """Test scenario 2.1: Drifting ship detection."""

    @pytest.mark.asyncio
    async def test_full_pipeline(self, engine, mock_backend):
        wf = engine.load("workflows/scenario_2_1_drifting_ship.yaml")
        result = await engine.execute(wf, inputs={
            "optical_image": "test_data/optical.tif",
            "report_location": {"type": "Point", "coordinates": [129.0, 35.0]},
            "static_data": {
                "vessels": [
                    {"vessel_id": "V001", "mmsi": "123456789", "lon": 129.0, "lat": 35.0},
                ]
            },
        })
        assert result.status in (ExecutionStatus.SUCCESS, ExecutionStatus.PARTIAL)
        assert "tile_clip" in result.step_results
        assert "ship_detect" in result.step_results
        assert "match" in result.step_results
        assert "report" in result.step_results


class TestScenario22CloudFallback:
    """Test scenario 2.2: Cloud analysis failure -> SAR switch."""

    @pytest.mark.asyncio
    async def test_low_cloud_uses_optical(self, engine, mock_backend):
        wf = engine.load("workflows/scenario_2_2_cloud_fallback.yaml")
        result = await engine.execute(wf, inputs={
            "optical_image": "test_data/optical.tif",
            "sar_image": "test_data/sar.tif",
            "query": "선박 탐지해줘",
        })
        assert result.status == ExecutionStatus.SUCCESS
        # Cloud ratio is 0.15 < 0.30, so optical branch should execute
        assert "ship_detect_optical" in result.step_results
        assert "ship_detect_sar" not in result.step_results

    @pytest.mark.asyncio
    async def test_high_cloud_uses_sar(self, engine, mock_backend):
        # Override to high cloud
        mock_backend.register_mock("cloud-segmentation", {
            "mask": "mock_cloud_mask.tif",
            "cloud_ratio": 0.65,
        })
        wf = engine.load("workflows/scenario_2_2_cloud_fallback.yaml")
        result = await engine.execute(wf, inputs={
            "optical_image": "test_data/optical.tif",
            "sar_image": "test_data/sar.tif",
            "query": "선박 탐지해줘",
        })
        assert result.status == ExecutionStatus.SUCCESS
        assert "ship_detect_sar" in result.step_results
        assert "ship_detect_optical" not in result.step_results


class TestScenario23MarineComposite:
    """Test scenario 2.3: Marine environment composite analysis."""

    @pytest.mark.asyncio
    async def test_parallel_execution(self, engine, mock_backend):
        wf = engine.load("workflows/scenario_2_3_marine_composite.yaml")
        result = await engine.execute(wf, inputs={
            "optical_image": "test_data/optical.tif",
            "sar_image": "test_data/sar.tif",
            "query": "해양 환경 분석해줘",
        })
        assert result.status == ExecutionStatus.SUCCESS
        # All 4 detections should have run in parallel
        assert "ship_detect_optical" in result.step_results
        assert "ship_detect_sar" in result.step_results
        assert "aquafarm_detect_optical" in result.step_results
        assert "aquafarm_detect_sar" in result.step_results


class TestScenario24CloudCondition:
    """Test scenario 2.4: Cloud ratio conditional branching."""

    @pytest.mark.asyncio
    async def test_low_cloud_runs_landcover(self, engine, mock_backend):
        wf = engine.load("workflows/scenario_2_4_cloud_condition.yaml")
        result = await engine.execute(wf, inputs={
            "optical_image": "test_data/optical.tif",
            "query": "구름이 30% 미만이면 토지피복 분할해줘",
        })
        assert result.status == ExecutionStatus.SUCCESS
        # Cloud is 0.15 < 0.30, land cover should run
        assert "land_cover" in result.step_results

    @pytest.mark.asyncio
    async def test_high_cloud_skips_landcover(self, engine, mock_backend):
        mock_backend.register_mock("cloud-segmentation", {
            "mask": "mock_cloud_mask.tif",
            "cloud_ratio": 0.55,
        })
        wf = engine.load("workflows/scenario_2_4_cloud_condition.yaml")
        result = await engine.execute(wf, inputs={
            "optical_image": "test_data/optical.tif",
            "query": "구름이 30% 미만이면 토지피복 분할해줘",
        })
        # Land cover should NOT run because cloud > 30%
        assert "land_cover" not in result.step_results
