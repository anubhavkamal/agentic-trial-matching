"""
Tool 5: generate_retrieval_plan
Given structured criteria and resolved codes, produce a RetrievalPlan IR.
The LLM maps clinical intent to a structured, schema-bound object.
No SQL is generated here.
"""
from __future__ import annotations
import os
from openai import OpenAI
from src.schemas import CriterionItem, CodeEntry, RetrievalPlan

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    return _client


SYSTEM_PROMPT = """
You are a clinical data query planner. Given structured criteria and
resolved clinical codes, produce a RetrievalPlan that captures all
retrieval logic as a structured object.

Rules:
- include_condition_codes: ICD-10-CM codes for conditions to INCLUDE (OR logic)
- exclude_condition_codes: ICD-10-CM codes for conditions to EXCLUDE
- observations: LOINC-based lab filters with operator and value
- age_min / age_max: integer years (null if not specified)
- gender: 'male' or 'female' (null if not specified)
- exclude_conditions_within_days: days lookback for exclusion conditions
  (e.g. stroke in last 6 months = 180)
- require_patient_level: true only if the query asks for individual patients
  with supporting evidence

Use ONLY the codes provided in the resolved codes list.
""".strip()


def generate_retrieval_plan(
    criteria: list[CriterionItem],
    codes: list[CodeEntry],
    original_query: str,
) -> RetrievalPlan:
    client = _get_client()
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

    criteria_text = "\n".join(
        f"  - [{'+' if c.inclusion else '-'}] {c.criterion} ({c.type})"
        for c in criteria
    )
    codes_text = "\n".join(
        f"  - {c.system} {c.code}: {c.label}"
        for c in codes
    )

    user_msg = (
        f"Original query: {original_query}\n\n"
        f"Criteria:\n{criteria_text}\n\n"
        f"Resolved codes:\n{codes_text}"
    )

    response = client.beta.chat.completions.parse(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        response_format=RetrievalPlan,
    )
    return response.choices[0].message.parsed
