"""Instance generator G(theta, s).

Randomness: the config seed s feeds a ``numpy.random.SeedSequence``, spawned
into one child per instance, then one grandchild per component (sizes,
powers, demands, agendas). Instance i is therefore the same whatever the
number of instances generated, and changing how agendas are drawn does not
change the demands of the same instance.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from ..schema import Day, Employee, Instance, Station, Vehicle
from ..versions import environment_versions
from .config import EnvironmentConfig

_COMPONENTS = ("sizes", "powers", "demands", "agendas")


def generate_agenda(
    rho: float,
    kappa: float,
    available_slots: Sequence[int],
    durations_slots: Sequence[int],
    rng: np.random.Generator,
) -> list[int]:
    """Return A_e, the sorted meeting slots of one employee.

    rho_e ~ Beta(kappa*rho, kappa*(1-rho)) (rho_e = rho when rho is 0 or 1),
    then meetings of durations drawn in D are placed on free slots of
    T_dispo, without overlap, until |A_e| reaches round(rho_e * |T_dispo|).
    A meeting is never longer than what remains to reach the target, so the
    target is not exceeded; placement stops early only when no remaining
    duration fits anywhere.
    """
    if rho <= 0:
        return []
    rho_e = 1.0 if rho >= 1 else float(rng.beta(kappa * rho, kappa * (1 - rho)))
    target = round(rho_e * len(available_slots))

    free = set(available_slots)
    busy: set[int] = set()
    while (remaining := target - len(busy)) > 0:
        candidates = [d for d in durations_slots if d <= remaining]
        while candidates:
            d = candidates[rng.integers(len(candidates))]
            starts = [s for s in sorted(free) if all(s + k in free for k in range(d))]
            if starts:
                start = starts[rng.integers(len(starts))]
                block = set(range(start, start + d))
                busy |= block
                free -= block
                break
            candidates.remove(d)  # d fits nowhere any more: try a shorter one
        else:
            break  # no duration fits: rate slightly below rho_e
    return sorted(busy)


def charge_cap(vehicle_power: float, station_powers: Sequence[float], slot_minutes: int,
               n_slots: int) -> float:
    """Max energy (kWh) vehicle v can absorb in the day: min(P_v, max_b P_b) * Delta/60 * |T|."""
    return min(vehicle_power, max(station_powers)) * slot_minutes / 60 * n_slots


def generate_demand(delta: float, q_max: float, cap: float, rng: np.random.Generator) -> float:
    """Return Q_v ~ U[(1-delta) Q_bar, (1+delta) Q_bar] conditioned on Q_v <= cap, Q_bar = Q_max/2.

    Conditioning a uniform law on Q_v <= cap is the same as drawing uniformly on
    [low, min(high, cap)]: equivalent to rejection sampling, without the loop.
    """
    q_bar = q_max / 2
    low, high = (1 - delta) * q_bar, min((1 + delta) * q_bar, cap)
    if high < low:
        raise ValueError(
            f"no feasible demand: lowest draw {low:g} kWh > cap {cap:g} kWh; "
            "revise Q_max, the powers or the length of the day"
        )
    if high == low:
        return low
    q = 0.0
    while q <= 0:  # Q_v in ]0, Q_max]; only possible when delta = 1
        q = float(rng.uniform(low, high))
    return q


def generate_instance(config: EnvironmentConfig, index: int) -> Instance:
    """Draw instance number ``index`` (reproducible from config.seed and index)."""
    instance_seq = np.random.SeedSequence(config.seed, spawn_key=(index,))
    rngs = dict(zip(_COMPONENTS, (np.random.default_rng(s) for s in instance_seq.spawn(4))))
    day_cfg = config.day

    # Sizes: |E| = |V| and |B|, uniform in their ranges.
    r = rngs["sizes"]
    n_employees = int(r.integers(config.employees.min, config.employees.max, endpoint=True))
    n_stations = int(r.integers(config.stations.min, config.stations.max, endpoint=True))

    # Powers: P_b and P_v, uniform in their allowed sets.
    r = rngs["powers"]
    station_powers = [float(p) for p in r.choice(config.station_powers, size=n_stations)]
    vehicle_powers = [float(p) for p in r.choice(config.vehicle_powers, size=n_employees)]

    # Demands Q_v, according to delta.
    r = rngs["demands"]
    demands = [
        generate_demand(
            config.demand_diversity,
            config.max_charge_demand,
            charge_cap(p_v, station_powers, day_cfg.slot_minutes, day_cfg.n_slots),
            r,
        )
        for p_v in vehicle_powers
    ]

    # Agendas A_e, independent between employees, according to rho and kappa.
    r = rngs["agendas"]
    available = day_cfg.available_slots
    agendas = [
        generate_agenda(config.meeting_rate, config.meeting_rate_concentration, available,
                        config.meeting_durations_slots, r)
        for _ in range(n_employees)
    ]

    return Instance(
        id=index,
        day=Day(
            start=day_cfg.start,
            slot_minutes=day_cfg.slot_minutes,
            n_slots=day_cfg.n_slots,
            lunch_slots=list(day_cfg.lunch_slots),
        ),
        employees=[Employee(id=e, meeting_slots=a) for e, a in enumerate(agendas)],
        # e(v) = v: employees are exchangeable, so the identity is a valid bijection.
        vehicles=[
            Vehicle(id=v, owner=v, max_power_kw=p, demand_kwh=q)
            for v, (p, q) in enumerate(zip(vehicle_powers, demands))
        ],
        stations=[Station(id=b, max_power_kw=p) for b, p in enumerate(station_powers)],
        metadata={
            "seed": config.seed,
            "index": index,
            "config": config.model_dump(mode="json"),
            "versions": environment_versions(),
        },
    )


def generate_instances(config: EnvironmentConfig, n: int) -> list[Instance]:
    """Draw instances 0, ..., n-1."""
    return [generate_instance(config, i) for i in range(n)]
