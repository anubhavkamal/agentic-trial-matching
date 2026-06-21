"""
PipelineState — the single object that flows through every tool call.
Carries all intermediate outputs, the concept cache, warnings, and trace.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from src.schemas import (
    CriterionItem, ConceptResolution, CodeEntry,
    RetrievalPlan, FeasibilityResult
)


@dataclass
class PipelineState:
    original_query: str

    # Populated progressively by each tool
    criteria: list[CriterionItem] = field(default_factory=list)
    concept_resolutions: list[ConceptResolution] = field(default_factory=list)
    code_mappings: list[CodeEntry] = field(default_factory=list)
    retrieval_plan: RetrievalPlan | None = None
    generated_sql: str = ""
    results: FeasibilityResult | None = None

    # Cache: (concept_lower, query_context_hash) → ConceptResolution
    # Context is part of the key — same term in different queries
    # resolves differently (e.g. "diabetes" vs "diabetes excl. gestational")
    concept_cache: dict[tuple[str, int], ConceptResolution] = field(
        default_factory=dict
    )

    warnings: list[str] = field(default_factory=list)
    reasoning_trace: list[str] = field(default_factory=list)

    def add_trace(self, message: str) -> None:
        self.reasoning_trace.append(message)

    def cache_key(self, concept: str) -> tuple[str, int]:
        """Cache key includes query context so meaning is not shared across queries."""
        return (concept.lower().strip(), hash(self.original_query[:200]))
