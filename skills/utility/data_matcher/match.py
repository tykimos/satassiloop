"""Data matcher skill - matches detections against reference data."""
from __future__ import annotations
from typing import Any
import json


async def execute(inputs: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Match detection results against reference data (e.g., ship registry).

    Inputs:
        detections: GeoJSON FeatureCollection or path
        reference: JSON/CSV reference data or path
        report_location: optional GeoJSON point for drifting classification
    Params:
        matching_tolerance: float (meters)
        classify_unmatched: bool
    """
    detections = inputs.get("detections", {})
    reference = inputs.get("reference", {})
    report_location = inputs.get("report_location")
    matching_tolerance = params.get("matching_tolerance", 10.0)
    classify_unmatched = params.get("classify_unmatched", False)

    # Extract features
    if isinstance(detections, dict):
        features = detections.get("features", [])
    elif isinstance(detections, str):
        features = []  # Would load from file in production
    else:
        features = []

    # Extract reference records
    if isinstance(reference, dict):
        ref_records = reference.get("records", reference.get("vessels", []))
    elif isinstance(reference, list):
        ref_records = reference
    else:
        ref_records = []

    # Simple matching by proximity (mock implementation)
    matched = []
    unmatched = []

    for feature in features:
        match_found = False
        coords = _get_centroid(feature)
        if coords:
            for ref in ref_records:
                ref_coords = (ref.get("lon", 0), ref.get("lat", 0))
                dist = _haversine_approx(coords, ref_coords)
                if dist <= matching_tolerance:
                    matched.append({
                        "detection": feature,
                        "reference": ref,
                        "distance_m": dist,
                    })
                    match_found = True
                    break
        if not match_found:
            entry = {"detection": feature}
            if classify_unmatched and report_location:
                report_coords = _get_point_coords(report_location)
                if report_coords and coords:
                    dist_to_report = _haversine_approx(coords, report_coords)
                    entry["distance_to_report_m"] = dist_to_report
                    entry["drifting"] = True
            unmatched.append(entry)

    return {
        "matched": matched,
        "unmatched": unmatched,
        "matched_count": len(matched),
        "unmatched_count": len(unmatched),
        "total_detections": len(features),
        "total_references": len(ref_records),
    }


def _get_centroid(feature: dict) -> tuple[float, float] | None:
    """Extract centroid from a GeoJSON feature."""
    geom = feature.get("geometry", {})
    coords = geom.get("coordinates")
    if not coords:
        props = feature.get("properties", {})
        if "lon" in props and "lat" in props:
            return (props["lon"], props["lat"])
        return None
    geom_type = geom.get("type", "")
    if geom_type == "Point":
        return tuple(coords[:2])
    elif geom_type == "Polygon":
        ring = coords[0] if coords else []
        if ring:
            lons = [c[0] for c in ring]
            lats = [c[1] for c in ring]
            return (sum(lons) / len(lons), sum(lats) / len(lats))
    return None


def _get_point_coords(point_data: Any) -> tuple[float, float] | None:
    """Extract coordinates from various point representations."""
    if isinstance(point_data, dict):
        if "coordinates" in point_data:
            return tuple(point_data["coordinates"][:2])
        geom = point_data.get("geometry", {})
        if "coordinates" in geom:
            return tuple(geom["coordinates"][:2])
        if "lon" in point_data and "lat" in point_data:
            return (point_data["lon"], point_data["lat"])
    return None


def _haversine_approx(coord1: tuple, coord2: tuple) -> float:
    """Approximate distance in meters between two (lon, lat) points."""
    import math
    lon1, lat1 = coord1
    lon2, lat2 = coord2
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    c = 2 * math.asin(math.sqrt(a))
    return 6371000 * c  # Earth radius in meters
