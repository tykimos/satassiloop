"""Skill backend abstraction for ML inference."""
from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any


class SkillBackend(ABC):
    """Abstract base for skill backends."""
    @abstractmethod
    async def predict(self, model_name: str, inputs: dict[str, Any]) -> dict[str, Any]:
        ...


class MockBackend(SkillBackend):
    """Mock backend returning deterministic outputs for testing."""
    def __init__(self):
        self._mocks: dict[str, dict[str, Any]] = {}

    def register_mock(self, model_name: str, output: dict[str, Any]) -> None:
        self._mocks[model_name] = output

    async def predict(self, model_name: str, inputs: dict[str, Any]) -> dict[str, Any]:
        if model_name in self._mocks:
            return self._mocks[model_name]
        return {"detections": [], "confidence": 0.0, "count": 0}


class LocalBackend(SkillBackend):
    """Local ONNX Runtime backend (stub)."""
    async def predict(self, model_name: str, inputs: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError("LocalBackend requires ONNX Runtime setup")


class RemoteBackend(SkillBackend):
    """Remote HTTP backend for model serving (stub)."""
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url

    async def predict(self, model_name: str, inputs: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError("RemoteBackend requires model serving infrastructure")


# Global default backend (mock for development)
_default_backend: SkillBackend = MockBackend()

def get_backend() -> SkillBackend:
    return _default_backend

def set_backend(backend: SkillBackend) -> None:
    global _default_backend
    _default_backend = backend
