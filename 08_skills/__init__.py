"""RF Studio Pro Skills package (`08_skills`).

Exports the extensible skill registry and all 5 built-in RF Pro skills:
- `hfss_pyaedt`: HFSS Optimetrics & PSO Optimizer
- `deep_research`: Deep EMFT & Datasheet Analyzer
- `pyaedt_wizard`: PyAEDT Setup & Troubleshooting Wizard
- `touchstone_postproc`: Touchstone .s2p/.s4p Post-Processor
- `smith_lmatch_stub`: Smith Chart L-Match & Stub Automator
"""

from __future__ import annotations

from .deep_research_skill import DeepResearchSkill
from .hfss_pyaedt_skill import HFSSPyAEDTSkill
from .rf_pro_skills import (
    PyAEDTSetupWizardSkill,
    SmithLMatchStubSkill,
    TouchstonePostProcessorSkill,
)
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
    "PyAEDTSetupWizardSkill",
    "SkillMetadata",
    "SkillRegistry",
    "SmithLMatchStubSkill",
    "TouchstonePostProcessorSkill",
    "get_default_registry",
    "get_skill",
    "list_skills",
    "match_skill",
    "run_skill",
]
