"""Land cover segmentation skill - SegFormer (P0 stub implementation)."""
from __future__ import annotations
from typing import Any
from skills.backend import get_backend


async def execute(inputs: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Segment land cover classes in optical satellite imagery.

    P0 stub: returns mock class mask and polygon output.
    Full implementation in Phase 2.
    """
    image = inputs.get("image")
    threshold = params.get("threshold", 0.5)

    backend = get_backend()
    result = await backend.predict("land-cover-segmentation", {
        "image": image,
        "threshold": threshold,
    })

    return {
        "mask": result.get("mask"),
        "polygons": result.get("polygons", {"type": "FeatureCollection", "features": []}),
        "classes": result.get("classes", []),
        "model": "SegFormer",
        "is_stub": True,
    }
