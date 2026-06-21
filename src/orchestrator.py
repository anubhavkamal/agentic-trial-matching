"""
Orchestrator — wires the 8 tools into a single pipeline.
Maintains PipelineState, handles concept cache, and collects warnings.
"""
from __future__ import annotations
from src.pipeline_state import PipelineState
from src.schemas import FeasibilityReport, CriterionItem
from src.tools.parse_criteria import parse_criteria
from src.tools.expand_concept import expand_concept
from src.tools.resolve_codes import resolve_codes, unresolvable_concepts
from src.tools.validate_mappings import validate_mappings
from src.tools.generate_retrieval_plan import generate_retrieval_plan
from src.tools.compile_sql import compile_sql
from src.tools.execute_query import execute_query
from src.tools.format_output import format_output


def run(query: str) -> FeasibilityReport:
    state = PipelineState(original_query=query)

    # ------------------------------------------------------------------
    # Step 1: Parse criteria
    # ------------------------------------------------------------------
    state.add_trace("Step 1: Parsing free-text query into structured criteria.")
    parsed = parse_criteria(query)
    state.criteria = parsed.items
    state.add_trace(f"  → {len(state.criteria)} criterion items extracted.")

    # ------------------------------------------------------------------
    # Step 2: Expand broad clinical concepts
    # ------------------------------------------------------------------
    state.add_trace("Step 2: Expanding broad clinical concepts.")
    concepts_to_expand: list[CriterionItem] = [
        c for c in state.criteria
        if c.type == "condition" or c.broad_concept
    ]

    for criterion in concepts_to_expand:
        cache_key = state.cache_key(criterion.criterion)
        if cache_key in state.concept_cache:
            resolution = state.concept_cache[cache_key]
            state.add_trace(
                f"  → '{criterion.criterion}' loaded from cache."
            )
        else:
            resolution = expand_concept(criterion.criterion, query)
            state.concept_cache[cache_key] = resolution
            state.add_trace(
                f"  → '{criterion.criterion}' expanded: "
                f"{len(resolution.included_subtypes)} included subtypes, "
                f"confidence={resolution.confidence:.2f}."
            )

        state.concept_resolutions.append(resolution)

    # ------------------------------------------------------------------
    # Step 3: Resolve codes via vocabulary (Athena → bundled fallback)
    # ------------------------------------------------------------------
    state.add_trace("Step 3: Resolving concept names to clinical codes.")
    all_codes = []
    for resolution in state.concept_resolutions:
        codes = resolve_codes(resolution)
        all_codes.extend(codes)

        missing = unresolvable_concepts(resolution)
        for m in missing:
            state.warnings.append(
                f"Could not resolve '{m}' to any code in vocabulary. "
                f"Manual mapping required."
            )

    state.add_trace(f"  → {len(all_codes)} codes resolved.")

    # ------------------------------------------------------------------
    # Step 4: Validate mappings
    # ------------------------------------------------------------------
    state.add_trace("Step 4: Validating code formats and confidence scores.")
    valid_codes, validation_warnings = validate_mappings(
        all_codes, state.concept_resolutions
    )
    state.code_mappings = valid_codes
    state.warnings.extend(validation_warnings)
    state.add_trace(
        f"  → {len(valid_codes)} valid codes. "
        f"{len(validation_warnings)} validation warnings."
    )

    # ------------------------------------------------------------------
    # Step 5: Generate retrieval plan (LLM → structured IR)
    # ------------------------------------------------------------------
    state.add_trace("Step 5: Generating structured retrieval plan.")
    state.retrieval_plan = generate_retrieval_plan(
        state.criteria, state.code_mappings, query
    )
    state.add_trace(
        f"  → Plan: {len(state.retrieval_plan.include_condition_codes)} inclusion codes, "
        f"{len(state.retrieval_plan.exclude_condition_codes)} exclusion codes, "
        f"{len(state.retrieval_plan.observations)} observation filters."
    )

    # ------------------------------------------------------------------
    # Step 6: Compile SQL (deterministic)
    # ------------------------------------------------------------------
    state.add_trace("Step 6: Compiling SQL from retrieval plan.")
    sql, params = compile_sql(state.retrieval_plan)
    state.generated_sql = sql
    state.add_trace("  → SQL compiled successfully.")

    # ------------------------------------------------------------------
    # Step 7: Execute query
    # ------------------------------------------------------------------
    state.add_trace("Step 7: Executing query against patient database.")
    state.results = execute_query(
        sql, params, state.retrieval_plan, state.code_mappings
    )
    state.add_trace(
        f"  → {state.results.total_matching_patients} patients matched."
    )

    # ------------------------------------------------------------------
    # Step 8: Format output
    # ------------------------------------------------------------------
    state.add_trace("Step 8: Assembling feasibility report.")
    return format_output(state)
