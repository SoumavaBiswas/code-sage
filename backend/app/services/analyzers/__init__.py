"""Pluggable, repository-agnostic analysis registry for CodeSage.

Provides extensible registries for:
1. Framework & Technology Detectors (multi-language, multi-ecosystem)
2. Technology Intelligence Profiles (with graceful synthesis for unknown technologies)
3. Architecture Archetype Classifiers (never forces a single architectural style)
4. Multi-Modal Workflow Discovery Strategies (HTTP, Event/Messaging, Data/ML Pipeline, Frontend UI, CLI/Entrypoint)
5. Scalable Organizational Ecosystem Topology Analyzer (1 repo -> 100s of repos)
"""

from app.services.analyzers.archetypes import (
    SystemArchetype,
    classify_system_archetype,
)
from app.services.analyzers.domain_intelligence import (
    build_domain_intelligence,
)
from app.services.analyzers.frameworks import (
    FrameworkDetector,
    detect_project_frameworks,
    register_framework_detector,
)
from app.services.analyzers.tech_catalog import (
    TechnologyProfile,
    build_technology_profile,
    register_technology_profile,
)
from app.services.analyzers.workflow_strategies import (
    WorkflowDiscoveryStrategy,
    discover_project_workflows,
    register_workflow_strategy,
)

__all__ = [
    "SystemArchetype",
    "classify_system_archetype",
    "FrameworkDetector",
    "detect_project_frameworks",
    "register_framework_detector",
    "TechnologyProfile",
    "build_technology_profile",
    "register_technology_profile",
    "WorkflowDiscoveryStrategy",
    "discover_project_workflows",
    "register_workflow_strategy",
]
