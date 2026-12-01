"""Interface between the environment and the models.

Every model subclasses ``Model`` and implements ``solve``. ``run`` is the only
entry point used by the environment: it times the run, turns any exception
into an ``error`` result, checks the schedule against the instance and returns
a ``Result`` in the standard format, whatever the model.

    class MyModel(Model):
        name = "my-model"

        def solve(self, instance, run_config):
            data = ModelData.from_instance(instance)   # instance -> arrays
            ...                                        # build and solve
            return SolverOutput(status=Status.OPTIMAL, objective=..., sessions=[...])

    result = MyModel().run(instance, RunConfig(solver_seed=1, time_limit_s=30))
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any, ClassVar

import numpy as np

from ..schema import ChargingSession, Instance, Result, RunConfig, Status
from ..versions import environment_versions


@dataclass(frozen=True)
class ModelData:
    """Instance translated into arrays (0-based indices), for any model to use."""

    n_employees: int
    n_vehicles: int
    n_stations: int
    n_slots: int
    slot_hours: float               # Delta / 60, converts kW over one slot into kWh
    meeting: np.ndarray             # bool [E, T]: employee e in meeting at slot t (A_e)
    lunch: np.ndarray               # bool [T]: slot t in T_L
    owner: np.ndarray               # int [V]: e(v)
    vehicle_power_kw: np.ndarray    # float [V]: P_v
    demand_kwh: np.ndarray          # float [V]: Q_v
    station_power_kw: np.ndarray    # float [B]: P_b

    @classmethod
    def from_instance(cls, instance: Instance) -> ModelData:
        n_e, n_t = len(instance.employees), instance.day.n_slots
        meeting = np.zeros((n_e, n_t), dtype=bool)
        for e in instance.employees:
            meeting[e.id, e.meeting_slots] = True
        lunch = np.zeros(n_t, dtype=bool)
        lunch[instance.day.lunch_slots] = True
        return cls(
            n_employees=n_e,
            n_vehicles=len(instance.vehicles),
            n_stations=len(instance.stations),
            n_slots=n_t,
            slot_hours=instance.day.slot_minutes / 60,
            meeting=meeting,
            lunch=lunch,
            owner=np.array([v.owner for v in instance.vehicles], dtype=int),
            vehicle_power_kw=np.array([v.max_power_kw for v in instance.vehicles]),
            demand_kwh=np.array([v.demand_kwh for v in instance.vehicles]),
            station_power_kw=np.array([s.max_power_kw for s in instance.stations]),
        )

    @property
    def owner_in_meeting(self) -> np.ndarray:
        """bool [V, T]: the owner of vehicle v is in a meeting at slot t."""
        return self.meeting[self.owner]


@dataclass(frozen=True)
class SolverOutput:
    """What ``Model.solve`` returns; ``Model.run`` completes it into a ``Result``."""

    status: Status
    objective: float | None = None
    mip_gap: float | None = None
    sessions: list[ChargingSession] = field(default_factory=list)
    message: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)  # solver version, statistics...


class Model(ABC):
    """Base class of every model (MILP, heuristics...)."""

    name: ClassVar[str]

    @abstractmethod
    def solve(self, instance: Instance, run_config: RunConfig) -> SolverOutput:
        """Translate the instance, build and solve the model under ``run_config``."""

    def run(self, instance: Instance, run_config: RunConfig | None = None) -> Result:
        """Run the model in a controlled way and return a standard ``Result``. Never raises."""
        run_config = run_config or RunConfig()
        common = {"instance_id": instance.id, "model": self.name, "run_config": run_config}
        start = perf_counter()
        try:
            out = self.solve(instance, run_config)
            result = Result(
                **common,
                status=out.status,
                objective=out.objective,
                mip_gap=out.mip_gap,
                runtime_s=perf_counter() - start,
                sessions=out.sessions,
                message=out.message,
                metadata={"versions": environment_versions(), **out.metadata},
            )
            result.check_against(instance)
            return result
        except Exception as error:  # a failing run is a result too (batch experiments go on)
            return Result(
                **common,
                status=Status.ERROR,
                runtime_s=perf_counter() - start,
                message=f"{type(error).__name__}: {error}",
                metadata={"versions": environment_versions()},
            )
