"""Report generator skill - creates structured analysis reports."""
from __future__ import annotations
from datetime import datetime
from typing import Any


async def execute(inputs: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Generate a structured report from analysis results.

    Inputs: results (dict of analysis outputs), cloud_info (optional)
    Params: format (json|text|pdf)
    """
    results = inputs.get("results", {})
    cloud_info = inputs.get("cloud_info")
    report_format = params.get("format", "json")

    report = {
        "title": "위성 영상 분석 보고서",
        "generated_at": datetime.utcnow().isoformat(),
        "format": report_format,
        "sections": [],
    }

    # Process each result section
    if isinstance(results, dict):
        for key, value in results.items():
            section = {
                "name": key,
                "data": value,
            }
            if isinstance(value, dict):
                section["summary"] = _summarize(key, value)
            report["sections"].append(section)

    # Add cloud info if present
    if cloud_info and isinstance(cloud_info, dict):
        cloud_ratio = cloud_info.get("cloud_ratio")
        if cloud_ratio is not None:
            report["cloud_analysis"] = {
                "cloud_ratio": cloud_ratio,
                "cloud_percentage": f"{cloud_ratio * 100:.1f}%",
                "quality": "good" if cloud_ratio < 0.3 else "poor",
            }

    # Generate text summary
    total_detections = 0
    for section in report["sections"]:
        data = section.get("data", {})
        if isinstance(data, dict):
            total_detections += data.get("count", 0)
            total_detections += data.get("matched_count", 0)

    report["summary"] = {
        "total_sections": len(report["sections"]),
        "total_detections": total_detections,
    }

    return {"report": report}


def _summarize(key: str, value: dict) -> str:
    """Generate a text summary for a result section."""
    count = value.get("count", value.get("matched_count", 0))
    sensor = value.get("sensor", "unknown")
    model = value.get("model", "unknown")
    if "detections" in key or "features" in value:
        return f"{count}개 객체 탐지 (모델: {model}, 센서: {sensor})"
    if "matched" in key:
        return f"{value.get('matched_count', 0)}개 매칭, {value.get('unmatched_count', 0)}개 미매칭"
    return f"분석 완료: {key}"
