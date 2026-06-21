"""
All Pydantic output schemas. Defined first — every tool and LLM call
is contractually bound to these shapes.
"""
from __future__ import annotations
from typing import Literal, Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Atomic building blocks
# ---------------------------------------------------------------------------

class FlaggedConcept(BaseModel):
    concept: str
    reason: str


class CodeEntry(BaseModel):
    system: Literal["ICD-10-CM", "SNOMED-CT", "LOINC", "RxNorm"]
    code: str
    label: str


# ---------------------------------------------------------------------------
# Tool outputs — criteria parsing
# ---------------------------------------------------------------------------

class CriterionItem(BaseModel):
    criterion: str
    type: Literal["demographic", "condition", "observation", "procedure", "temporal"]
    inclusion: bool
    broad_concept: bool = False


class ParsedCriteria(BaseModel):
    """Wrapper so OpenAI structured output can return a top-level object."""
    items: list[CriterionItem]


# ---------------------------------------------------------------------------
# Tool outputs — concept expansion
# ---------------------------------------------------------------------------

class ConceptResolution(BaseModel):
    input_concept: str
    resolved_concept: str
    synonyms: list[str]
    included_subtypes: list[str]
    excluded_or_flagged: list[FlaggedConcept]
    confidence: float = Field(ge=0.0, le=1.0,
        description="0=completely ambiguous, 1=unambiguous clinical term")
    mapping_warning: str


# ---------------------------------------------------------------------------
# Tool outputs — retrieval plan (intermediate representation)
# ---------------------------------------------------------------------------

class ObservationFilter(BaseModel):
    loinc_code: str
    description: str
    operator: Literal[">", "<", ">=", "<=", "="]
    value: float
    unit: str
    within_days: Optional[int] = None   # None = no time constraint


class RetrievalPlan(BaseModel):
    """
    Structured IR produced by the LLM.
    compile_sql() turns this into actual SQL deterministically.
    """
    include_condition_codes: list[str]   # ICD-10-CM codes — OR logic
    exclude_condition_codes: list[str]
    observations: list[ObservationFilter]
    age_min: Optional[int] = None
    age_max: Optional[int] = None
    gender: Optional[Literal["male", "female"]] = None
    exclude_conditions_within_days: Optional[int] = None
    require_patient_level: bool = False  # True → return individual patients


# ---------------------------------------------------------------------------
# Tool outputs — results
# ---------------------------------------------------------------------------

class EvidenceItem(BaseModel):
    criterion: str
    matched_code: str
    matched_label: str
    value: Optional[float] = None
    date: str


class PatientEvidence(BaseModel):
    patient_id: str
    matched_evidence: list[EvidenceItem]


class AgeGenderBreakdown(BaseModel):
    by_gender: dict[str, int]
    by_age_band: dict[str, int]


class FeasibilityResult(BaseModel):
    total_matching_patients: int
    breakdown: Optional[AgeGenderBreakdown] = None
    patients: Optional[list[PatientEvidence]] = None


# ---------------------------------------------------------------------------
# Final report — all 8 required sections
# ---------------------------------------------------------------------------

class FeasibilityReport(BaseModel):
    original_query: str
    criteria_breakdown: list[CriterionItem]
    concept_resolutions: list[ConceptResolution]
    code_mappings: list[CodeEntry]
    retrieval_plan: RetrievalPlan
    generated_sql: str
    results: FeasibilityResult
    warnings: list[str]
    reasoning_trace: list[str]
