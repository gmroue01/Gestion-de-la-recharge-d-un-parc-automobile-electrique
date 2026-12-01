"""Instance format shared by the generator and the optimization models.

An instance is one fully drawn scenario: sizes, powers, demands and agendas.
It is self-contained, so a model can solve it without the generator or its
configuration. All indices are 0-based (the report uses 1-based sets).
"""

from __future__ import annotations

from datetime import time
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = 1


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Day(_Model):
    """Time grid T: slot tau starts at start + tau * slot_minutes."""

    start: time
    slot_minutes: int = Field(ge=1, description="Delta")
    n_slots: int = Field(ge=1, description="|T|")
    lunch_slots: list[int] = Field(description="T_L, sorted slot indices")


class Employee(_Model):
    id: int = Field(ge=0)
    meeting_slots: list[int] = Field(description="A_e, sorted slot indices")


class Vehicle(_Model):
    id: int = Field(ge=0)
    owner: int = Field(ge=0, description="e(v)")
    max_power_kw: float = Field(gt=0, description="P_v")
    demand_kwh: float = Field(gt=0, description="Q_v")


class Station(_Model):
    id: int = Field(ge=0)
    max_power_kw: float = Field(gt=0, description="P_b")


class Instance(_Model):
    schema_version: Literal[1] = SCHEMA_VERSION
    id: int = Field(ge=0)
    day: Day
    employees: list[Employee] = Field(min_length=1)
    vehicles: list[Vehicle] = Field(min_length=1)
    stations: list[Station] = Field(min_length=1)
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Free-form provenance (seed, generator parameters...)"
    )

    @model_validator(mode="after")
    def _check_consistency(self) -> Instance:
        for name, items in (("employees", self.employees), ("vehicles", self.vehicles),
                            ("stations", self.stations)):
            if [x.id for x in items] != list(range(len(items))):
                raise ValueError(f"{name} ids must be 0, 1, ..., n-1 in order")

        if sorted(v.owner for v in self.vehicles) != list(range(len(self.employees))):
            raise ValueError("e: V -> E must be a bijection (one vehicle per employee)")

        n, lunch = self.day.n_slots, set(self.day.lunch_slots)
        if any(not 0 <= t < n for t in lunch):
            raise ValueError("lunch_slots out of the day")
        for e in self.employees:
            slots = e.meeting_slots
            if slots != sorted(set(slots)) or any(not 0 <= t < n for t in slots):
                raise ValueError(f"employee {e.id}: meeting_slots must be sorted, unique, in T")
            if lunch & set(slots):
                raise ValueError(f"employee {e.id}: meeting during lunch (A_e ∩ T_L must be empty)")
        return self

    @property
    def available_slots(self) -> list[int]:
        """T_dispo = T minus T_L."""
        lunch = set(self.day.lunch_slots)
        return [t for t in range(self.day.n_slots) if t not in lunch]


def save_instance(instance: Instance, path: str | Path) -> None:
    """Write an instance as JSON."""
    Path(path).write_text(instance.model_dump_json(indent=2), encoding="utf-8")


def load_instance(path: str | Path) -> Instance:
    """Read and validate a JSON instance."""
    return Instance.model_validate_json(Path(path).read_text(encoding="utf-8"))
