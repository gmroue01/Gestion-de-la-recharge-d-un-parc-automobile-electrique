"""Random generation of the employee agendas.

The agendas form a matrix A in {0, 1}^(E x T): row e is the agenda alpha_e of
employee e, column t is slot t (column index t - 1, since T = {1, ..., |T|}).
Given theta, the rows are i.i.d.:

    rho_e ~ Beta(kappa * rho, kappa * (1 - rho))
    alpha_e | rho_e ~ A(rho_e; Delta, B_e, D_meeting)

where A is the meeting placement procedure of draw_agenda.
"""

import math
from typing import NamedTuple

import numpy as np

from .config import DayConfig, EnvironmentConfig, MeetingsConfig, SlotType


class AgendaDraw(NamedTuple):
    """One employee's draw: the agenda and the values that produced it."""

    rate: float  # rho_e
    budget: int  # B_e, number of meeting slots aimed at
    agenda: np.ndarray  # alpha_e in {0, 1}^T, values of SlotType


def lunch_mask(day: DayConfig) -> np.ndarray:
    """Boolean vector of length |T|: True for the slots of the lunch break."""
    mask = np.zeros(day.n_slots, dtype=bool)
    for t in day.lunch_slots:
        mask[t - 1] = True
    return mask


def draw_meeting_rate(rng: np.random.Generator, meetings: MeetingsConfig) -> float:
    """Draw rho_e ~ Beta(kappa * rho, kappa * (1 - rho)), of mean rho.

    The Beta law needs 0 < rho < 1 and a finite kappa; otherwise rho_e = rho.
    """
    rho, kappa = meetings.rate, meetings.concentration
    if rho in (0.0, 1.0) or math.isinf(kappa):
        return rho
    return float(rng.beta(kappa * rho, kappa * (1 - rho)))


def valid_starts(free: np.ndarray, length: int) -> np.ndarray:
    """S_k: indices s such that the slots s, ..., s + length - 1 are all free."""
    if length > free.size:
        return np.empty(0, dtype=int)
    windows = np.lib.stride_tricks.sliding_window_view(free, length)
    return np.flatnonzero(windows.all(axis=1))


def draw_agenda(
    rng: np.random.Generator, day: DayConfig, meetings: MeetingsConfig
) -> AgendaDraw:
    """Draw the agenda of one employee.

    1. rho_e ~ Beta(kappa * rho, kappa * (1 - rho)).
    2. Budget B_e = floor(rho_e * |T_dispo|), T_dispo = slots outside lunch.
    3. Draw k = 1, 2, ... while the remaining budget r_(k-1) > 0:
       - d_k uniform among the durations of D_meeting with d / Delta <= r_(k-1);
       - s_k uniform in S_k, the starts where the meeting fits in
         T_dispo without overlapping R_e^(k-1);
       - if S_k is empty, draw again among the strictly shorter durations;
         if none fits, stop with |R_e| < B_e.
    4. Lunch slots and meeting slots are UNAVAILABLE, the others AVAILABLE.
    """
    lunch = lunch_mask(day)
    n_dispo = int((~lunch).sum())  # |T_dispo|

    rate = draw_meeting_rate(rng, meetings)
    budget = math.floor(rate * n_dispo)  # B_e

    # Meeting durations in slots: d / Delta.
    lengths = [d // day.slot_minutes for d in meetings.durations]

    occupied = np.zeros(day.n_slots, dtype=bool)  # R_e^(k)
    while (remaining := budget - int(occupied.sum())) > 0:  # r_(k-1)
        candidates = [n for n in lengths if n <= remaining]
        placed = False
        while candidates:
            length = int(rng.choice(candidates))  # d_k / Delta
            starts = valid_starts(~lunch & ~occupied, length)  # S_k
            if starts.size:
                start = int(rng.choice(starts))  # s_k
                occupied[start : start + length] = True
                placed = True
                break
            # S_k is empty: only strictly shorter meetings may still fit.
            candidates = [n for n in candidates if n < length]
        if not placed:
            break  # no duration fits: |R_e| < B_e

    agenda = np.full(day.n_slots, SlotType.AVAILABLE, dtype=np.int8)
    agenda[lunch | occupied] = SlotType.UNAVAILABLE
    return AgendaDraw(rate=rate, budget=budget, agenda=agenda)


def draw_agendas(
    rng: np.random.Generator, config: EnvironmentConfig
) -> tuple[np.ndarray, list[AgendaDraw]]:
    """Draw the agenda matrix A in {0, 1}^(E x T), one i.i.d. row per employee.

    Each employee gets its own child generator, so that employee e's agenda
    does not depend on how many random numbers the other employees used.
    """
    children = rng.spawn(config.employees.count)
    draws = [draw_agenda(child, config.day, config.meetings) for child in children]
    matrix = np.stack([d.agenda for d in draws])
    return matrix, draws
