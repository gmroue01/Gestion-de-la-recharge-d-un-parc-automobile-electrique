"""Generate the instances of an experiment described by a sweep file.

Usage:
    python scripts/generate_sweep.py configs/sweeps/first_metrics.yaml
    python scripts/generate_sweep.py configs/sweeps/first_metrics.yaml --out instances --force

Output, in <out>/<name>/:
    manifest.csv            one row per (series, value, seed), with the file
    reference/<seed>.json   instances of the reference configuration, shared
                            by every series (generated once)
    <series>/<parameter>=<value>_s<seed>.json
"""

import argparse
import csv
import shutil
import sys
from pathlib import Path

from ev_charging_sim.simulation.config import EnvironmentConfig
from ev_charging_sim.simulation.export import save_instance
from ev_charging_sim.simulation.generator import generate
from ev_charging_sim.simulation.sweep import load_sweep, sweep_points

MANIFEST_COLUMNS = [
    "series", "parameter", "value", "seed",
    "employees", "vehicles", "stations", "ratio", "rho", "delta",
    "file",
]


def manifest_row(series: str, parameter: str, value, seed: int,
                 config: EnvironmentConfig, file: Path) -> dict:
    """Row of the manifest: the parameters of an instance and its file."""
    return {
        "series": series,
        "parameter": parameter,
        "value": value,
        "seed": seed,
        "employees": config.employees.count,
        "vehicles": config.vehicles.count,
        "stations": config.stations.count,
        "ratio": config.vehicles.count / config.stations.count,
        "rho": config.meetings.rate,
        "delta": config.charging.diversity,
        "file": file.as_posix(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sweep", type=Path, help="sweep file (YAML)")
    parser.add_argument("--out", type=Path, default=Path("instances"),
                        help="output root folder (default: instances)")
    parser.add_argument("--force", action="store_true",
                        help="delete the experiment folder if it already exists")
    args = parser.parse_args()

    # Every configuration is validated before anything is written.
    sweep, reference = load_sweep(args.sweep)
    points = sweep_points(sweep, reference)
    seeds = sweep.seeds.values

    out = args.out / sweep.name
    if out.exists():
        if not args.force:
            print(f"error: {out} already exists (use --force to replace it)", file=sys.stderr)
            return 1
        shutil.rmtree(out)

    width = len(str(seeds[-1]))
    rows = []
    n_files = 0
    reference_done = False
    for point in points:
        is_reference = point.config == reference
        for seed in seeds:
            if is_reference:
                file = Path("reference") / f"s{seed:0{width}d}.json"
            else:
                file = Path(point.series) / f"{point.parameter}={point.value}_s{seed:0{width}d}.json"
            # The reference instances are written once and listed in every series.
            if not (is_reference and reference_done):
                save_instance(generate(point.config, seed), out / file)
                n_files += 1
            rows.append(manifest_row(point.series, point.parameter, point.value,
                                     seed, point.config, file))
        reference_done = reference_done or is_reference
        print(f"{point.series:>8}  {point.parameter}={point.value}"
              f"{'  (reference)' if is_reference else ''}")

    with open(out / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"{len(points)} configurations x {len(seeds)} seeds: "
          f"{n_files} files, {len(rows)} manifest rows in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
