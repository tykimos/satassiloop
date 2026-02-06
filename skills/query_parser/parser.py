"""Query parser skill - maps natural language to workflow IDs."""
from __future__ import annotations
from typing import Any

WORKFLOW_RULES = [
    {
        "workflow_id": "scenario_2_1_drifting_ship",
        "keywords": ["표류", "표류 선박", "drifting", "drifting ship"],
        "required_skills": ["ship-detection-optical", "data-matcher"],
    },
    {
        "workflow_id": "scenario_2_2_cloud_fallback",
        "keywords": ["선박 탐지", "선박 찾아", "ship detection", "detect ship"],
        "required_skills": ["cloud-segmentation", "ship-detection-optical"],
    },
    {
        "workflow_id": "scenario_2_3_marine_composite",
        "keywords": ["해양 환경", "해양 분석", "marine environment", "marine analysis"],
        "required_skills": ["ship-detection-optical", "aquafarm-detection-optical"],
    },
    {
        "workflow_id": "scenario_2_4_cloud_condition",
        "keywords": ["구름", "조건", "cloud condition", "토지피복"],
        "condition_pattern": True,
    },
    {
        "workflow_id": "scenario_2_5_multi_analysis",
        "keywords": ["건물", "도로", "building", "road"],
        "required_skills": ["building-segmentation", "road-segmentation"],
    },
    {
        "workflow_id": "scenario_2_6_zeroshot",
        "keywords": [],
        "is_fallback": True,
    },
    {
        "workflow_id": "scenario_2_7_rice_monitoring",
        "keywords": ["벼", "재배", "필지", "생육", "rice", "paddy", "monitoring"],
        "required_skills": ["water-segmentation", "ndvi-calculator"],
    },
    {
        "workflow_id": "scenario_2_8_pyqgis",
        "keywords": ["QGIS", "qgis", "PyQGIS"],
    },
]


async def execute(inputs: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Parse natural language query and return matching workflow ID.

    Inputs:
        query: str - user's natural language query
        available_images: list - available image metadata
        skill_catalog: list[dict] - serialized skill catalog from registry
    """
    query = inputs.get("query", "").lower()
    available_images = inputs.get("available_images", [])
    skill_catalog = inputs.get("skill_catalog", [])
    catalog_ids = {s["id"] for s in skill_catalog} if skill_catalog else set()

    # Check condition pattern first (e.g., "구름이 30% 미만이면...")
    import re
    condition_match = re.search(r'(\d+)\s*%\s*(미만|이상|이하|초과)', query)
    if condition_match or any(kw in query for kw in ["조건", "미만이면", "이상이면"]):
        return {"workflow_id": "scenario_2_4_cloud_condition"}

    # Check keyword rules
    for rule in WORKFLOW_RULES:
        if rule.get("is_fallback"):
            continue
        for keyword in rule.get("keywords", []):
            if keyword.lower() in query:
                return {"workflow_id": rule["workflow_id"]}

    # Fallback: check if target object has a registered algorithm
    if catalog_ids:
        known_targets = {
            "선박": "ship-detection-optical",
            "양식장": "aquafarm-detection-optical",
            "건물": "building-segmentation",
            "도로": "road-segmentation",
        }
        for target, skill_id in known_targets.items():
            if target in query and skill_id in catalog_ids:
                for rule in WORKFLOW_RULES:
                    if skill_id in rule.get("required_skills", []):
                        return {"workflow_id": rule["workflow_id"]}

    # Ultimate fallback: zero-shot detection
    return {"workflow_id": "scenario_2_6_zeroshot"}
