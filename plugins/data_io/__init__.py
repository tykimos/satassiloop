"""data-io plugin: Spatial data I/O facade."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from plugins.data_io.raster import RasterIO, RasterData
from plugins.data_io.vector import VectorIO
from plugins.data_io.transform import SpatialTransform

__all__ = ["DataIOPlugin", "RasterIO", "RasterData", "VectorIO", "SpatialTransform"]

RASTER_EXTENSIONS = {".tif", ".tiff", ".geotiff"}
VECTOR_EXTENSIONS = {".geojson", ".json", ".shp", ".gpkg"}


class DataIOPlugin:
    """Stateful plugin managing spatial data I/O.

    Initialized at system boot and available throughout the session.
    """

    def __init__(self, default_crs: str = "EPSG:4326"):
        self.default_crs = default_crs
        self.raster = RasterIO()
        self.vector = VectorIO()
        self.transform = SpatialTransform()

    def read(self, path: str | Path) -> RasterData | Any:
        """Auto-detect file type and read."""
        path = Path(path)
        suffix = path.suffix.lower()
        if suffix in RASTER_EXTENSIONS:
            return self.raster.read(path)
        elif suffix in VECTOR_EXTENSIONS:
            return self.vector.read(path)
        else:
            raise ValueError(f"Unsupported file format: {suffix}")

    def write(self, data: Any, path: str | Path, **kwargs) -> Path:
        """Auto-detect data type and write."""
        path = Path(path)
        if isinstance(data, RasterData):
            return self.raster.write(path, data)
        else:
            return self.vector.write(data, path, **kwargs)
