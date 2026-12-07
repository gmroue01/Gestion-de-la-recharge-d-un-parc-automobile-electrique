"""Instance generator G(theta, s): parameters theta and seed s -> instance.

The same theta and the same seed always give the same instance.
"""

from dataclasses import dataclass

import numpy as np

from .agenda import draw_agendas
from .charging import draw_all_charge_durations
from .config import EnvironmentConfig
from .relation import build_relation


@dataclass(frozen=True, eq=False)
class Instance:
    """One generated instance.

    Temporary home: it will move to the schema module, shared with the
    models, when the JSON export is written.
    """

    config: EnvironmentConfig  # theta
    seed: int  # s
    relation: np.ndarray  # R, pairs (e, v) of shape (|R|, 2)
    agendas: np.ndarray  # A in {0, 1}^(E x T), values of SlotType
    meeting_rates: np.ndarray  # rho_e, one per employee
    meeting_budgets: np.ndarray  # B_e, one per employee
    charge_slots: np.ndarray  # C_v, one per vehicle (number of slots)


def check_seed(seed: object) -> int:
    """Return the seed if it is an integer >= 0 (what numpy accepts)."""
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
        raise TypeError(f"seed must be an integer, got {seed!r}")
    if seed < 0:
        raise ValueError(f"seed must be >= 0, got {seed}")
    return int(seed)


def generate(config: EnvironmentConfig, seed: int) -> Instance:
    """Generate one instance from the parameters theta and the seed s.

    Each random component gets its own independent generator, spawned from
    the seed in a fixed order. A new component must be added at the end of
    the spawn, so that the existing components keep the same draws.
    """
    seed = check_seed(seed)
    agenda_rng, charging_rng = np.random.default_rng(seed).spawn(2)

    # R is a fixed bijection: it needs no random generator.
    relation = build_relation(config.employees.count, config.vehicles.count)
    agendas, draws = draw_agendas(agenda_rng, config)
    charge_slots = draw_all_charge_durations(charging_rng, config)

    return Instance(
        config=config,
        seed=seed,
        relation=relation,
        agendas=agendas,
        meeting_rates=np.array([d.rate for d in draws]),
        meeting_budgets=np.array([d.budget for d in draws]),
        charge_slots=charge_slots,
    )
