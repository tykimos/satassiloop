"""Raster clip skill - clips satellite imagery to search area around a point."""
from __future__ import annotations

import math
from typing import Any


async def execute(inputs: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Clip raster to a radius around a center point.

    Inputs:
        image: GeoTIFF path or raster data
        center: GeoJSON point (report location)
    Params:
        search_radius_m: float (default 1000m)
    Returns:
        clipped_image: clipped raster reference
        bounds: (minx, miny, maxx, maxy)
        original_crs: CRS string
    """
    image = inputs.get("image")
    center = inputs.get("center")
    search_radius_m = params.get("search_radius_m", 1000.0)

    # Extract center coordinates
    center_coords = _extract_center(center)
    if not center_coords:
        raise ValueError("Cannot extract coordinates from center input")

    lon, lat = center_coords

    # Convert radius from meters to approximate degrees
    lat_offset = search_radius_m / 111320.0
    lon_offset = search_radius_m / (111320.0 * math.cos(math.radians(lat)))

    bounds = (
        lon - lon_offset,  # minx
        lat - lat_offset,  # miny
        lon + lon_offset,  # maxx
        lat + lat_offset,  # maxy
    )

    # In production, would call DataIOPlugin.raster.clip()
    # For now, return the bounds and reference
    return {
        "clipped_image": image,  # Pass-through (actual clipping in production)
        "bounds": bounds,
        "center": {"lon": lon, "lat": lat},
        "search_radius_m": search_radius_m,
        "original_crs": "EPSG:4326",
    }


def _extract_center(center: Any) -> tuple[float, float] | None:
    """Extract (lon, lat) from various point representations."""
    if isinstance(center, dict):
        # GeoJSON Point
        if "coordinates" in center:
            coords = center["coordinates"]
            return (coords[0], coords[1])
        # GeoJSON Feature
        geom = center.get("geometry", {})
        if "coordinates" in geom:
            coords = geom["coordinates"]
            return (coords[0], coords[1])
        # Simple dict
        if "lon" in center and "lat" in center:
            return (center["lon"], center["lat"])
    elif isinstance(center, (list, tuple)) and len(center) >= 2:
        return (center[0], center[1])
    return None
