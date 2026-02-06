"""Vector data I/O operations using Fiona and GeoPandas."""
from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    import geopandas as gpd
    HAS_GEOPANDAS = True
except ImportError:
    HAS_GEOPANDAS = False
    gpd = Any

import json


class VectorIO:
    """Read/write vector data (GeoJSON, SHP, GeoPackage)."""

    DRIVER_MAP = {
        ".geojson": "GeoJSON",
        ".json": "GeoJSON",
        ".shp": "ESRI Shapefile",
        ".gpkg": "GPKG",
    }

    @staticmethod
    def read(path: str | Path) -> Any:
        """Read vector file (auto-detects format)."""
        if not HAS_GEOPANDAS:
            raise RuntimeError("geopandas is required for vector I/O")
        path = Path(path)
        return gpd.read_file(path)

    @staticmethod
    def write(gdf: Any, path: str | Path, driver: str | None = None) -> Path:
        """Write GeoDataFrame to file. driver: 'GeoJSON', 'ESRI Shapefile', 'GPKG'."""
        if not HAS_GEOPANDAS:
            raise RuntimeError("geopandas is required for vector I/O")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if driver is None:
            driver = VectorIO.DRIVER_MAP.get(path.suffix.lower(), "GeoJSON")
        gdf.to_file(path, driver=driver)
        return path

    @staticmethod
    def to_geojson_dict(gdf: Any) -> dict:
        """Convert GeoDataFrame to GeoJSON dict (for in-memory passing)."""
        if not HAS_GEOPANDAS:
            raise RuntimeError("geopandas is required for vector I/O")
        return json.loads(gdf.to_json())

    @staticmethod
    def from_geojson_dict(geojson: dict) -> Any:
        """Create GeoDataFrame from GeoJSON dict."""
        if not HAS_GEOPANDAS:
            raise RuntimeError("geopandas is required for vector I/O")
        return gpd.GeoDataFrame.from_features(
            geojson.get("features", []),
            crs=geojson.get("crs", {}).get("properties", {}).get("name", "EPSG:4326"),
        )
