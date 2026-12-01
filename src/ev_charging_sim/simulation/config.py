"""Environment configuration: nature, domain and constraints of the variables.

A configuration describes the *space* of instances the generator may draw
from (ranges and hyperparameters), not one instance. It is read from a YAML
file and validated by Pydantic: any value outside its domain, or any broken
constraint between variables, raises a ``pydantic.ValidationError`` that names
the faulty field.

Notation (see README):

======================  ===============================  ======================
Field                   Notation                         Domain
======================  ===============================  ======================
``employees``           |E| in {E_min, ..., E_max}       N*
(vehicles)              |V| = |E|                        derived, e is bijective
``stations``            |B| in {B_min, ..., B_max}       N*
``day.start``           h_start                          HH:MM, 24 h
``day.end``             h_end                            HH:MM, 24 h, > h_start
``day.slot_minutes``    Delta                            N*, divides h_end - h_start
``day.lunch``           T_L = {tau : 12:00 <= tau < 13:00}  h_start <= 12:00 < 13:00 <= h_end
``station_powers``      allowed values of P_b            non-empty subset of P
``vehicle_powers``      allowed values of P_v            non-empty subset of P
``max_charge_demand``   Q_max (kWh), Q_v in ]0, Q_max]   R+*
``meeting_rate``        rho                              [0, 1]
``meeting_rate_conc..`` kappa                            R+*
``meeting_durations``   D (min)                          multiples of Delta
``demand_diversity``    delta                            [0, 1]
======================  ===============================  ======================
"""

from __future__ import annotations

import re
from datetime import datetime, time
from pathlib import Path
from typing import Annotated, Any

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator

# --- Power sets (kW) ---------------------------------------------------------

AC_POWERS_KW: frozenset[float] = frozenset({3.7, 7.4, 11.0, 22.0})
"""P_AC: standard AC charging powers."""

DC_POWERS_KW: frozenset[float] = frozenset({50.0, 150.0, 350.0})
"""P_DC: standard DC charging powers."""

POWERS_KW: frozenset[float] = AC_POWERS_KW | DC_POWERS_KW
"""P = P_AC ∪ P_DC: every allowed value of P_b and P_v."""

YAML_SUFFIXES = (".yaml", ".yml")

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _parse_hhmm(value: Any) -> time:
    if isinstance(value, time):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        # PyYAML reads an unquoted 17:00 as the base-60 integer 1020.
        raise ValueError("time read as a number: write it between quotes, e.g. \"17:00\"")
    if not isinstance(value, str) or not _HHMM.match(value):
        raise ValueError("expected a 24 h time 'HH:MM', e.g. \"08:00\"")
    return datetime.strptime(value, "%H:%M").time()


HHMM = Annotated[time, BeforeValidator(_parse_hhmm)]
"""A 24 h time of day, written "HH:MM" (quoted) in YAML."""


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


