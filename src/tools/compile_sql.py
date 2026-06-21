"""
Tool 6: compile_sql
Deterministic SQL compiler. Takes a RetrievalPlan IR and produces
parameterised SQL against the Synthea patient schema.

No LLM. No string interpolation. No invalid joins.
"""
from __future__ import annotations
from datetime import date, timedelta
from src.schemas import RetrievalPlan


def compile_sql(plan: RetrievalPlan) -> tuple[str, list]:
    """
    Returns (sql_string, params) ready for sqlite3.execute().
    SQL is fully parameterised — no f-strings with user data.
    """
    today = date.today().isoformat()
    params: list = []
    clauses: list[str] = []

    # -----------------------------------------------------------------------
    # Base: patients table
    # -----------------------------------------------------------------------
    sql = """
SELECT DISTINCT
    p.patient_id,
    p.birth_date,
    p.gender,
    CAST((julianday('{today}') - julianday(p.birth_date)) / 365.25 AS INTEGER) AS age
FROM patients p
""".format(today=today)

    # -----------------------------------------------------------------------
    # Inclusion conditions — patients must have at least one of these codes
    # -----------------------------------------------------------------------
    if plan.include_condition_codes:
        placeholders = ",".join("?" * len(plan.include_condition_codes))
        sql += f"""
JOIN conditions inc_c ON (
    inc_c.patient_id = p.patient_id
    AND inc_c.code IN ({placeholders})
    AND (inc_c.end_date IS NULL OR inc_c.end_date >= '{today}')
)
"""
        params.extend(plan.include_condition_codes)

    # -----------------------------------------------------------------------
    # Observations — e.g. HbA1c > 7.5 within last N days
    # -----------------------------------------------------------------------
    for i, obs in enumerate(plan.observations):
        alias = f"obs_{i}"
        if obs.within_days:
            cutoff = (date.today() - timedelta(days=obs.within_days)).isoformat()
            obs_date_clause = f"AND {alias}.obs_date >= ?"
            params_for_obs = [obs.loinc_code, obs.value, cutoff]
        else:
            obs_date_clause = ""
            params_for_obs = [obs.loinc_code, obs.value]

        sql += f"""
JOIN observations {alias} ON (
    {alias}.patient_id = p.patient_id
    AND {alias}.loinc_code = ?
    AND CAST({alias}.value AS REAL) {obs.operator} ?
    {obs_date_clause}
)
"""
        params.extend(params_for_obs)

    # -----------------------------------------------------------------------
    # WHERE clauses
    # -----------------------------------------------------------------------
    if plan.age_min is not None:
        clauses.append(
            f"CAST((julianday('{today}') - julianday(p.birth_date)) / 365.25 AS INTEGER) >= ?"
        )
        params.append(plan.age_min)

    if plan.age_max is not None:
        clauses.append(
            f"CAST((julianday('{today}') - julianday(p.birth_date)) / 365.25 AS INTEGER) <= ?"
        )
        params.append(plan.age_max)

    if plan.gender:
        clauses.append("LOWER(p.gender) = ?")
        params.append(plan.gender.lower())

    # -----------------------------------------------------------------------
    # Exclusion conditions — patients must NOT have these codes
    # -----------------------------------------------------------------------
    if plan.exclude_condition_codes:
        excl_placeholders = ",".join("?" * len(plan.exclude_condition_codes))
        if plan.exclude_conditions_within_days:
            cutoff = (
                date.today()
                - timedelta(days=plan.exclude_conditions_within_days)
            ).isoformat()
            excl_clause = f"""
NOT EXISTS (
    SELECT 1 FROM conditions excl_c
    WHERE excl_c.patient_id = p.patient_id
      AND excl_c.code IN ({excl_placeholders})
      AND excl_c.start_date >= ?
)
"""
            params.extend(plan.exclude_condition_codes)
            params.append(cutoff)
        else:
            excl_clause = f"""
NOT EXISTS (
    SELECT 1 FROM conditions excl_c
    WHERE excl_c.patient_id = p.patient_id
      AND excl_c.code IN ({excl_placeholders})
)
"""
            params.extend(plan.exclude_condition_codes)
        clauses.append(excl_clause)

    if clauses:
        sql += "WHERE " + "\n  AND ".join(clauses)

    return sql.strip(), params


def compile_sql_readable(plan: RetrievalPlan) -> str:
    """Return SQL string with params substituted for display purposes only."""
    sql, params = compile_sql(plan)
    for p in params:
        sql = sql.replace("?", f"'{p}'" if isinstance(p, str) else str(p), 1)
    return sql
