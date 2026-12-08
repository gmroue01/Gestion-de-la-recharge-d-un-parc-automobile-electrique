"""Environment parameters, read from a YAML file and validated with Pydantic."""

import re
from datetime import time
from enum import IntEnum
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    field_validator,
    model_validator,
)

class SlotType(IntEnum):
    """Nature o of a slot, o in O = {0, 1}.

    An employee's agenda gives the type of each of their slots. Meetings and
    the lunch break are both unavailable slots.
    """

    UNAVAILABLE = 0
    AVAILABLE = 1


def _check_hhmm(value: object) -> object:
    """Accept only a quoted "HH:MM" string.

    YAML reads an unquoted 08:00 as the number 480, which Pydantic would then
    take as 480 seconds (00:08:00): refuse anything that is not "HH:MM".
    """
    if not isinstance(value, str) or not re.fullmatch(r"\d{2}:\d{2}", value):
        raise ValueError(f'expected a quoted time "HH:MM", got {value!r}')
    return value


# A time of day written "HH:MM" in the YAML file. It is exported in the same
# "HH:MM" form (and not "HH:MM:SS"), so that an exported config reloads.
HourMinute = Annotated[
    time,
    BeforeValidator(_check_hhmm),
    PlainSerializer(lambda t: t.strftime("%H:%M"), return_type=str, when_used="json"),
]


def minutes(t: time) -> int:
    """Minutes since midnight."""
    return t.hour * 60 + t.minute


