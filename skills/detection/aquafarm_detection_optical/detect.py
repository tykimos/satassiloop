"""Aquafarm detection (optical) skill."""
from __future__ import annotations
from typing import Any
from skills.backend import get_backend


async def execute(inputs: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Detect aquafarms in optical satellite imagery."""
    image = inputs.get("image")
    confidence_threshold = params.get("confidence_threshold", 0.5)

    backend = get_backend()
    result = await backend.predict("aquafarm-detection-optical", {
        "image": image,
        "confidence_threshold": confidence_threshold,
    })

    detections = result.get("detections", [])
    filtered = [d for d in detections if d.get("confidence", 0) >= confidence_threshold]

    return {
        "type": "FeatureCollection",
        "features": filtered,
        "count": len(filtered),
        "model": "YOLO26-OBB",
        "sensor": "optical",
    }
