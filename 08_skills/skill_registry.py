"""Extensible RF Pro Skill Registry (`08_skills.skill_registry`).

Provides:
- `SkillMetadata`: declarative metadata matching `studio_contract.json`
- `BaseRFSkill`: abstract base class for pluggable RF engineering skills
- `SkillRegistry`: central registry with 1-line `.register(skill)` extensibility
- Module-level convenience functions: `list_skills`, `get_skill`, `match_skill`, `run_skill`
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

REQUIRED_RESULT_KEYS = (
    "skill_id",
    "skill_name",
    "title",
    "thinking_summary",
    "markdown",
    "artifact_filename",
    "artifact_content",
    "artifact_media_type",
    "parameters",
    "checklist",
)


@dataclass(frozen=True)
class SkillMetadata:
    """Contract-compliant metadata descriptor for an RF Pro skill."""

    id: str
    name: str
    category: str
    tier_required: str
    description: str
    downloadable_ext: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "tier_required": self.tier_required,
            "description": self.description,
            "downloadable_ext": self.downloadable_ext,
        }


class BaseRFSkill(ABC):
    """Abstract base class for all RF Studio Pro skills.

    To add a new RF skill pack later:
    1. Subclass `BaseRFSkill` and define `metadata` and `run(query, params=None)`.
    2. Register it in 1 line: `get_default_registry().register(MyNewRFSkill())`.
    """

    metadata: SkillMetadata

    def match_score(self, query: str) -> float:
        """Return a non-negative relevance score for routing natural-language queries."""
        return 0.0

    @abstractmethod
    def run(
        self,
        query: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Execute the skill and return a contract-compliant result dictionary."""


class SkillRegistry:
    """Registry managing discovery, query routing, and execution of RF skills."""

    def __init__(self, *, auto_register_builtins: bool = True) -> None:
        self._skills: Dict[str, BaseRFSkill] = {}
        if auto_register_builtins:
            self._register_builtins()

    def _register_builtins(self) -> None:
        """Auto-register all 5 built-in RF Pro skills."""
        if __package__:
            from .deep_research_skill import DeepResearchSkill
            from .hfss_pyaedt_skill import HFSSPyAEDTSkill
            from .rf_pro_skills import (
                PyAEDTSetupWizardSkill,
                SmithLMatchStubSkill,
                TouchstonePostProcessorSkill,
            )
        else:
            from deep_research_skill import DeepResearchSkill  # type: ignore
            from hfss_pyaedt_skill import HFSSPyAEDTSkill  # type: ignore
            from rf_pro_skills import (  # type: ignore
                PyAEDTSetupWizardSkill,
                SmithLMatchStubSkill,
                TouchstonePostProcessorSkill,
            )

        self.register(HFSSPyAEDTSkill())
        self.register(DeepResearchSkill())
        self.register(PyAEDTSetupWizardSkill())
        self.register(TouchstonePostProcessorSkill())
        self.register(SmithLMatchStubSkill())

    def register(self, skill: BaseRFSkill) -> None:
        """Register (or replace) a skill instance by its `metadata.id`."""
        if not isinstance(skill, BaseRFSkill):
            raise TypeError(f"Expected BaseRFSkill instance, got {type(skill).__name__}")
        if not isinstance(skill.metadata, SkillMetadata):
            raise TypeError(f"Skill {type(skill).__name__} must define SkillMetadata")
        self._skills[skill.metadata.id] = skill

    def list_skills(self) -> List[Dict[str, Any]]:
        """Return metadata dicts for all registered skills."""
        return [skill.metadata.to_dict() for skill in self._skills.values()]

    def get_skill(self, skill_id: str) -> Optional[BaseRFSkill]:
        """Look up a registered skill by ID, or return None if not found."""
        return self._skills.get(skill_id)

    def match_skill(self, query: str) -> str:
        """Route a user query to the best matching registered skill ID.

        Built-in routing always returns `'hfss_pyaedt'` or `'deep_research'`
        (or a higher-scoring custom skill if registered).
        """
        text = (query or "").strip()
        if not self._skills:
            return "deep_research"

        best_id = "deep_research" if "deep_research" in self._skills else next(iter(self._skills))
        best_score = -1.0

        for skill_id, skill in self._skills.items():
            score = float(skill.match_score(text))
            if score > best_score:
                best_score = score
                best_id = skill_id

        # If nothing scored positively, default to deep_research for open-ended RF questions.
        if best_score <= 0.0 and "deep_research" in self._skills:
            return "deep_research"
        return best_id

    def run_skill(
        self,
        skill_id: Optional[str],
        query: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Run a skill by ID (or auto-match when `skill_id` is None/'auto') and validate contract keys."""
        resolved_id = (skill_id or "").strip()
        if not resolved_id or resolved_id.lower() == "auto":
            resolved_id = self.match_skill(query)

        skill = self.get_skill(resolved_id)
        if skill is None:
            available = ", ".join(sorted(self._skills.keys()))
            raise KeyError(f"Unknown RF skill '{resolved_id}'. Available skills: {available}")

        result = skill.run(query=query, params=dict(params) if params else None)
        self._validate_result(resolved_id, result)
        return result

    @staticmethod
    def _validate_result(skill_id: str, result: Dict[str, Any]) -> None:
        if not isinstance(result, dict):
            raise ValueError(f"Skill '{skill_id}' must return a dict, got {type(result).__name__}")
        missing = [k for k in REQUIRED_RESULT_KEYS if k not in result]
        if missing:
            raise ValueError(f"Skill '{skill_id}' result missing required contract keys: {missing}")


_DEFAULT_REGISTRY: Optional[SkillRegistry] = None


def get_default_registry() -> SkillRegistry:
    """Return the lazily initialized default SkillRegistry singleton."""
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None:
        _DEFAULT_REGISTRY = SkillRegistry(auto_register_builtins=True)
    return _DEFAULT_REGISTRY


def list_skills() -> List[Dict[str, Any]]:
    return get_default_registry().list_skills()


def get_skill(skill_id: str) -> Optional[BaseRFSkill]:
    return get_default_registry().get_skill(skill_id)


def match_skill(query: str) -> str:
    return get_default_registry().match_skill(query)


def run_skill(
    skill_id: Optional[str],
    query: str,
    params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return get_default_registry().run_skill(skill_id, query, params=params)
