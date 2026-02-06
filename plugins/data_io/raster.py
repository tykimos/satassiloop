"""Raster data I/O operations using Rasterio."""
from __future__ import annotations

import numpy as np
from dataclasses import dataclass, field
from typing import Any, Optional
from pathlib import Path

try:
    import rasterio
    from rasterio.crs import CRS
    from rasterio.transform import Affine
    from rasterio.windows import from_bounds
    HAS_RASTERIO = True
except ImportError:
    HAS_RASTERIO = False
    CRS = Any
    Affine = Any


@dataclass
class RasterData:
    """Container for raster data with spatial metadata."""
    data: np.ndarray
    crs: Any
    transform: Any
    nodata: Optional[float] = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def shape(self) -> tuple[int, ...]:
        return self.data.shape

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        if not HAS_RASTERIO:
            raise RuntimeError("rasterio required for bounds calculation")
        h, w = self.data.shape[-2], self.data.shape[-1]
        left = self.transform.c
        top = self.transform.f
        right = left + w * self.transform.a
        bottom = top + h * self.transform.e
        return (left, bottom, right, top)


class RasterIO:
    """Read/write GeoTIFF raster files."""

    @staticmethod
    def read(path: str | Path) -> RasterData:
        """Read a GeoTIFF file and return RasterData."""
        if not HAS_RASTERIO:
            raise RuntimeError("rasterio is required for raster I/O")
        path = Path(path)
        with rasterio.open(path) as src:
            data = src.read()
            metadata = {k: v for k, v in src.tags().items()}
            if "cloud_cover" in src.tags():
                metadata["cloud_cover"] = float(src.tags()["cloud_cover"])
            return RasterData(
                data=data,
                crs=src.crs,
                transform=src.transform,
                nodata=src.nodata,
                metadata=metadata,
            )

    @staticmethod
    def write(path: str | Path, raster: RasterData) -> Path:
        """Write RasterData to GeoTIFF."""
        if not HAS_RASTERIO:
            raise RuntimeError("rasterio is required for raster I/O")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if raster.data.ndim == 2:
            count = 1
            data = raster.data[np.newaxis, :, :]
        else:
            count = raster.data.shape[0]
            data = raster.data
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            height=data.shape[1],
            width=data.shape[2],
            count=count,
            dtype=data.dtype,
            crs=raster.crs,
            transform=raster.transform,
            nodata=raster.nodata,
        ) as dst:
            dst.write(data)
            if raster.metadata:
                dst.update_tags(**{k: str(v) for k, v in raster.metadata.items()})
        return path

    @staticmethod
    def extract_metadata(path: str | Path) -> dict[str, Any]:
        """Extract metadata including cloud_cover, acquisition_date if available."""
        if not HAS_RASTERIO:
            raise RuntimeError("rasterio is required for metadata extraction")
        path = Path(path)
        with rasterio.open(path) as src:
            meta = {
                "crs": str(src.crs),
                "bounds": src.bounds,
                "width": src.width,
                "height": src.height,
                "count": src.count,
                "dtype": str(src.dtypes[0]),
                "driver": src.driver,
            }
            tags = src.tags()
            if "cloud_cover" in tags:
                meta["cloud_cover"] = float(tags["cloud_cover"])
            if "acquisition_date" in tags:
                meta["acquisition_date"] = tags["acquisition_date"]
            if "sensor_type" in tags:
                meta["sensor_type"] = tags["sensor_type"]
            return meta

    @staticmethod
    def tile(raster: RasterData, tile_size: int = 512) -> list[RasterData]:
        """Split raster into tiles for large image processing."""
        if raster.data.ndim == 2:
            h, w = raster.data.shape
        else:
            _, h, w = raster.data.shape
        tiles = []
        for y in range(0, h, tile_size):
            for x in range(0, w, tile_size):
                y_end = min(y + tile_size, h)
                x_end = min(x + tile_size, w)
                if raster.data.ndim == 2:
                    tile_data = raster.data[y:y_end, x:x_end]
                else:
                    tile_data = raster.data[:, y:y_end, x:x_end]
                if HAS_RASTERIO:
                    tile_transform = raster.transform * Affine.translation(x, y)
                else:
                    tile_transform = raster.transform
                tiles.append(RasterData(
                    data=tile_data,
                    crs=raster.crs,
                    transform=tile_transform,
                    nodata=raster.nodata,
                    metadata=raster.metadata.copy(),
                ))
        return tiles

    @staticmethod
    def clip(raster: RasterData, bounds: tuple[float, float, float, float]) -> RasterData:
        """Clip raster to given bounds (minx, miny, maxx, maxy)."""
        if not HAS_RASTERIO:
            raise RuntimeError("rasterio is required for clip operation")
        minx, miny, maxx, maxy = bounds
        window = from_bounds(minx, miny, maxx, maxy, raster.transform)
        row_start = max(0, int(window.row_off))
        row_stop = min(raster.data.shape[-2], int(window.row_off + window.height))
        col_start = max(0, int(window.col_off))
        col_stop = min(raster.data.shape[-1], int(window.col_off + window.width))
        if raster.data.ndim == 2:
            clipped = raster.data[row_start:row_stop, col_start:col_stop]
        else:
            clipped = raster.data[:, row_start:row_stop, col_start:col_stop]
        new_transform = raster.transform * Affine.translation(col_start, row_start)
        return RasterData(
            data=clipped,
            crs=raster.crs,
            transform=new_transform,
            nodata=raster.nodata,
            metadata=raster.metadata.copy(),
        )
