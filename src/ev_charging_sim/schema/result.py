"""Run configuration and result format, shared by every model.

A model receives an ``Instance`` and a ``RunConfig`` and returns a ``Result``.
Both are model-independent, so results of different models (MILP, heuristics...)
can be stored, compared and analysed in the same way.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .instance import Instance

RESULT_SCHEMA_VERSION = 1


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RunConfig(_Model):
    """Controlled execution of a model. The solver seed omega is distinct from the instance seed s."""

    solver_seed: int = Field(default=0, ge=0, description="omega, seed of the solver")
    time_limit_s: float | None = Field(default=60.0, gt=0, description="None: no limit")
    threads: int | None = Field(default=None, ge=1, description="None: solver default")
    mip_gap: float | None = Field(default=None, ge=0, description="Relative gap; None: solver default")
    options: dict[str, Any] = Field(default_factory=dict, description="Model-specific parameters")


class Status(StrEnum):
    OPTIMAL = "optimal"          # proven optimal solution
    FEASIBLE = "feasible"        # solution found, optimality not proven (time limit, gap...)
    INFEASIBLE = "infeasible"    # proven that no solution exists
    NO_SOLUTION = "no_solution"  # stopped (time limit...) without solution nor infeasibility proof
    ERROR = "error"              # the model raised an exception

    @property
    def has_solution(self) -> bool:
        return self in (Status.OPTIMAL, Status.FEASIBLE)


class ChargingSession(_Model):
    """Vehicle plugged on a station during slots [start_slot, end_slot)."""

    vehicle: int = Field(ge=0)
    station: int = Field(ge=0)
    start_slot: int = Field(ge=0, description="first slot of the charge")
    end_slot: int = Field(ge=1, description="slot following the last one (exclusive)")
    energy_kwh: float = Field(ge=0, description="energy delivered during the session")

    @model_validator(mode="after")
    def _check_order(self) -> ChargingSession:
        if self.start_slot >= self.end_slot:
            raise ValueError("start_slot must be < end_slot")
        return self


class Result(_Model):
    schema_version: Literal[1] = RESULT_SCHEMA_VERSION
    instance_id: int = Field(ge=0)
    model: str = Field(min_length=1, description="name of the model that produced the result")
    status: Status
    objective: float | None = None
    mip_gap: float | None = Field(default=None, ge=0)
    runtime_s: float = Field(ge=0, description="wall-clock time of the whole run (build + solve)")
    run_config: RunConfig
    sessions: list[ChargingSession] = Field(default_factory=list, description="the schedule")
    message: str | None = Field(default=None, description="error or solver message")
    metadata: dict[str, Any] = Field(default_factory=dict, description="versions, solver statistics...")

    @model_validator(mode="after")
    def _check_status(self) -> Result:
        if not self.status.has_solution and (self.sessions or self.objective is not None):
            raise ValueError(f"status '{self.status}' cannot carry a schedule or an objective")
        return self

    def check_against(self, instance: Instance) -> None:
        """Check that the schedule refers to the vehicles, stations and slots of ``instance``."""
        if self.instance_id != instance.id:
            raise ValueError(f"result of instance {self.instance_id}, not {instance.id}")
        n_v, n_b, n_t = len(instance.vehicles), len(instance.stations), instance.day.n_slots
        for s in self.sessions:
            if s.vehicle >= n_v or s.station >= n_b or s.end_slot > n_t:
                raise ValueError(f"session out of the instance: {s}")


def save_result(result: Result, path: str | Path) -> None:
    Path(path).write_text(result.model_dump_json(indent=2), encoding="utf-8")


def load_result(path: str | Path) -> Result:
    return Result.model_validate_json(Path(path).read_text(encoding="utf-8"))
