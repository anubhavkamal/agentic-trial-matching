# Architecture Note

## Workflow and Agent Structure

The system uses a single orchestrator with 8 typed tool functions.
There are exactly 3 LLM calls per query — all others are deterministic.

```
parse_criteria()          [LLM]  → list[CriterionItem]
expand_concept()          [LLM]  → ConceptResolution (per broad term)
generate_retrieval_plan() [LLM]  → RetrievalPlan IR
resolve_codes()           [vocab lookup] → list[CodeEntry]
validate_mappings()       [deterministic]
compile_sql()             [deterministic] → SQL string
execute_query()           [SQLite]
format_output()           [deterministic] → FeasibilityReport
```

This separation means: the LLM reasons, the vocabulary resolves codes,
and deterministic code handles all SQL and aggregation.

## Context Maintenance

All intermediate state is held in a single `PipelineState` dataclass
that flows through the entire tool chain. Every tool reads from and
writes to this object. The full reasoning trace is appended at each step.

## Memory

Within a single query execution, resolved concepts are cached using:

```python
cache_key = (concept.lower(), hash(query[:200]))
```

Context is part of the key. "Diabetes" in a query that also mentions
renal disease resolves differently than "diabetes" in isolation. This
prevents incorrect cache reuse across queries while avoiding redundant
LLM calls within the same query (e.g. a term appearing in both an
inclusion and exclusion criterion).

## Broad Clinical Concept Resolution

`expand_concept()` uses structured clinical reasoning in 4 steps:

1. **Candidate generation** — all known subtypes, synonyms, related concepts
2. **Classification** — each candidate is include / exclude / flag with reason
3. **Confidence scoring** — 0.0 (completely ambiguous) to 1.0 (unambiguous)
4. **Warning generation** — triggered automatically when confidence < 0.8

The full query context is passed alongside the term being expanded.
"Diabetes" in a query mentioning renal disease triggers consideration of
"diabetes with renal complications" as a candidate subtype.

LLM produces concept **names only**. Codes are resolved via the
vocabulary module (OMOP Athena SQLite → bundled JSON fallback).
This eliminates hallucinated codes.

## Query Correctness Validation

Three layers:

1. **Schema enforcement** — all LLM calls use `response_format=PydanticModel`.
   The model cannot deviate from the required JSON shape.

2. **Code format validation** — regex patterns for each code system
   (ICD-10-CM: `^[A-Z]\d{2}(\.\d{1,4})?$`, LOINC: `^\d{4,5}-\d$`).
   Invalid codes are dropped with a warning.

3. **Retrieval plan as IR** — the LLM never generates SQL.
   It produces a structured `RetrievalPlan` object; a deterministic
   `compile_sql()` function generates parameterised SQL from it.
   This eliminates invalid joins, wrong column names, and SQL injection.

## Clinical Safety

This prototype does not make clinical decisions. All terminology
expansions, code mappings, and cohort definitions are illustrative
and require review by qualified clinical informatics personnel before
use in trial recruitment, patient care, or any regulated context.