class StrictModel(BaseModel):
    """Base class for every configuration block.

    - extra="forbid": an unknown key (for example a typo) raises an error
      instead of being silently ignored.
    - frozen=True: the parameters cannot be changed once loaded.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)


class EmployeesConfig(StrictModel):
    """Set E of the employees who own an electric vehicle."""

    # |E| >= 1: an instance without employees is empty or has a vehicle
    # without owner. No upper bound: the practical limit is the solver's.
    count: int = Field(ge=1)


class VehiclesConfig(StrictModel):
    """Set V of the electric vehicles."""

    # |V| >= 1: an instance without vehicles has nothing to charge.
    # No upper bound: the practical limit is the solver's.
    count: int = Field(ge=1)


class StationsConfig(StrictModel):
    """Set B = {1, ..., |B|} of the charging stations, all identical."""

    # 1 <= |B|: a car park without station allows no charging.
    # |B| <= |V| is checked in EnvironmentConfig, which knows |V|.
    count: int = Field(ge=1)


class LunchConfig(StrictModel):
    """Lunch break: the same for every employee.

    Its slots are SlotType.UNAVAILABLE in every agenda.
    """

    start: HourMinute
    end: HourMinute

    @model_validator(mode="after")
    def check_order(self) -> "LunchConfig":
        if self.end <= self.start:
            raise ValueError("lunch.end must be after lunch.start")
        return self


class DayConfig(StrictModel):
    """Working day [h_start, h_end[, split into |T| slots of Delta minutes.

    Slot t in T = {1, ..., |T|} is the interval
    [h_start + (t - 1) * Delta, h_start + t * Delta[.
    The swap time s (plug, unplug or swap a vehicle) is one slot: s = Delta.
    """

    start: HourMinute  # h_start: company working day, not employee-specific
    end: HourMinute  # h_end
    slot_minutes: int = Field(gt=0)  # Delta
    lunch: LunchConfig

    @model_validator(mode="after")
    def check_day(self) -> "DayConfig":
        start, end = minutes(self.start), minutes(self.end)
        if end <= start:
            raise ValueError("day.end must be after day.start")
        length = end - start
        # 0 < Delta <= h_end - h_start (Delta = h_end - h_start: single slot)
        if self.slot_minutes > length:
            raise ValueError(
                f"slot_minutes ({self.slot_minutes}) must be <= the day length ({length} min)"
            )
        # |T| = (h_end - h_start) / Delta must be a natural number.
        if length % self.slot_minutes:
            raise ValueError(
                f"slot_minutes ({self.slot_minutes}) must divide the day length ({length} min)"
            )
        # The lunch break lies inside the day, on slot boundaries, so that
        # every slot is either fully in the break or fully outside it.
        lunch_start, lunch_end = minutes(self.lunch.start), minutes(self.lunch.end)
        if lunch_start < start or lunch_end > end:
            raise ValueError("the lunch break must lie inside the working day")
        if (lunch_start - start) % self.slot_minutes or (lunch_end - start) % self.slot_minutes:
            raise ValueError("the lunch break must start and end on slot boundaries")
        return self

    @property
    def n_slots(self) -> int:
        """|T|, the number of slots in the day."""
        return (minutes(self.end) - minutes(self.start)) // self.slot_minutes

    @property
    def lunch_slots(self) -> range:
        """Indices t (1-based) of the slots inside the lunch break."""
        start = minutes(self.start)
        first = (minutes(self.lunch.start) - start) // self.slot_minutes + 1
        last = (minutes(self.lunch.end) - start) // self.slot_minutes
        return range(first, last + 1)


class MeetingsConfig(StrictModel):
    """Hyperparameters of the law that generates the agendas."""

    # rho: mean share of the available slots taken by meetings.
    # rho = 0: no meeting; rho = 1: full agenda.
    rate: float = Field(ge=0, le=1)

    # kappa: concentration of the employee rates rho_e ~ Beta(kappa*rho, kappa*(1-rho)).
    # Var(rho_e) = rho(1 - rho) / (kappa + 1): large kappa -> similar agendas.
    concentration: float = Field(gt=0)

    # D_meeting: possible meeting durations (minutes), multiples of Delta
    # (checked in EnvironmentConfig, which knows Delta).
    durations: tuple[int, ...] = Field(min_length=1)

    @field_validator("durations")
    @classmethod
    def check_durations(cls, durations: tuple[int, ...]) -> tuple[int, ...]:
        if any(d <= 0 for d in durations):
            raise ValueError("meeting durations must be > 0")
        if len(set(durations)) != len(durations):
            raise ValueError("meeting durations must not contain duplicates")
        return tuple(sorted(durations))


class ChargingConfig(StrictModel):
    """Charging durations C_v in C = {C_min, ..., C_max} (number of slots).

    C_v is how long vehicle v must be plugged in (C_v * Delta minutes). It
    replaces the energy demand and the vehicle and station powers.
    """

    # C_min >= 1: a vehicle without charging need is a trivial case.
    min_slots: int = Field(ge=1)
    # C_max <= |T| (checked in EnvironmentConfig, which knows |T|):
    # a charge must fit in the day.
    max_slots: int = Field(ge=1)

    # delta: spread of the draws around the middle C_bar of C,
    # U_v ~ U[C_bar - delta * h, C_bar + delta * h], h = (C_max - C_min) / 2.
    # delta = 0: every vehicle needs about C_bar; delta = 1: the whole of C.
    diversity: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def check_order(self) -> "ChargingConfig":
        if self.min_slots > self.max_slots:
            raise ValueError(
                f"min_slots ({self.min_slots}) must be <= max_slots ({self.max_slots})"
            )
        return self


class EnvironmentConfig(StrictModel):
    """All the deterministic parameters of the environment."""

    employees: EmployeesConfig
    vehicles: VehiclesConfig
    stations: StationsConfig
    day: DayConfig
    meetings: MeetingsConfig
    charging: ChargingConfig

    @model_validator(mode="after")
    def check_one_vehicle_per_employee(self) -> "EnvironmentConfig":
        # The relation R between employees and vehicles is a bijection
        # (deg(x) = 1 for every node), which implies |E| = |V|.
        if self.employees.count != self.vehicles.count:
            raise ValueError(
                f"employees.count ({self.employees.count}) must equal "
                f"vehicles.count ({self.vehicles.count}): one vehicle per employee"
            )
        return self

    @model_validator(mode="after")
    def check_charging_fits_day(self) -> "EnvironmentConfig":
        # C_max <= |T|: a charge must fit in the day.
        if self.charging.max_slots > self.day.n_slots:
            raise ValueError(
                f"charging.max_slots ({self.charging.max_slots}) must be <= "
                f"the number of slots |T| ({self.day.n_slots})"
            )
        return self

    @model_validator(mode="after")
    def check_meeting_durations(self) -> "EnvironmentConfig":
        # A meeting covers a whole number of slots.
        delta = self.day.slot_minutes
        wrong = [d for d in self.meetings.durations if d % delta]
        if wrong:
            raise ValueError(
                f"meeting durations {wrong} are not multiples of slot_minutes ({delta})"
            )
        return self

    @model_validator(mode="after")
    def check_stations_count(self) -> "EnvironmentConfig":
        # |B| <= |V|: with |B| > |V| every vehicle could keep its own station
        # all day and the problem would reduce to an assignment V -> B
        # (conjecture). |B| = |V| is kept as the reference boundary case.
        if self.stations.count > self.vehicles.count:
            raise ValueError(
                f"stations.count ({self.stations.count}) must be <= "
                f"vehicles.count ({self.vehicles.count})"
            )
        return self


def load_config(path: str | Path) -> EnvironmentConfig:
    """Read a YAML file and return the validated parameters."""
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return EnvironmentConfig.model_validate(data)
