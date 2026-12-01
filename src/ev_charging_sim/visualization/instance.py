"""Figures of a generated instance: agenda Gantt chart and summary of the draws.

Depends only on the shared schema, so it can display any instance, whether it
comes from the generator or from a JSON file.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patches import Patch

from ..schema import Instance

# Reference palette (light mode): categorical slots 1-2, neutral surfaces and text inks.
MEETING = "#257de0"     # series 1 (blue)
SECONDARY = "#f47230"   # series 2 (orange)
LUNCH = "#d9d9d9"
LUNCH_EDGE = "#9c9c9c"
FREE = "#f3f3f3"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e5e5e5"

ROW_HEIGHT = 0.6


def _style(ax: Axes) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=TEXT_2, length=0)
    ax.title.set_color(TEXT)


def _runs(slots: list[int]) -> list[tuple[int, int]]:
    """Consecutive runs of sorted slots, as (start, length)."""
    runs: list[tuple[int, int]] = []
    for t in slots:
        if runs and runs[-1][0] + runs[-1][1] == t:
            runs[-1] = (runs[-1][0], runs[-1][1] + 1)
        else:
            runs.append((t, 1))
    return runs


def _hour_ticks(instance: Instance) -> tuple[list[float], list[str]]:
    day = instance.day
    start = datetime.combine(datetime.min, day.start)
    ticks, labels = [], []
    for t in range(day.n_slots + 1):
        moment = start + timedelta(minutes=t * day.slot_minutes)
        if moment.minute == 0:
            ticks.append(t)
            labels.append(f"{moment:%H:%M}")
    return ticks, labels


def plot_agendas(instance: Instance, ax: Axes | None = None) -> Figure:
    """Gantt chart of the agendas: one row per employee, meetings, lunch, free slots.

    The right margin gives the vehicle of each employee: P_v and Q_v.
    """
    n_e, n = len(instance.employees), instance.day.n_slots
    if ax is None:
        _, ax = plt.subplots(figsize=(11, 1.2 + 0.45 * n_e), layout="constrained")
    fig = ax.figure

    vehicle_of = {v.owner: v for v in instance.vehicles}
    lunch = _runs(instance.day.lunch_slots)
    for row, employee in enumerate(instance.employees):
        y = row - ROW_HEIGHT / 2
        ax.broken_barh([(0, n)], (y, ROW_HEIGHT), facecolor=FREE, edgecolor="none")
        ax.broken_barh(lunch, (y, ROW_HEIGHT), facecolor=LUNCH, edgecolor=LUNCH_EDGE,
                       hatch="///", linewidth=0)
        ax.broken_barh(_runs(employee.meeting_slots), (y, ROW_HEIGHT), facecolor=MEETING,
                       edgecolor="white", linewidth=1)
        v = vehicle_of[employee.id]
        ax.text(n + 0.4, row, f"{v.max_power_kw:g} kW · {v.demand_kwh:.1f} kWh",
                va="center", ha="left", fontsize=9, color=TEXT_2)

    ax.set_xlim(0, n)
    ax.set_ylim(n_e - 0.5, -0.5)  # employee 0 at the top
    ax.set_yticks(range(n_e), [f"e{e.id}" for e in instance.employees])
    ticks, labels = _hour_ticks(instance)
    ax.set_xticks(ticks, labels)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    _style(ax)

    stations = ", ".join(f"{s.max_power_kw:g}" for s in instance.stations)
    ax.set_title(
        f"Instance {instance.id} : agendas de {n_e} employés  "
        f"({len(instance.stations)} borne(s) : {stations} kW)",
        loc="left", fontsize=11,
    )
    ax.annotate("P_v · Q_v", xy=(1, 1), xycoords="axes fraction", xytext=(8, 4),
                textcoords="offset points", ha="left", va="bottom", fontsize=9, color=TEXT_2)
    fig.legend(
        handles=[
            Patch(facecolor=MEETING, label="Réunion (A_e)"),
            Patch(facecolor=LUNCH, edgecolor=LUNCH_EDGE, hatch="///", label="Pause déjeuner (T_L)"),
            Patch(facecolor=FREE, edgecolor=GRID, label="Disponible"),
        ],
        loc="outside lower center", ncol=3, frameon=False, fontsize=9, labelcolor=TEXT_2,
    )
    return fig


def _reference_line(ax: Axes, y: float, label: str, style: str) -> None:
    ax.axhline(y, color=TEXT_2, linewidth=1, linestyle=style)
    ax.annotate(label, xy=(1, y), xycoords=("axes fraction", "data"), xytext=(0, 2),
                textcoords="offset points", ha="right", va="bottom", fontsize=9, color=TEXT_2,
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})


def plot_instance_summary(instance: Instance) -> Figure:
    """Three panels: meeting rate per employee, Q_v per vehicle, counts per power level.

    Reference lines (rho, Q_bar, Q_max) come from the generator config stored in
    the instance metadata, when present.
    """
    config = instance.metadata.get("config", {})
    fig, (ax_rate, ax_q, ax_p) = plt.subplots(
        1, 3, figsize=(13, 3.8), layout="constrained", gridspec_kw={"width_ratios": [1, 1, 1.1]}
    )

    # Realized meeting rate |A_e| / |T_dispo|
    n_avail = len(instance.available_slots)
    ids = [e.id for e in instance.employees]
    rates = [len(e.meeting_slots) / n_avail for e in instance.employees]
    ax_rate.bar(ids, rates, color=MEETING, width=0.7)
    ax_rate.set_ylim(0, 1)
    if "meeting_rate" in config:
        _reference_line(ax_rate, config["meeting_rate"], f"ρ = {config['meeting_rate']:g}", "--")
    ax_rate.set_title("Taux de réunion |A_e| / |T_dispo|", loc="left", fontsize=10)
    ax_rate.set_xlabel("employé e", color=TEXT_2)

    # Charge demand Q_v
    ids = [v.id for v in instance.vehicles]
    ax_q.bar(ids, [v.demand_kwh for v in instance.vehicles], color=MEETING, width=0.7)
    if "max_charge_demand" in config:
        q_max = config["max_charge_demand"]
        _reference_line(ax_q, q_max / 2, f"Q̄ = {q_max / 2:g}", "--")
        _reference_line(ax_q, q_max, f"Q_max = {q_max:g}", ":")
        ax_q.set_ylim(0, q_max * 1.05)
    ax_q.set_title("Demande de charge Q_v (kWh)", loc="left", fontsize=10)
    ax_q.set_xlabel("véhicule v", color=TEXT_2)

    # Power levels: how many vehicles / stations at each power
    p_v = Counter(v.max_power_kw for v in instance.vehicles)
    p_b = Counter(s.max_power_kw for s in instance.stations)
    levels = sorted(p_v | p_b)
    x = range(len(levels))
    w = 0.38
    ax_p.bar([i - w / 2 - 0.01 for i in x], [p_v[p] for p in levels], width=w, color=MEETING,
             label="véhicules (P_v)")
    ax_p.bar([i + w / 2 + 0.01 for i in x], [p_b[p] for p in levels], width=w, color=SECONDARY,
             label="bornes (P_b)")
    ax_p.set_xticks(list(x), [f"{p:g}" for p in levels])
    ax_p.yaxis.get_major_locator().set_params(integer=True)
    ax_p.set_title("Effectifs par puissance (kW)", loc="left", fontsize=10)
    ax_p.legend(frameon=False, fontsize=9, labelcolor=TEXT_2)

    for ax in (ax_rate, ax_q):
        ax.set_xticks(ids)
    for ax in (ax_rate, ax_q, ax_p):
        ax.yaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        _style(ax)

    fig.suptitle(f"Instance {instance.id} : tirages", x=0.01, ha="left", fontsize=11, color=TEXT)
    return fig


def save_figure(fig: Figure, path: str | Path, dpi: int = 150) -> None:
    """Save a figure (format from the extension: .png, .pdf, .svg...) and release it."""
    fig.savefig(path, dpi=dpi, facecolor="white")
    plt.close(fig)
