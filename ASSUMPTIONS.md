# Assumptions and Limitations

## Data

- Patient data is fully synthetic (seed=42, reproducible).
- 500 patients cover the 5 required queries but are not statistically
  representative of any real population.
- Condition end_dates are often NULL (active conditions) — the pipeline
  treats NULL end_date as an active condition.

## Vocabulary

- Without Athena, the bundled `vocabulary_subset.json` covers concepts
  in the 5 required queries plus common related terms.
- Concepts outside the bundled set return no codes and are flagged
  as unresolvable. Athena download resolves this for production use.
- Code crosswalks (ICD-10 ↔ SNOMED) are approximate for the bundled
  fallback. Athena provides authoritative OMOP-standard mappings.

## Clinical Concept Reasoning

- The LLM reasons over clinical concepts using its parametric knowledge.
  This is appropriate for a prototype; production systems would require
  formal ontology traversal validated by clinical informaticists.
- Confidence scores are model-generated estimates, not calibrated
  probabilities. They are directionally useful, not statistically precise.
- "Poor kidney function" and similar vague terms are intentionally flagged
  as ambiguous (confidence < 0.8) because they have no standard definition.

## SQL and Retrieval

- The prototype uses SQLite with a flat schema. A production system would
  target a full OMOP CDM PostgreSQL or Snowflake database.
- Observation time windows use today's date as reference. The seed script
  uses 2026-01-01 as the fixed reference date for reproducibility.
- Procedure codes from Synthea (SNOMED-CT) are not matched in the
  condition-based SQL — chemotherapy is matched via Z79.899 (ICD-10-CM
  long-term drug therapy) as a proxy.

## Scope

- Multi-turn query refinement (e.g. "narrow that by age") is not implemented.
- No authentication or audit logging (required for production clinical systems).
- The 50-patient cap on patient-level evidence is a prototype simplification.