class _StrictModel(BaseModel):
    """Base model: strict types, unknown keys rejected, immutable."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class IntRange(_StrictModel):
    """Integer interval {min, ..., max} ⊂ N*."""

    min: Annotated[int, Field(ge=1)]
    max: Annotated[int, Field(ge=1)]

    @model_validator(mode="after")
    def _check_order(self) -> IntRange:
        if self.min > self.max:
            raise ValueError(f"min ({self.min}) must be <= max ({self.max})")
        return self


class LunchConfig(_StrictModel):
    """Lunch break [start, end): no meeting may be scheduled in it."""

    start: HHMM = Field(default=time(12, 0), description="Lunch start, 'HH:MM' (24 h)")
    end: HHMM = Field(default=time(13, 0), description="Lunch end, 'HH:MM' (24 h)")

    @model_validator(mode="after")
    def _check_order(self) -> LunchConfig:
        if self.start >= self.end:
            raise ValueError(f"start ({self.start:%H:%M}) must be before end ({self.end:%H:%M})")
        return self


class DayConfig(_StrictModel):
    """Working day [h_start, h_end) cut into slots of Delta minutes."""

    start: HHMM = Field(description="h_start, 'HH:MM' (24 h)")
    end: HHMM = Field(description="h_end, 'HH:MM' (24 h)")
    slot_minutes: Annotated[int, Field(ge=1, description="Delta, in minutes")]
    lunch: LunchConfig = Field(default_factory=LunchConfig, description="T_L")

    @model_validator(mode="after")
    def _check_day(self) -> DayConfig:
        if self.start >= self.end:
            raise ValueError(f"start ({self.start:%H:%M}) must be before end ({self.end:%H:%M})")
        if self.duration_minutes % self.slot_minutes != 0:
            raise ValueError(
                f"slot_minutes ({self.slot_minutes}) must divide the day length "
                f"({self.duration_minutes} min)"
            )
        if not (self.start <= self.lunch.start and self.lunch.end <= self.end):
            raise ValueError(
                f"lunch ({self.lunch.start:%H:%M}-{self.lunch.end:%H:%M}) must lie within "
                f"the working day ({self.start:%H:%M}-{self.end:%H:%M})"
            )
        for bound in (self.lunch.start, self.lunch.end):
            if (_minutes(bound) - _minutes(self.start)) % self.slot_minutes != 0:
                raise ValueError(
                    f"lunch bound {bound:%H:%M} is not on a slot boundary "
                    f"(slots of {self.slot_minutes} min from {self.start:%H:%M})"
                )
        return self

    @property
    def duration_minutes(self) -> int:
        """h_end - h_start, in minutes."""
        return _minutes(self.end) - _minutes(self.start)

    @property
    def n_slots(self) -> int:
        """|T| = (h_end - h_start) / Delta."""
        return self.duration_minutes // self.slot_minutes

    @property
    def lunch_slots(self) -> range:
        """T_L as 0-based slot indices (slot tau starts at h_start + tau * Delta)."""
        first = (_minutes(self.lunch.start) - _minutes(self.start)) // self.slot_minutes
        last = (_minutes(self.lunch.end) - _minutes(self.start)) // self.slot_minutes
        return range(first, last)

    @property
    def available_slots(self) -> list[int]:
        """T_dispo = T minus T_L, as sorted 0-based slot indices."""
        lunch = self.lunch_slots
        return [t for t in range(self.n_slots) if t not in lunch]

    @property
    def longest_free_run(self) -> int:
        """Length (in slots) of the longest run of consecutive slots of T_dispo."""
        best = run = 0
        lunch = self.lunch_slots
        for t in range(self.n_slots):
            run = 0 if t in lunch else run + 1
            best = max(best, run)
        return best


def _check_powers(values: list[float]) -> list[float]:
    unknown = sorted(set(values) - POWERS_KW)
    if unknown:
        raise ValueError(f"{unknown} not in P = {sorted(POWERS_KW)}")
    if len(set(values)) != len(values):
        raise ValueError("duplicated power values")
    return sorted(values)


class EnvironmentConfig(_StrictModel):
    """Parameters from which the generator draws instances."""

    seed: int = Field(default=0, description="Seed of the random generator (reproducibility)")
    employees: IntRange = Field(description="|E| range; |V| = |E| (one vehicle per employee)")
    stations: IntRange = Field(description="|B| range")
    day: DayConfig
    station_powers: Annotated[list[float], Field(min_length=1)] = Field(
        description="Values P_b can take, subset of P (kW)"
    )
    vehicle_powers: Annotated[list[float], Field(min_length=1)] = Field(
        description="Values P_v can take, subset of P (kW)"
    )
    max_charge_demand: Annotated[float, Field(gt=0)] = Field(
        description="Q_max (kWh): Q_v in ]0, Q_max]"
    )
    meeting_rate: Annotated[float, Field(ge=0, le=1)] = Field(
        description="rho: mean share of T_dispo occupied by meetings"
    )
    meeting_rate_concentration: Annotated[float, Field(gt=0)] = Field(
        description="kappa: rho_e ~ Beta(kappa*rho, kappa*(1-rho)); large = rates close to rho"
    )
    meeting_durations: Annotated[list[Annotated[int, Field(ge=1)]], Field(min_length=1)] = Field(
        description="D: possible meeting durations (min), multiples of Delta"
    )
    demand_diversity: Annotated[float, Field(ge=0, le=1)] = Field(
        description="delta: Q_v ~ U[(1-delta) Q_bar, (1+delta) Q_bar], Q_bar = Q_max / 2"
    )

    _validate_powers = field_validator("station_powers", "vehicle_powers")(_check_powers)

    @field_validator("meeting_durations")
    @classmethod
    def _sort_durations(cls, values: list[int]) -> list[int]:
        if len(set(values)) != len(values):
            raise ValueError("duplicated meeting durations")
        return sorted(values)

    @model_validator(mode="after")
    def _check_meetings(self) -> EnvironmentConfig:
        delta_min = self.day.slot_minutes
        wrong = [d for d in self.meeting_durations if d % delta_min != 0]
        if wrong:
            raise ValueError(f"meeting_durations {wrong} are not multiples of Delta = {delta_min} min")
        run_min = self.day.longest_free_run * delta_min
        too_long = [d for d in self.meeting_durations if d > run_min]
        if too_long:
            raise ValueError(
                f"meeting_durations {too_long} do not fit in any free period of the day "
                f"(longest: {run_min} min outside lunch)"
            )
        return self

    @model_validator(mode="after")
    def _check_demand_feasible(self) -> EnvironmentConfig:
        # Worst instance: slowest allowed vehicle and every station at the slowest allowed power.
        worst_power = min(min(self.vehicle_powers), min(self.station_powers))
        worst_cap = worst_power * self.day.duration_minutes / 60
        lowest_demand = (1 - self.demand_diversity) * self.mean_charge_demand
        if lowest_demand > worst_cap:
            raise ValueError(
                f"smallest possible demand (1 - delta) * Q_max / 2 = {lowest_demand:g} kWh exceeds "
                f"what a {worst_power:g} kW charge can deliver in the day ({worst_cap:g} kWh): "
                "lower max_charge_demand, raise delta or remove the slowest powers"
            )
        return self

    @property
    def vehicles(self) -> IntRange:
        """|V| range, equal to the |E| range since e: V -> E is bijective."""
        return self.employees

    @property
    def mean_charge_demand(self) -> float:
        """Q_bar = Q_max / 2 (kWh)."""
        return self.max_charge_demand / 2

    @property
    def meeting_durations_slots(self) -> list[int]:
        """D expressed in slots."""
        return [d // self.day.slot_minutes for d in self.meeting_durations]


def load_config(path: str | Path) -> EnvironmentConfig:
    """Read and validate an environment configuration from a YAML file."""
    path = Path(path)
    if path.suffix.lower() not in YAML_SUFFIXES:
        raise ValueError(f"{path}: expected a YAML file ({', '.join(YAML_SUFFIXES)})")
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: the YAML root must be a mapping of parameters")
    return EnvironmentConfig.model_validate(data)
