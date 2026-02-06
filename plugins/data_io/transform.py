"""CRS transformation and spatial operations."""
from __future__ import annotations

from typing import Any

try:
    import rasterio
    from rasterio.warp import calculate_default_transform, reproject, Resampling
    HAS_RASTERIO = True
except ImportError:
    HAS_RASTERIO = False

try:
    import geopandas as gpd
    HAS_GEOPANDAS = True
except ImportError:
    HAS_GEOPANDAS = False

import numpy as np
from plugins.data_io.raster import RasterData


class SpatialTransform:
    """CRS transformations for raster and vector data."""

    @staticmethod
    def reproject_raster(raster: RasterData, target_crs: str) -> RasterData:
        """Reproject raster to target CRS (e.g., 'EPSG:4326')."""
        if not HAS_RASTERIO:
            raise RuntimeError("rasterio is required for CRS transformation")
        from rasterio.crs import CRS
        src_crs = raster.crs
        dst_crs = CRS.from_user_input(target_crs)
        if raster.data.ndim == 2:
            h, w = raster.data.shape
            count = 1
        else:
            count, h, w = raster.data.shape
        transform, width, height = calculate_default_transform(
            src_crs, dst_crs, w, h,
            *raster.bounds,
        )
        dst_data = np.zeros((count, height, width), dtype=raster.data.dtype)
        src_data = raster.data if raster.data.ndim == 3 else raster.data[np.newaxis, :, :]
        for i in range(count):
            reproject(
                source=src_data[i],
                destination=dst_data[i],
                src_transform=raster.transform,
                src_crs=src_crs,
                dst_transform=transform,
                dst_crs=dst_crs,
                resampling=Resampling.nearest,
            )
        return RasterData(
            data=dst_data if raster.data.ndim == 3 else dst_data[0],
            crs=dst_crs,
            transform=transform,
            nodata=raster.nodata,
            metadata=raster.metadata.copy(),
        )

    @staticmethod
    def reproject_vector(gdf: Any, target_crs: str) -> Any:
        """Reproject vector to target CRS."""
        if not HAS_GEOPANDAS:
            raise RuntimeError("geopandas is required for vector CRS transformation")
        return gdf.to_crs(target_crs)
