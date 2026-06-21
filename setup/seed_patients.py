"""
Seed synthetic patient data into data/clinical.db.

Generates 500 patients with realistic ICD-10-CM, LOINC, and procedure
codes matching the distributions needed for the 5 required queries.
Uses a fixed random seed for reproducibility.

Run:  python setup/seed_patients.py
"""
from __future__ import annotations
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "clinical.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

SEED = 42
TODAY = date(2026, 1, 1)  # fixed reference date for reproducibility
random.seed(SEED)


def rand_date(start_years_ago: int, end_years_ago: int = 0) -> str:
    start = TODAY - timedelta(days=start_years_ago * 365)
    end = TODAY - timedelta(days=end_years_ago * 365)
    delta = (end - start).days
    return (start + timedelta(days=random.randint(0, max(delta, 1)))).isoformat()


def rand_date_within_days(days: int) -> str:
    d = TODAY - timedelta(days=random.randint(0, days))
    return d.isoformat()


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS patients (
            patient_id  TEXT PRIMARY KEY,
            birth_date  TEXT NOT NULL,
            gender      TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS conditions (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id  TEXT NOT NULL,
            code        TEXT NOT NULL,
            code_system TEXT NOT NULL DEFAULT 'ICD-10-CM',
            description TEXT NOT NULL,
            start_date  TEXT NOT NULL,
            end_date    TEXT
        );
        CREATE TABLE IF NOT EXISTS observations (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id  TEXT NOT NULL,
            loinc_code  TEXT NOT NULL,
            description TEXT NOT NULL,
            value       REAL NOT NULL,
            unit        TEXT NOT NULL,
            obs_date    TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS procedures (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id  TEXT NOT NULL,
            code        TEXT NOT NULL,
            code_system TEXT NOT NULL,
            description TEXT NOT NULL,
            proc_date   TEXT NOT NULL
        );
    """)


def birth_date_for_age(age: int) -> str:
    d = TODAY - timedelta(days=age * 365 + random.randint(0, 364))
    return d.isoformat()


def seed(conn: sqlite3.Connection) -> None:
    patients = []
    conditions = []
    observations = []
    procedures = []

    # -------------------------------------------------------------------
    # Patient groups aligned to the 5 required queries
    # -------------------------------------------------------------------

    pid = 0

    def new_pid() -> str:
        nonlocal pid
        pid += 1
        return f"P{pid:04d}"

    # Group A: Diabetes (T1/T2), age 40-75 — used by Q1 and Q5
    for _ in range(180):
        age = random.randint(40, 75)
        gender = random.choice(["male", "female"])
        p = new_pid()
        patients.append((p, birth_date_for_age(age), gender))

        # Assign diabetes subtype
        subtype = random.choices(
            ["E11", "E10", "O24.419", "Z83.3"],
            weights=[70, 15, 10, 5],
        )[0]
        desc_map = {
            "E11": "Type 2 diabetes mellitus",
            "E10": "Type 1 diabetes mellitus",
            "O24.419": "Gestational diabetes mellitus",
            "Z83.3": "Family history of diabetes mellitus",
        }
        conditions.append((
            p, subtype, "ICD-10-CM", desc_map[subtype],
            rand_date(10, 1), None,
        ))

        # ~60% have HbA1c within last 12 months
        if random.random() < 0.60:
            hba1c = round(random.uniform(5.5, 11.0), 1)
            observations.append((
                p, "4548-4", "Hemoglobin A1c/Hemoglobin.total in Blood",
                hba1c, "%", rand_date_within_days(365),
            ))

        # ~15% also have ESRD → excluded from Q1
        if random.random() < 0.15:
            conditions.append((
                p, "N18.6", "ICD-10-CM", "End stage renal disease",
                rand_date(5, 1), None,
            ))

        # ~10% on dialysis → excluded from Q1
        if random.random() < 0.10:
            conditions.append((
                p, "Z99.2", "ICD-10-CM", "Dependence on renal dialysis",
                rand_date(3, 0), None,
            ))

    # Group B: Heart disease + hypertension, age >55 — Q2
    for _ in range(150):
        age = random.randint(56, 85)
        gender = random.choice(["male", "female"])
        p = new_pid()
        patients.append((p, birth_date_for_age(age), gender))

        # Heart disease (one of several subtypes)
        hd_code, hd_desc = random.choice([
            ("I25.10", "Coronary artery disease"),
            ("I50.9", "Heart failure, unspecified"),
            ("I48.91", "Unspecified atrial fibrillation"),
            ("I25.9", "Chronic ischemic heart disease"),
        ])
        conditions.append((p, hd_code, "ICD-10-CM", hd_desc, rand_date(8, 1), None))

        # All have hypertension
        conditions.append((
            p, "I10", "ICD-10-CM", "Essential (primary) hypertension",
            rand_date(10, 2), None,
        ))

        # ~20% had stroke in last 6 months → excluded from Q2
        if random.random() < 0.20:
            conditions.append((
                p, "I63.9", "ICD-10-CM", "Cerebral infarction, unspecified",
                rand_date_within_days(180),
                None,
            ))

    # Group C: Female breast cancer + chemotherapy, age >18 — Q3
    for _ in range(80):
        age = random.randint(19, 75)
        p = new_pid()
        patients.append((p, birth_date_for_age(age), "female"))

        conditions.append((
            p, "C50.919", "ICD-10-CM",
            "Malignant neoplasm of unspecified site of unspecified female breast",
            rand_date(5, 0), None,
        ))

        # ~70% received chemotherapy
        if random.random() < 0.70:
            conditions.append((
                p, "Z79.899", "ICD-10-CM",
                "Other long term (current) drug therapy",
                rand_date(3, 0), None,
            ))
            procedures.append((
                p, "367336001", "SNOMED-CT", "Antineoplastic chemotherapy",
                rand_date(3, 0),
            ))

    # Group D: Poor kidney function / CKD, no dialysis — Q4
    for _ in range(90):
        age = random.randint(35, 80)
        gender = random.choice(["male", "female"])
        p = new_pid()
        patients.append((p, birth_date_for_age(age), gender))

        ckd_code, ckd_desc = random.choice([
            ("N18.3", "Chronic kidney disease, stage 3"),
            ("N18.4", "Chronic kidney disease, stage 4"),
            ("N18.9", "Chronic kidney disease, unspecified"),
            ("N19", "Unspecified kidney failure"),
        ])
        conditions.append((p, ckd_code, "ICD-10-CM", ckd_desc, rand_date(6, 1), None))

        # eGFR observation
        egfr = round(random.uniform(10, 59), 1)
        observations.append((
            p, "33914-3", "Glomerular filtration rate/1.73 sq M.predicted",
            egfr, "mL/min/1.73m2", rand_date_within_days(365),
        ))

        # ~20% are on dialysis — excluded from Q4
        if random.random() < 0.20:
            conditions.append((
                p, "Z99.2", "ICD-10-CM", "Dependence on renal dialysis",
                rand_date(2, 0), None,
            ))

    # -----------------------------------------------------------------------
    # Insert all rows
    # -----------------------------------------------------------------------
    conn.executemany(
        "INSERT OR IGNORE INTO patients VALUES (?,?,?)", patients
    )
    conn.executemany(
        "INSERT INTO conditions (patient_id,code,code_system,description,start_date,end_date) "
        "VALUES (?,?,?,?,?,?)",
        conditions,
    )
    conn.executemany(
        "INSERT INTO observations (patient_id,loinc_code,description,value,unit,obs_date) "
        "VALUES (?,?,?,?,?,?)",
        observations,
    )
    conn.executemany(
        "INSERT INTO procedures (patient_id,code,code_system,description,proc_date) "
        "VALUES (?,?,?,?,?)",
        procedures,
    )
    conn.commit()
    print(f"Seeded {len(patients)} patients, {len(conditions)} conditions, "
          f"{len(observations)} observations, {len(procedures)} procedures.")


if __name__ == "__main__":
    conn = sqlite3.connect(DB_PATH)
    create_schema(conn)
    seed(conn)
    conn.close()
    print(f"Database written to {DB_PATH}")
