"""
End-to-end integration test using mock LLM responses.
Verifies: criteria parsing → concept resolution → code mapping →
          SQL compilation → execution → result formatting
without requiring an OpenAI API key.

Run: python3 test_pipeline.py
"""
import sys, json
sys.path.insert(0, ".")

from src.schemas import (
    ParsedCriteria, CriterionItem, ConceptResolution, FlaggedConcept,
    CodeEntry, RetrievalPlan, ObservationFilter
)
from src.pipeline_state import PipelineState
from src.tools.resolve_codes import resolve_codes
from src.tools.validate_mappings import validate_mappings
from src.tools.compile_sql import compile_sql, compile_sql_readable
from src.tools.execute_query import execute_query
from src.tools.format_output import format_output

# ---------------------------------------------------------------------------
# QUERY 1 — Mock LLM outputs
# ---------------------------------------------------------------------------
QUERY1 = (
    "Find patients aged 40–75 with diabetes who had HbA1c > 7.5% in the "
    "last 12 months. Exclude patients with end-stage renal disease or dialysis. "
    "Summarize the count by gender and age band."
)

mock_criteria = ParsedCriteria(items=[
    CriterionItem(criterion="aged 40–75", type="demographic", inclusion=True),
    CriterionItem(criterion="diabetes", type="condition", inclusion=True, broad_concept=True),
    CriterionItem(criterion="HbA1c > 7.5% in the last 12 months", type="observation", inclusion=True),
    CriterionItem(criterion="end-stage renal disease", type="condition", inclusion=False, broad_concept=False),
    CriterionItem(criterion="dialysis", type="condition", inclusion=False),
])

mock_diabetes_resolution = ConceptResolution(
    input_concept="diabetes",
    resolved_concept="diabetes mellitus",
    synonyms=["DM", "diabetic disorder", "diabetes mellitus"],
    included_subtypes=["type 1 diabetes mellitus", "type 2 diabetes mellitus", "diabetes mellitus unspecified"],
    excluded_or_flagged=[
        FlaggedConcept(concept="gestational diabetes mellitus", reason="Not implied by generic 'diabetes' without pregnancy context"),
        FlaggedConcept(concept="family history of diabetes", reason="Not an active patient diagnosis"),
    ],
    confidence=0.82,
    mapping_warning="The term 'diabetes' is broad. Concept set should be clinically reviewed before production use.",
)

mock_esrd_resolution = ConceptResolution(
    input_concept="end-stage renal disease",
    resolved_concept="end-stage renal disease",
    synonyms=["ESRD", "end stage kidney disease"],
    included_subtypes=["end-stage renal disease"],
    excluded_or_flagged=[],
    confidence=0.97,
    mapping_warning="",
)

mock_dialysis_resolution = ConceptResolution(
    input_concept="dialysis",
    resolved_concept="dialysis",
    synonyms=["hemodialysis", "peritoneal dialysis", "RRT"],
    included_subtypes=["dialysis"],
    excluded_or_flagged=[],
    confidence=0.96,
    mapping_warning="",
)

mock_plan = RetrievalPlan(
    include_condition_codes=["E11", "E10", "E11.9"],
    exclude_condition_codes=["N18.6", "Z99.2"],
    observations=[ObservationFilter(
        loinc_code="4548-4",
        description="HbA1c > 7.5%",
        operator=">",
        value=7.5,
        unit="%",
        within_days=365,
    )],
    age_min=40,
    age_max=75,
    gender=None,
    require_patient_level=False,
)


def run_query1_mock():
    print("=" * 60)
    print("QUERY 1 — Mock End-to-End Test")
    print("=" * 60)

    state = PipelineState(original_query=QUERY1)
    state.criteria = mock_criteria.items
    state.add_trace("Step 1: Criteria parsed (mock).")

    # Step 2-3: Resolve codes
    resolutions = [mock_diabetes_resolution, mock_esrd_resolution, mock_dialysis_resolution]
    state.concept_resolutions = resolutions

    all_codes = []
    for res in resolutions:
        codes = resolve_codes(res)
        all_codes.extend(codes)
    state.add_trace(f"Step 3: {len(all_codes)} codes resolved from vocabulary.")

    # Step 4: Validate
    valid_codes, warnings = validate_mappings(all_codes, resolutions)
    state.code_mappings = valid_codes
    state.warnings.extend(warnings)
    state.add_trace(f"Step 4: {len(valid_codes)} valid codes, {len(warnings)} warnings.")

    # Step 5-6: Plan + SQL (using mock plan)
    state.retrieval_plan = mock_plan
    sql, params = compile_sql(mock_plan)
    state.generated_sql = sql
    state.add_trace("Step 5-6: Retrieval plan compiled to SQL.")

    print("\n--- Generated SQL ---")
    print(compile_sql_readable(mock_plan))

    # Step 7: Execute
    state.results = execute_query(sql, params, mock_plan, valid_codes)
    state.add_trace(f"Step 7: {state.results.total_matching_patients} patients matched.")

    # Step 8: Format
    report = format_output(state)

    print(f"\n--- Results ---")
    print(f"Total matching patients: {report.results.total_matching_patients}")
    if report.results.breakdown:
        print(f"By gender:   {dict(report.results.breakdown.by_gender)}")
        print(f"By age band: {dict(report.results.breakdown.by_age_band)}")

    print(f"\n--- Code Mappings ({len(report.code_mappings)}) ---")
    for c in report.code_mappings[:8]:
        print(f"  {c.system:12s} {c.code:12s} {c.label}")

    print(f"\n--- Concept Resolutions ---")
    for res in report.concept_resolutions:
        print(f"  '{res.input_concept}' → '{res.resolved_concept}' (confidence={res.confidence})")
        print(f"    included: {res.included_subtypes}")
        if res.excluded_or_flagged:
            print(f"    excluded: {[f.concept for f in res.excluded_or_flagged]}")

    print(f"\n--- Warnings ({len(report.warnings)}) ---")
    for w in report.warnings:
        print(f"  ⚠  {w}")

    print(f"\n--- Reasoning Trace ---")
    for t in report.reasoning_trace:
        print(f"  {t}")

    # Validate report schema
    data = report.model_dump()
    assert "original_query" in data
    assert "criteria_breakdown" in data
    assert "concept_resolutions" in data
    assert "code_mappings" in data
    assert "retrieval_plan" in data
    assert "generated_sql" in data
    assert "results" in data
    assert "warnings" in data
    assert isinstance(report.results.total_matching_patients, int)
    print("\n✅ All 8 required output sections present and schema-validated.")

    # Save example output
    import pathlib, json
    pathlib.Path("examples").mkdir(exist_ok=True)
    with open("examples/query1_mock.json", "w") as f:
        json.dump(data, f, indent=2, default=str)
    print("✅ Saved to examples/query1_mock.json")


if __name__ == "__main__":
    run_query1_mock()
