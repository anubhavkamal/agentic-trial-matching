"""
Tool 3: resolve_codes
Maps concept names from ConceptResolution to verified clinical codes
via the vocabulary module (Athena SQLite → bundled JSON fallback).

This is the firewall against hallucinated codes.
LLM produced names → vocabulary lookup → real codes.
"""
from __future__ import annotations
from src.schemas import ConceptResolution, CodeEntry
import src.vocabulary as vocab


def resolve_codes(resolution: ConceptResolution) -> list[CodeEntry]:
    """
    Resolve codes for all included subtypes in a ConceptResolution.
    Unresolvable concepts return no codes (caller logs warning).
    """
    all_codes: list[CodeEntry] = []
    seen: set[tuple[str, str]] = set()

    concepts_to_resolve = (
        [resolution.resolved_concept] + resolution.included_subtypes
    )

    for concept_name in concepts_to_resolve:
        codes = vocab.resolve_concept(concept_name)
        for code in codes:
            key = (code.system, code.code)
            if key not in seen:
                seen.add(key)
                all_codes.append(code)

    return all_codes


def unresolvable_concepts(resolution: ConceptResolution) -> list[str]:
    """Return concept names that could not be resolved to any code."""
    missing = []
    for name in [resolution.resolved_concept] + resolution.included_subtypes:
        if not vocab.resolve_concept(name):
            missing.append(name)
    return missing
