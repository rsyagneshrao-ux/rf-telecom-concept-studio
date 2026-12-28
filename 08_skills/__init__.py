"""RF Studio Pro Skills package (`08_skills`).

Exports the extensible skill registry and built-in RF Pro skills:
- `hfss_pyaedt`: Ansys HFSS & PyAEDT 3D EM script generator with PSO hooks
- `deep_research`: Multi-step RF & microwave trade-off & sensitivity analyzer
"""

from __future__ import annotations

from .deep_research_skill import DeepResearchSkill
from .hfss_pyaedt_skill import HFSSPyAEDTSkill
from .skill_registry import (
    BaseRFSkill,
    SkillMetadata,
    SkillRegistry,
    get_default_registry,
    get_skill,
    list_skills,
    match_skill,
    run_skill,
)

__all__ = [
    "BaseRFSkill",
    "DeepResearchSkill",
    "HFSSPyAEDTSkill",
    "SkillMetadata",
    "SkillRegistry",
    "get_default_registry",
    "get_skill",
    "list_skills",
    "match_skill",
    "run_skill",
]
