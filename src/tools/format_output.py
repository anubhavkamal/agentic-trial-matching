"""
Tool 8: format_output
Assembles a FeasibilityReport from PipelineState.
Pure deterministic — no LLM.
"""
from __future__ import annotations
from src.schemas import FeasibilityReport
from src.pipeline_state import PipelineState
from src.tools.compile_sql import compile_sql_readable


def format_output(state: PipelineState) -> FeasibilityReport:
    return FeasibilityReport(
        original_query=state.original_query,
        criteria_breakdown=state.criteria,
        concept_resolutions=state.concept_resolutions,
        code_mappings=state.code_mappings,
        retrieval_plan=state.retrieval_plan,
        generated_sql=compile_sql_readable(state.retrieval_plan),
        results=state.results,
        warnings=state.warnings,
        reasoning_trace=state.reasoning_trace,
    )
