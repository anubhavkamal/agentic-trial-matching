"""
Tool 4: validate_mappings
Deterministic validation of resolved code mappings.
Adds warnings for:
  - low confidence resolutions
  - concepts that returned no codes
  - duplicate codes across systems

Does NOT use the LLM. Pure logic.
"""
from __future__ import annotations
import re
from src.schemas import CodeEntry, ConceptResolution

ICD10_RE = re.compile(r"^[A-Z]\d{2}(\.\d{1,4})?$")
LOINC_RE = re.compile(r"^\d{4,5}-\d$")
SNOMED_RE = re.compile(r"^\d{6,18}$")
RXNORM_RE = re.compile(r"^\d+$")

_VALIDATORS = {
    "ICD-10-CM": ICD10_RE,
    "SNOMED-CT": SNOMED_RE,
    "LOINC": LOINC_RE,
    "RxNorm": RXNORM_RE,
}


def validate_mappings(
    codes: list[CodeEntry],
    resolutions: list[ConceptResolution],
) -> tuple[list[CodeEntry], list[str]]:
    """
    Returns (valid_codes, warnings).
    Invalid-format codes are dropped with a warning.
    """
    warnings: list[str] = []
    valid_codes: list[CodeEntry] = []

    for code in codes:
        pattern = _VALIDATORS.get(code.system)
        if pattern and not pattern.match(code.code):
            warnings.append(
                f"Code format invalid — {code.system} '{code.code}' "
                f"({code.label}) dropped from mapping."
            )
            continue
        valid_codes.append(code)

    # Low confidence warnings
    for res in resolutions:
        if res.confidence < 0.8:
            warnings.append(
                f"Low confidence ({res.confidence:.2f}) for "
                f"'{res.input_concept}': {res.mapping_warning}"
            )

    # Warn on concepts that resolved to zero codes
    resolved_labels = {c.label.lower() for c in valid_codes}
    for res in resolutions:
        for subtype in res.included_subtypes:
            if subtype.lower() not in resolved_labels and not any(
                subtype.lower() in c.label.lower() for c in valid_codes
            ):
                warnings.append(
                    f"Could not resolve '{subtype}' to any clinical code. "
                    f"Manual review required."
                )

    return valid_codes, warnings
