"""
Vocabulary resolver — resolves clinical concept names to verified codes.

Priority:
  1. Athena SQLite (data/clinical.db, athena schema) — if loaded
  2. Bundled vocabulary_subset.json fallback

LLM produces concept names. This module produces codes.
No LLM code generation → no hallucinated codes.
"""
from __future__ import annotations
import json
import sqlite3
from pathlib import Path
from src.schemas import CodeEntry

DB_PATH = Path(__file__).parent.parent / "data" / "clinical.db"
VOCAB_PATH = Path(__file__).parent.parent / "data" / "vocabulary_subset.json"

_bundled: dict | None = None


def _load_bundled() -> dict:
    global _bundled
    if _bundled is None:
        with open(VOCAB_PATH) as f:
            _bundled = json.load(f)
    return _bundled


def _athena_available() -> bool:
    if not DB_PATH.exists():
        return False
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("SELECT 1 FROM concept LIMIT 1")
        conn.close()
        return True
    except Exception:
        return False


def resolve_concept(concept_name: str) -> list[CodeEntry]:
    """
    Given a canonical concept name, return all matching codes across
    ICD-10-CM, SNOMED-CT, LOINC, RxNorm.
    """
    if _athena_available():
        return _resolve_from_athena(concept_name)
    return _resolve_from_bundled(concept_name)


def get_descendants(concept_name: str) -> list[str]:
    """
    Return child concept names using concept_ancestor hierarchy.
    Falls back to bundled hierarchy dict.
    """
    if _athena_available():
        return _descendants_from_athena(concept_name)
    return _descendants_from_bundled(concept_name)


def get_synonyms(concept_name: str) -> list[str]:
    if _athena_available():
        return _synonyms_from_athena(concept_name)
    vocab = _load_bundled()
    key = concept_name.lower().strip()
    entry = vocab["concepts"].get(key, {})
    return entry.get("synonyms", [])


# ---------------------------------------------------------------------------
# Athena SQLite queries
# ---------------------------------------------------------------------------

def _resolve_from_athena(concept_name: str) -> list[CodeEntry]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    results = []

    # Find standard concept
    row = conn.execute(
        """
        SELECT concept_id, concept_code, vocabulary_id, concept_name
        FROM concept
        WHERE LOWER(concept_name) = LOWER(?)
          AND standard_concept = 'S'
        LIMIT 1
        """,
        (concept_name,),
    ).fetchone()

    if row:
        sys_map = {
            "ICD10CM": "ICD-10-CM",
            "SNOMED": "SNOMED-CT",
            "LOINC": "LOINC",
            "RxNorm": "RxNorm",
        }
        vocab = row["vocabulary_id"]
        if vocab in sys_map:
            results.append(CodeEntry(
                system=sys_map[vocab],
                code=row["concept_code"],
                label=row["concept_name"],
            ))

        # Cross-walk via concept_relationship
        xwalk = conn.execute(
            """
            SELECT c2.concept_code, c2.vocabulary_id, c2.concept_name
            FROM concept_relationship cr
            JOIN concept c2 ON c2.concept_id = cr.concept_id_2
            WHERE cr.concept_id_1 = ?
              AND cr.relationship_id IN ('Maps to', 'Mapped from')
              AND c2.vocabulary_id IN ('ICD10CM','SNOMED','LOINC','RxNorm')
              AND c2.invalid_reason IS NULL
            """,
            (row["concept_id"],),
        ).fetchall()
        for x in xwalk:
            v = x["vocabulary_id"]
            if v in sys_map:
                results.append(CodeEntry(
                    system=sys_map[v],
                    code=x["concept_code"],
                    label=x["concept_name"],
                ))

    conn.close()
    return results


def _descendants_from_athena(concept_name: str) -> list[str]:
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT concept_id FROM concept WHERE LOWER(concept_name)=LOWER(?) AND standard_concept='S' LIMIT 1",
        (concept_name,),
    ).fetchone()
    if not row:
        conn.close()
        return []
    rows = conn.execute(
        """
        SELECT c.concept_name FROM concept_ancestor ca
        JOIN concept c ON c.concept_id = ca.descendant_concept_id
        WHERE ca.ancestor_concept_id = ?
          AND ca.min_levels_of_separation > 0
        """,
        (row[0],),
    ).fetchall()
    conn.close()
    return [r[0] for r in rows]


def _synonyms_from_athena(concept_name: str) -> list[str]:
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT concept_id FROM concept WHERE LOWER(concept_name)=LOWER(?) LIMIT 1",
        (concept_name,),
    ).fetchone()
    if not row:
        conn.close()
        return []
    rows = conn.execute(
        "SELECT concept_synonym_name FROM concept_synonym WHERE concept_id=?",
        (row[0],),
    ).fetchall()
    conn.close()
    return [r[0] for r in rows]


# ---------------------------------------------------------------------------
# Bundled vocabulary fallback
# ---------------------------------------------------------------------------

def _resolve_from_bundled(concept_name: str) -> list[CodeEntry]:
    vocab = _load_bundled()
    key = concept_name.lower().strip()

    # Check synonyms index
    synonym_index: dict = vocab.get("synonyms_index", {})
    canonical = synonym_index.get(key, key)

    entry: dict = vocab["concepts"].get(canonical, {})
    results = []

    sys_map = {
        "icd10cm": "ICD-10-CM",
        "snomed": "SNOMED-CT",
        "loinc": "LOINC",
        "rxnorm": "RxNorm",
    }
    for field_key, system in sys_map.items():
        val = entry.get(field_key)
        if val:
            codes = val if isinstance(val, list) else [val]
            for code in codes:
                results.append(CodeEntry(
                    system=system,
                    code=code,
                    label=entry.get("label", concept_name),
                ))
    return results


def _descendants_from_bundled(concept_name: str) -> list[str]:
    vocab = _load_bundled()
    key = concept_name.lower().strip()
    hierarchy: dict = vocab.get("hierarchy", {})
    return hierarchy.get(key, [])
