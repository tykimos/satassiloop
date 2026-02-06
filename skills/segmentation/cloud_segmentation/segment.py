"""Cloud segmentation skill - U-Net on optical imagery."""
from __future__ import annotations
from typing import Any
from skills.backend import get_backend


async def execute(inputs: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Segment clouds in optical satellite imagery.

    Returns binary mask and cloud_ratio (0.0-1.0).
    """
    image = inputs.get("image")
    threshold = params.get("threshold", 0.5)

    backend = get_backend()
    result = await backend.predict("cloud-segmentation", {
        "image": image,
        "threshold": threshold,
    })

    cloud_ratio = result.get("cloud_ratio", 0.0)
    mask = result.get("mask")

    return {
        "mask": mask,
        "cloud_ratio": cloud_ratio,
        "threshold_used": threshold,
    }
