"""Random generation of the charging durations C_v (in slots).

Given theta, the C_v, v in V, are i.i.d.:

    C_bar = (C_min + C_max) / 2,   h = (C_max - C_min) / 2
    U_v ~ U[C_bar - delta * h, C_bar + delta * h]
    C_v = floor(U_v + 1/2)          (nearest integer)

Since [C_bar - h, C_bar + h] = [C_min, C_max], every C_v lies in
C = {C_min, ..., C_max}: every drawn duration is feasible, none is rejected.
"""

import numpy as np

from .config import ChargingConfig, EnvironmentConfig


def draw_charge_durations(
    rng: np.random.Generator, charging: ChargingConfig, n_vehicles: int
) -> np.ndarray:
    """Draw C_v for n_vehicles vehicles: a vector of integers in C."""
    c_min, c_max = charging.min_slots, charging.max_slots
    middle = (c_min + c_max) / 2  # C_bar
    half_width = (c_max - c_min) / 2  # h
    spread = charging.diversity * half_width  # delta * h
    u = rng.uniform(middle - spread, middle + spread, size=n_vehicles)  # U_v
    return np.floor(u + 0.5).astype(int)  # C_v


def draw_all_charge_durations(
    rng: np.random.Generator, config: EnvironmentConfig
) -> np.ndarray:
    """Draw the vector (C_v), v in V, from the environment configuration."""
    return draw_charge_durations(rng, config.charging, config.vehicles.count)
