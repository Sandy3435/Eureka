"""Per-platform ingestion adapters for the Eureka scraper."""

from adapters.base import (
    AdapterContext,
    AdapterResult,
    Candidate,
    SourceSpec,
)
from adapters.registry import ADAPTERS, build_source_specs, get_adapter, load_platform_specs

__all__ = [
    "AdapterContext",
    "AdapterResult",
    "Candidate",
    "SourceSpec",
    "ADAPTERS",
    "build_source_specs",
    "get_adapter",
    "load_platform_specs",
]
