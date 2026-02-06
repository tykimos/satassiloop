"""Algorithm metadata schemas."""
from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class ParamSpec(BaseModel):
    type: str
    default: Any = None
    range: Optional[list] = None
    description: str = ""


class IOSpec(BaseModel):
    name: str
    type: str
    required: bool = True
    description: str = ""
    geometry: Optional[str] = None
    attributes: list[str] = Field(default_factory=list)


class AlgorithmMeta(BaseModel):
    id: str
    name: str
    version: str = "1.0.0"
    category: str
    model: Optional[str] = None
    sensor_type: Optional[str] = None
    description: str = ""
    input: list[IOSpec] = Field(default_factory=list)
    output: list[IOSpec] = Field(default_factory=list)
    params: dict[str, ParamSpec] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)
    fallback: Optional[str] = None
    module_path: Optional[str] = None
