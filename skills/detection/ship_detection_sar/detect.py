"""Ship detection (SAR) skill - YOLO26-OBB on SAR satellite imagery."""
from __future__ import annotations
from typing import Any
from skills.backend import get_backend


async def execute(inputs: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Detect ships in SAR satellite imagery."""
    image = inputs.get("image")
    confidence_threshold = params.get("confidence_threshold", 0.5)
    nms_iou = params.get("nms_iou", 0.45)

    backend = get_backend()
    result = await backend.predict("ship-detection-sar", {
        "image": image,
        "confidence_threshold": confidence_threshold,
        "nms_iou": nms_iou,
    })

    detections = result.get("detections", [])
    filtered = [d for d in detections if d.get("confidence", 0) >= confidence_threshold]

    return {
        "type": "FeatureCollection",
        "features": filtered,
        "count": len(filtered),
        "model": "YOLO26-OBB",
        "sensor": "sar",
    }
