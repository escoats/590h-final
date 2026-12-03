"""Consolidate immutable run records without assuming a Harbor result schema."""

import argparse
import json
from pathlib import Path
from typing import Any, cast


def read_object(path: Path) -> dict[str, Any]:
    """Read a JSON object, rejecting other document shapes."""
    value: Any = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return cast(dict[str, Any], value)


def consolidate(root: Path) -> list[dict[str, Any]]:
    """Keep missing artifacts explicit and retain all recorded totals."""
    records: list[dict[str, Any]] = []
    for metadata_path in sorted((root / "runs").glob("*/*/metadata.json")):
        directory = metadata_path.parent
        metadata = read_object(metadata_path)
        result_path = directory / "harbor" / "result.json"
        metrics_path = directory / "metrics.jsonl"
        totals: list[dict[str, Any]] = []
        seen: set[str] = set()
        if metrics_path.exists():
            for line_number, line in enumerate(metrics_path.read_text().splitlines(), 1):
                if not line.strip():
                    continue
                event: Any = json.loads(line)
                if not isinstance(event, dict):
                    raise ValueError(f"Expected object: {metrics_path}:{line_number}")
                event = cast(dict[str, Any], event)
                if event.get("event") == "run_end":
                    run_id = event.get("run_id")
                    if not isinstance(run_id, str) or run_id in seen:
                        raise ValueError(
                            f"Missing or duplicate run_id: {metrics_path}:{line_number}"
                        )
                    seen.add(run_id)
                    totals.append(event)
        records.append(
            {
                "path": str(directory.relative_to(root)),
                "metadata": metadata,
                "harbor_result": read_object(result_path) if result_path.exists() else None,
                "research_totals": totals if metrics_path.exists() else None,
            }
        )
    return records


def main() -> None:
    """Write a reproducible combined JSON artifact."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root: Path = args.root
    records = consolidate(root)
    output = root / "analysis" / "generated" / "runs.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(records, indent=2) + "\n")
    print(f"Consolidated {len(records)} runs into {output}")


if __name__ == "__main__":
    main()
