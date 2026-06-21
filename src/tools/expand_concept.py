"""
Tool 2: expand_concept
Given a clinical term and the full query context, performs structured
clinical reasoning to produce a ConceptResolution with:
  - synonyms
  - included subtypes
  - excluded/flagged subtypes (with reasons)
  - confidence score
  - mapping warning

LLM produces concept NAMES only. Codes are resolved separately by
resolve_codes() using the vocabulary module.
"""
from __future__ import annotations
import os
from openai import OpenAI
from src.schemas import ConceptResolution

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    return _client


SYSTEM_PROMPT = """
You are a clinical terminology expert. Given a clinical term and the full
query context, perform structured clinical reasoning in 4 steps:

Step 1 — Candidate concepts
  List all known subtypes, synonyms, and related clinical concepts.

Step 2 — Classify each candidate
  For each candidate, decide: include / exclude / flag
  - include: clinically appropriate for this query
  - exclude: inappropriate (e.g. gestational diabetes for a general diabetes query)
  - flag: ambiguous, requires human review

Step 3 — Assign confidence (0.0–1.0)
  1.0 = unambiguous term (e.g. "HbA1c > 7.5")
  0.5 = broad or ambiguous term (e.g. "poor kidney function")

Step 4 — Write a mapping_warning
  If confidence < 0.8 or the term is broad, write a clear warning for
  clinical reviewers. Otherwise write an empty string.

IMPORTANT: Return concept NAMES only. Do NOT generate codes.
The query context determines which subtypes are appropriate.
""".strip()


def expand_concept(term: str, query_context: str) -> ConceptResolution:
    client = _get_client()
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

    user_msg = (
        f"Term to expand: '{term}'\n\n"
        f"Full query context:\n{query_context}"
    )

    response = client.beta.chat.completions.parse(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        response_format=ConceptResolution,
    )
    return response.choices[0].message.parsed
