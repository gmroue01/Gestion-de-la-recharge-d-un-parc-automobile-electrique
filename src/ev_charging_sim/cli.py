"""Command line interface: ``ev-charging-sim`` (or ``python -m ev_charging_sim``).

    ev-charging-sim generate configs/default.yaml -n 10 --out agendas --plot
    ev-charging-sim plot agendas/instance_0.json agendas/instance_3.json
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

FIGURE_FORMATS = ("png", "pdf", "svg")


def _plot(instance, out_dir: Path, fmt: str) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")  # files only, no window
    from .visualization import plot_agendas, plot_instance_summary, save_figure

    paths = [out_dir / f"agendas_{instance.id}.{fmt}", out_dir / f"summary_{instance.id}.{fmt}"]
    save_figure(plot_agendas(instance), paths[0])
    save_figure(plot_instance_summary(instance), paths[1])
    return paths


def _generate(args: argparse.Namespace) -> int:
    from .schema import save_instance
    from .simulation import generate_instance, load_config

    config = load_config(args.config)
    args.out.mkdir(parents=True, exist_ok=True)
    for index in range(args.start, args.start + args.n):
        instance = generate_instance(config, index)
        path = args.out / f"instance_{index}.json"
        save_instance(instance, path)
        written = [path] + (_plot(instance, args.out, args.format) if args.plot else [])
        print(f"instance {index}: |E| = {len(instance.employees)}, |B| = {len(instance.stations)}"
              f"  ->  {', '.join(p.name for p in written)}")
    print(f"{args.n} instance(s) written to {args.out}")
    return 0


def _plot_files(args: argparse.Namespace) -> int:
    from .schema import load_instance

    for path in args.instances:
        out_dir = args.out or path.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        written = _plot(load_instance(path), out_dir, args.format)
        print(f"{path.name}  ->  {', '.join(str(p) for p in written)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ev-charging-sim",
        description="Simulation environment for scheduling the charging of an EV fleet.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="draw instances from a YAML configuration")
    gen.add_argument("config", type=Path, help="YAML configuration file")
    gen.add_argument("-n", type=int, default=1, help="number of instances (default: 1)")
    gen.add_argument("--start", type=int, default=0,
                     help="index of the first instance (default: 0); instance i is the same "
                          "whatever n")
    gen.add_argument("--out", type=Path, default=Path("agendas"),
                     help="output directory (default: agendas)")
    gen.add_argument("--plot", action="store_true",
                     help="also draw the agenda Gantt chart and the summary of each instance")
    gen.add_argument("--format", choices=FIGURE_FORMATS, default="png",
                     help="figure format (default: png)")
    gen.set_defaults(func=_generate)

    plot = sub.add_parser("plot", help="draw the figures of existing JSON instances")
    plot.add_argument("instances", type=Path, nargs="+", help="instance JSON file(s)")
    plot.add_argument("--out", type=Path, default=None,
                      help="output directory (default: next to each instance)")
    plot.add_argument("--format", choices=FIGURE_FORMATS, default="png",
                      help="figure format (default: png)")
    plot.set_defaults(func=_plot_files)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "n", 1) < 1:
        parser.error("-n must be >= 1")
    if getattr(args, "start", 0) < 0:
        parser.error("--start must be >= 0")
    try:
        return args.func(args)
    except ValidationError as error:
        print(f"error: invalid data\n{error}", file=sys.stderr)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
