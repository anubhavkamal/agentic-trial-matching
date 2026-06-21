"""
Tool 1: parse_criteria
Breaks a free-form clinical query into typed, structured criterion items.
LLM call — returns ParsedCriteria.
"""
from __future__ import annotations
import os
from openai import OpenAI
from src.schemas import ParsedCriteria

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    return _client


SYSTEM_PROMPT = """
You are a clinical trial protocol analyst. Given a free-form eligibility
criteria query, decompose it into individual computable criterion items.

For each criterion:
- criterion: the exact sub-phrase
- type: one of demographic | condition | observation | procedure | temporal
- inclusion: true if inclusion criterion, false if exclusion
- broad_concept: true if the term is clinically broad or ambiguous
  (e.g. "diabetes", "heart disease", "poor kidney function")

Be exhaustive — every distinct sub-criterion must be its own item.
""".strip()


def parse_criteria(query: str) -> ParsedCriteria:
    client = _get_client()
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

    response = client.beta.chat.completions.parse(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Query: {query}"},
        ],
        response_format=ParsedCriteria,
    )
    return response.choices[0].message.parsed
