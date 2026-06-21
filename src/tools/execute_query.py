"""
Tool 7: execute_query
Runs the compiled SQL against the Synthea patient SQLite database.
Returns raw results and, when require_patient_level=True, collects
supporting evidence per patient.
"""
from __future__ import annotations
import sqlite3
from pathlib import Path
from datetime import date, timedelta
from src.schemas import (
    RetrievalPlan, FeasibilityResult, AgeGenderBreakdown,
    PatientEvidence, EvidenceItem, CodeEntry
)

DB_PATH = Path(__file__).parent.parent.parent / "data" / "clinical.db"


def _age_band(age: int) -> str:
    if age < 30:
        return "<30"
    if age < 40:
        return "30-39"
    if age < 50:
        return "40-49"
    if age < 60:
        return "50-59"
    if age < 70:
        return "60-69"
    return "70+"


def execute_query(
    sql: str,
    params: list,
    plan: RetrievalPlan,
    code_mappings: list[CodeEntry],
) -> FeasibilityResult:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    today = date.today().isoformat()

    rows = conn.execute(sql, params).fetchall()

    if not rows:
        conn.close()
        return FeasibilityResult(total_matching_patients=0)

    # -----------------------------------------------------------------------
    # Cohort-level aggregation (always computed)
    # -----------------------------------------------------------------------
    by_gender: dict[str, int] = {}
    by_age_band: dict[str, int] = {}

    for row in rows:
        g = str(row["gender"]).lower()
        by_gender[g] = by_gender.get(g, 0) + 1
        band = _age_band(int(row["age"]))
        by_age_band[band] = by_age_band.get(band, 0) + 1

    breakdown = AgeGenderBreakdown(by_gender=by_gender, by_age_band=by_age_band)

    # -----------------------------------------------------------------------
    # Patient-level evidence (only when requested)
    # -----------------------------------------------------------------------
    patients: list[PatientEvidence] | None = None
    if plan.require_patient_level:
        patients = []
        include_codes = set(plan.include_condition_codes)
        code_label_map = {c.code: c.label for c in code_mappings}

        for row in rows[:50]:  # cap at 50 for prototype
            pid = row["patient_id"]
            evidence: list[EvidenceItem] = []

            # Matched conditions
            cond_rows = conn.execute(
                f"""
                SELECT code, description, start_date
                FROM conditions
                WHERE patient_id = ?
                  AND code IN ({','.join('?' * len(include_codes))})
                ORDER BY start_date DESC
                LIMIT 3
                """,
                [pid, *include_codes],
            ).fetchall()
            for cr in cond_rows:
                evidence.append(EvidenceItem(
                    criterion="condition",
                    matched_code=cr["code"],
                    matched_label=code_label_map.get(cr["code"], cr["description"]),
                    date=cr["start_date"],
                ))

            # Matched observations
            for obs in plan.observations:
                cutoff = (
                    date.today() - timedelta(days=obs.within_days)
                ).isoformat() if obs.within_days else "1900-01-01"
                obs_row = conn.execute(
                    """
                    SELECT loinc_code, description, value, unit, obs_date
                    FROM observations
                    WHERE patient_id = ?
                      AND loinc_code = ?
                      AND CAST(value AS REAL) {op} ?
                      AND obs_date >= ?
                    ORDER BY obs_date DESC LIMIT 1
                    """.format(op=obs.operator),
                    [pid, obs.loinc_code, obs.value, cutoff],
                ).fetchone()
                if obs_row:
                    evidence.append(EvidenceItem(
                        criterion=obs.description,
                        matched_code=obs_row["loinc_code"],
                        matched_label=obs_row["description"],
                        value=float(obs_row["value"]),
                        date=obs_row["obs_date"],
                    ))

            patients.append(PatientEvidence(
                patient_id=pid,
                matched_evidence=evidence,
            ))

    conn.close()
    return FeasibilityResult(
        total_matching_patients=len(rows),
        breakdown=breakdown,
        patients=patients,
    )
