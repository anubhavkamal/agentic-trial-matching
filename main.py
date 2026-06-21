"""
main.py — CLI entry point for the Clinical Feasibility Prototype.

Usage:
  # Single query
  python main.py "Find patients aged 40-75 with diabetes..."

  # Run all 5 required example queries and save outputs
  python main.py --examples

  # Pretty-print only (no JSON save)
  python main.py --examples --no-save
"""
from __future__ import annotations
import argparse
import json
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import print as rprint

load_dotenv()

console = Console()

EXAMPLES = [
    (
        "Query 1",
        "Find patients aged 40–75 with diabetes who had HbA1c > 7.5% in the "
        "last 12 months. Exclude patients with end-stage renal disease or "
        "dialysis. Summarize the count by gender and age band.",
    ),
    (
        "Query 2",
        "Find patients over 55 with heart disease and hypertension. Exclude "
        "patients who had a stroke in the last 6 months. Return matching "
        "patients with supporting evidence.",
    ),
    (
        "Query 3",
        "Find female patients over 18 with breast cancer who received "
        "chemotherapy. Flag any criteria that cannot be confirmed from "
        "structured data.",
    ),
    (
        "Query 4",
        "Find patients with poor kidney function but no dialysis history.",
    ),
    (
        "Query 5",
        "Find patients with diabetes but exclude gestational diabetes and "
        "patients with family history of diabetes only.",
    ),
]


def _check_env() -> None:
    if not os.environ.get("OPENAI_API_KEY"):
        console.print(
            "[bold red]Error:[/] OPENAI_API_KEY not set. "
            "Copy .env.example to .env and add your key.",
            highlight=False,
        )
        sys.exit(1)

    db = Path("data/clinical.db")
    if not db.exists():
        console.print(
            "[bold yellow]Warning:[/] data/clinical.db not found. "
            "Run [bold]python setup/seed_patients.py[/] first.",
            highlight=False,
        )
        sys.exit(1)


def _print_report(label: str, report) -> None:
    console.rule(f"[bold cyan]{label}[/]")

    # Original query
    console.print(Panel(report.original_query, title="Query", style="blue"))

    # Criteria breakdown
    table = Table(title="Criteria Breakdown", show_lines=True)
    table.add_column("Criterion", style="white")
    table.add_column("Type", style="cyan")
    table.add_column("Inclusion", style="green")
    table.add_column("Broad?", style="yellow")
    for c in report.criteria_breakdown:
        table.add_row(
            c.criterion,
            c.type,
            "✓" if c.inclusion else "✗",
            "⚠" if c.broad_concept else "",
        )
    console.print(table)

    # Concept resolutions
    for res in report.concept_resolutions:
        conf_color = "green" if res.confidence >= 0.8 else "yellow" if res.confidence >= 0.6 else "red"
        console.print(
            f"\n[bold]{res.input_concept}[/] → [italic]{res.resolved_concept}[/] "
            f"(confidence: [{conf_color}]{res.confidence:.2f}[/{conf_color}])"
        )
        console.print(f"  Synonyms: {', '.join(res.synonyms[:5]) or 'none'}")
        console.print(f"  Included: {', '.join(res.included_subtypes[:5]) or 'none'}")
        if res.excluded_or_flagged:
            for f in res.excluded_or_flagged[:3]:
                console.print(f"  [red]Excluded:[/] {f.concept} — {f.reason}")
        if res.mapping_warning:
            console.print(f"  [yellow]⚠ {res.mapping_warning}[/]")

    # Code mappings
    if report.code_mappings:
        ctable = Table(title="Code Mappings", show_lines=True)
        ctable.add_column("System")
        ctable.add_column("Code")
        ctable.add_column("Label")
        for c in report.code_mappings[:15]:
            ctable.add_row(c.system, c.code, c.label)
        console.print(ctable)

    # Results
    r = report.results
    console.print(f"\n[bold green]Total matching patients:[/] {r.total_matching_patients}")
    if r.breakdown:
        console.print(f"  By gender: {dict(r.breakdown.by_gender)}")
        console.print(f"  By age band: {dict(r.breakdown.by_age_band)}")

    # Patient evidence (truncated)
    if r.patients:
        console.print(f"\n[bold]Patient Evidence[/] (showing first 3):")
        for p in r.patients[:3]:
            console.print(f"  [cyan]{p.patient_id}[/]")
            for e in p.matched_evidence:
                val = f" = {e.value}" if e.value is not None else ""
                console.print(f"    • {e.criterion}: {e.matched_code} ({e.matched_label}){val} on {e.date}")

    # Warnings
    if report.warnings:
        console.print("\n[bold yellow]Warnings / Ambiguity:[/]")
        for w in report.warnings:
            console.print(f"  ⚠  {w}")

    # Reasoning trace
    console.print("\n[bold dim]Reasoning Trace:[/]")
    for t in report.reasoning_trace:
        console.print(f"  [dim]{t}[/]")


def _save_report(label: str, report, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = label.lower().replace(" ", "_") + ".json"
    path = out_dir / filename
    with open(path, "w") as f:
        json.dump(report.model_dump(), f, indent=2, default=str)
    console.print(f"[dim]Saved → {path}[/]")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Agentic Clinical Feasibility Prototype"
    )
    parser.add_argument("query", nargs="?", help="Free-form eligibility query")
    parser.add_argument(
        "--examples", action="store_true",
        help="Run all 5 required example queries"
    )
    parser.add_argument(
        "--no-save", action="store_true",
        help="Skip saving JSON output files"
    )
    args = parser.parse_args()

    _check_env()

    # Import here so env check runs first
    from src.orchestrator import run

    if args.examples:
        for label, query in EXAMPLES:
            console.print(f"\n[bold magenta]Running {label}...[/]\n")
            try:
                report = run(query)
                _print_report(label, report)
                if not args.no_save:
                    _save_report(label, report, Path("examples"))
            except Exception as e:
                console.print(f"[bold red]Error running {label}:[/] {e}")
    elif args.query:
        report = run(args.query)
        _print_report("Result", report)
        if not args.no_save:
            _save_report("custom_query", report, Path("examples"))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
