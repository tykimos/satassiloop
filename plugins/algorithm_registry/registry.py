"""Central algorithm registry for skill discovery, registration, and invocation."""
from __future__ import annotations

import importlib
import logging
from pathlib import Path
from typing import Any, Optional

import yaml

from plugins.algorithm_registry.schemas import AlgorithmMeta

logger = logging.getLogger(__name__)


class AlgorithmRegistry:
    """Central registry for algorithm skills."""

    def __init__(self):
        self._registry: dict[str, AlgorithmMeta] = {}
        self._skill_modules: dict[str, Any] = {}

    def register(self, meta: AlgorithmMeta) -> None:
        """Register a skill in the registry."""
        self._registry[meta.id] = meta
        logger.info(f"Registered algorithm: {meta.id} ({meta.name})")

    def unregister(self, skill_id: str) -> None:
        """Remove a skill from the registry."""
        self._registry.pop(skill_id, None)
        self._skill_modules.pop(skill_id, None)

    def get(self, skill_id: str) -> Optional[AlgorithmMeta]:
        """Get full skill metadata by ID."""
        return self._registry.get(skill_id)

    def search(
        self,
        category: Optional[str] = None,
        sensor_type: Optional[str] = None,
        tags: Optional[list[str]] = None,
    ) -> list[AlgorithmMeta]:
        """Search skills by category, sensor_type, and/or tags."""
        results = list(self._registry.values())
        if category:
            results = [r for r in results if r.category == category]
        if sensor_type:
            results = [r for r in results if r.sensor_type == sensor_type]
        if tags:
            results = [r for r in results if any(t in r.tags for t in tags)]
        return results

    def get_fallback(self, skill_id: str) -> Optional[str]:
        """Get the fallback skill ID for a given skill."""
        meta = self.get(skill_id)
        if meta:
            return meta.fallback
        return None

    def list_all(self) -> list[AlgorithmMeta]:
        """List all registered skills."""
        return list(self._registry.values())

    def discover(self, skills_dir: str | Path, catalog_path: str | Path | None = None) -> int:
        """Auto-discover and register skills from skill.yaml files and/or catalog.

        Returns the number of skills registered.
        """
        count = 0
        # Load from catalog file if provided
        if catalog_path:
            catalog_path = Path(catalog_path)
            if catalog_path.exists():
                count += self._load_catalog(catalog_path)
        # Discover from skill directories
        skills_dir = Path(skills_dir)
        if skills_dir.exists():
            for yaml_path in skills_dir.rglob("skill.yaml"):
                try:
                    meta = self._load_skill_yaml(yaml_path)
                    if meta:
                        self.register(meta)
                        count += 1
                except Exception as e:
                    logger.warning(f"Failed to load {yaml_path}: {e}")
        logger.info(f"Discovered {count} algorithms")
        return count

    def _load_catalog(self, path: Path) -> int:
        """Load algorithms from catalog YAML."""
        with open(path) as f:
            data = yaml.safe_load(f)
        count = 0
        for algo_data in data.get("algorithms", []):
            try:
                meta = AlgorithmMeta(**algo_data)
                self.register(meta)
                count += 1
            except Exception as e:
                logger.warning(f"Failed to load algorithm from catalog: {e}")
        return count

    def _load_skill_yaml(self, path: Path) -> Optional[AlgorithmMeta]:
        """Load a single skill.yaml file."""
        with open(path) as f:
            data = yaml.safe_load(f)
        skill_data = data.get("skill", data)
        return AlgorithmMeta(**skill_data)

    async def invoke(
        self,
        skill_id: str,
        inputs: dict[str, Any],
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Invoke a skill by ID with given inputs and params."""
        meta = self.get(skill_id)
        if not meta:
            raise ValueError(f"Unknown skill: {skill_id}")
        # Apply default params
        effective_params = {}
        for pname, pspec in meta.params.items():
            effective_params[pname] = pspec.default
        if params:
            effective_params.update(params)
        # Load and call the skill module
        module = self._get_skill_module(skill_id, meta)
        result = await module.execute(inputs, effective_params)
        return result

    def _get_skill_module(self, skill_id: str, meta: AlgorithmMeta) -> Any:
        """Lazy-load the skill module."""
        if skill_id not in self._skill_modules:
            if not meta.module_path:
                # Convention: skill_id with hyphens -> underscores, under skills/category/
                module_name = self._skill_id_to_module(skill_id, meta.category)
            else:
                module_name = meta.module_path
            try:
                self._skill_modules[skill_id] = importlib.import_module(module_name)
            except ImportError as e:
                raise RuntimeError(f"Cannot load skill module {module_name}: {e}")
        return self._skill_modules[skill_id]

    @staticmethod
    def _skill_id_to_module(skill_id: str, category: str) -> str:
        """Convert skill ID to Python module path.

        e.g., 'ship-detection-optical' + 'detection' -> 'skills.detection.ship_detection_optical.detect'
        """
        module_name = skill_id.replace("-", "_")
        category_map = {
            "detection": "detection",
            "segmentation": "segmentation",
            "index_stats": "index_stats",
            "spatial": "spatial",
            "utility": "utility",
            "query": "query_parser",
        }
        cat_dir = category_map.get(category, category)
        if category == "query":
            return f"skills.{cat_dir}.parser"
        return f"skills.{cat_dir}.{module_name}.detect" if category == "detection" else \
               f"skills.{cat_dir}.{module_name}.segment" if category == "segmentation" else \
               f"skills.{cat_dir}.{module_name}.calculate" if category == "index_stats" else \
               f"skills.{cat_dir}.{module_name}.process" if category == "spatial" else \
               f"skills.{cat_dir}.{module_name}.execute_skill"
