"""
Optional: Load OMOP Athena vocabulary CSVs into data/clinical.db.

Download vocabulary files free from https://athena.ohdsi.org
Select vocabularies: ICD10CM, SNOMED, LOINC, RxNorm

Then set ATHENA_VOCAB_DIR in .env and run:
  python setup/setup_vocabulary.py

This loads CONCEPT.csv, CONCEPT_ANCESTOR.csv, CONCEPT_RELATIONSHIP.csv,
CONCEPT_SYNONYM.csv into the same SQLite database used by the pipeline.

If not run, the pipeline falls back to data/vocabulary_subset.json.
"""
from __future__ import annotations
import csv
import os
import sqlite3
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

DB_PATH = Path(__file__).parent.parent / "data" / "clinical.db"
VOCAB_DIR = Path(os.environ.get("ATHENA_VOCAB_DIR", ""))

RELEVANT_VOCABS = {"ICD10CM", "SNOMED", "LOINC", "RxNorm"}


def create_vocab_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS concept (
            concept_id      INTEGER PRIMARY KEY,
            concept_name    TEXT NOT NULL,
            domain_id       TEXT,
            vocabulary_id   TEXT,
            concept_class_id TEXT,
            standard_concept TEXT,
            concept_code    TEXT,
            invalid_reason  TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_concept_name
            ON concept(LOWER(concept_name));
        CREATE INDEX IF NOT EXISTS idx_concept_vocab
            ON concept(vocabulary_id);

        CREATE TABLE IF NOT EXISTS concept_ancestor (
            ancestor_concept_id   INTEGER,
            descendant_concept_id INTEGER,
            min_levels_of_separation INTEGER,
            max_levels_of_separation INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_ca_ancestor
            ON concept_ancestor(ancestor_concept_id);

        CREATE TABLE IF NOT EXISTS concept_relationship (
            concept_id_1    INTEGER,
            concept_id_2    INTEGER,
            relationship_id TEXT,
            invalid_reason  TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_cr_1
            ON concept_relationship(concept_id_1);

        CREATE TABLE IF NOT EXISTS concept_synonym (
            concept_id          INTEGER,
            concept_synonym_name TEXT,
            language_concept_id INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_cs_id
            ON concept_synonym(concept_id);
    """)
    conn.commit()


def load_concepts(conn: sqlite3.Connection, path: Path) -> int:
    """Load CONCEPT.csv, filtering to relevant vocabularies."""
    count = 0
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        batch = []
        for row in reader:
            if row.get("vocabulary_id") not in RELEVANT_VOCABS:
                continue
            if row.get("invalid_reason"):
                continue
            batch.append((
                int(row["concept_id"]),
                row["concept_name"],
                row.get("domain_id"),
                row["vocabulary_id"],
                row.get("concept_class_id"),
                row.get("standard_concept"),
                row.get("concept_code"),
                None,
            ))
            if len(batch) >= 10000:
                conn.executemany(
                    "INSERT OR IGNORE INTO concept VALUES (?,?,?,?,?,?,?,?)",
                    batch,
                )
                count += len(batch)
                batch = []
        if batch:
            conn.executemany(
                "INSERT OR IGNORE INTO concept VALUES (?,?,?,?,?,?,?,?)", batch
            )
            count += len(batch)
    conn.commit()
    return count


def load_csv_table(
    conn: sqlite3.Connection,
    path: Path,
    table: str,
    columns: list[str],
    types: list[type],
) -> int:
    count = 0
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        batch = []
        placeholders = ",".join("?" * len(columns))
        for row in reader:
            try:
                vals = tuple(t(row[c]) for t, c in zip(types, columns))
            except (ValueError, KeyError):
                continue
            batch.append(vals)
            if len(batch) >= 10000:
                conn.executemany(
                    f"INSERT INTO {table} VALUES ({placeholders})", batch
                )
                count += len(batch)
                batch = []
        if batch:
            conn.executemany(
                f"INSERT INTO {table} VALUES ({placeholders})", batch
            )
            count += len(batch)
    conn.commit()
    return count


if __name__ == "__main__":
    if not VOCAB_DIR or not VOCAB_DIR.exists():
        print(
            "ATHENA_VOCAB_DIR not set or does not exist.\n"
            "Download vocabularies from https://athena.ohdsi.org\n"
            "Then set ATHENA_VOCAB_DIR in .env and re-run.\n\n"
            "Falling back to bundled vocabulary_subset.json."
        )
        raise SystemExit(0)

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    create_vocab_schema(conn)

    print("Loading CONCEPT.csv ...")
    n = load_concepts(conn, VOCAB_DIR / "CONCEPT.csv")
    print(f"  {n:,} concepts loaded.")

    print("Loading CONCEPT_ANCESTOR.csv ...")
    n = load_csv_table(
        conn, VOCAB_DIR / "CONCEPT_ANCESTOR.csv",
        "concept_ancestor",
        ["ancestor_concept_id", "descendant_concept_id",
         "min_levels_of_separation", "max_levels_of_separation"],
        [int, int, int, int],
    )
    print(f"  {n:,} ancestor rows loaded.")

    print("Loading CONCEPT_RELATIONSHIP.csv ...")
    n = load_csv_table(
        conn, VOCAB_DIR / "CONCEPT_RELATIONSHIP.csv",
        "concept_relationship",
        ["concept_id_1", "concept_id_2", "relationship_id", "invalid_reason"],
        [int, int, str, str],
    )
    print(f"  {n:,} relationship rows loaded.")

    print("Loading CONCEPT_SYNONYM.csv ...")
    n = load_csv_table(
        conn, VOCAB_DIR / "CONCEPT_SYNONYM.csv",
        "concept_synonym",
        ["concept_id", "concept_synonym_name", "language_concept_id"],
        [int, str, int],
    )
    print(f"  {n:,} synonym rows loaded.")

    conn.close()
    print(f"\nVocabulary loaded into {DB_PATH}")
