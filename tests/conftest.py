"""Shared test fixtures for the satellite workflow engine."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture
def project_root():
    return PROJECT_ROOT


@pytest.fixture
def workflows_dir(project_root):
    return project_root / "workflows"


@pytest.fixture
def config_dir(project_root):
    return project_root / "config"
