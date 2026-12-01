from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from ev_charging_sim.models import Model, ModelData, SolverOutput
from ev_charging_sim.schema import (
    ChargingSession,
    Result,
    RunConfig,
    Status,
    load_result,
    save_result,
)
from ev_charging_sim.simulation import generate_instance, load_config

DEFAULT_CONFIG = Path(__file__).parents[1] / "configs" / "default.yaml"


@pytest.fixture
def instance():
    return generate_instance(load_config(DEFAULT_CONFIG), 0)


class OneSession(Model):
    """Plugs vehicle 0 on station 0 for the whole morning."""

    name = "one-session"

    def solve(self, instance, run_config):
        session = ChargingSession(vehicle=0, station=0, start_slot=0, end_slot=16, energy_kwh=10)
        return SolverOutput(status=Status.FEASIBLE, objective=1.0, mip_gap=0.1,
                            sessions=[session], metadata={"seed_used": run_config.solver_seed})


class Crashes(Model):
    name = "crashes"

    def solve(self, instance, run_config):
        raise RuntimeError("boom")


class Infeasible(Model):
    name = "infeasible"

    def solve(self, instance, run_config):
        return SolverOutput(status=Status.INFEASIBLE)


class OutOfInstance(Model):
    name = "out-of-instance"

    def solve(self, instance, run_config):
        session = ChargingSession(vehicle=99, station=0, start_slot=0, end_slot=1, energy_kwh=1)
        return SolverOutput(status=Status.FEASIBLE, objective=0, sessions=[session])


# --- Model.run ---------------------------------------------------------------

def test_run_builds_a_standard_result(instance):
    result = OneSession().run(instance, RunConfig(solver_seed=7, time_limit_s=5))
    assert result.status == Status.FEASIBLE
    assert result.model == "one-session" and result.instance_id == instance.id
    assert result.run_config.solver_seed == 7
    assert result.metadata["seed_used"] == 7  # omega reaches the model
    assert set(result.metadata["versions"]) == {"ev_charging_sim", "python", "numpy"}
    assert result.runtime_s >= 0


def test_default_run_config(instance):
    assert OneSession().run(instance).run_config == RunConfig()


def test_exception_becomes_error_result(instance):
    result = Crashes().run(instance)
    assert result.status == Status.ERROR
    assert result.message == "RuntimeError: boom"


def test_infeasible_result(instance):
    result = Infeasible().run(instance)
    assert result.status == Status.INFEASIBLE and result.sessions == []


def test_schedule_out_of_instance_is_an_error(instance):
    result = OutOfInstance().run(instance)
    assert result.status == Status.ERROR and "out of the instance" in result.message


def test_model_must_implement_solve():
    with pytest.raises(TypeError):
        Model()


# --- Result / RunConfig ------------------------------------------------------

def test_result_round_trip(instance, tmp_path):
    result = OneSession().run(instance)
    save_result(result, tmp_path / "result.json")
    assert load_result(tmp_path / "result.json") == result


def test_no_schedule_without_solution():
    session = ChargingSession(vehicle=0, station=0, start_slot=0, end_slot=1, energy_kwh=1)
    with pytest.raises(ValidationError):
        Result(instance_id=0, model="m", status=Status.INFEASIBLE, runtime_s=0,
               run_config=RunConfig(), sessions=[session])
    with pytest.raises(ValidationError):
        Result(instance_id=0, model="m", status=Status.NO_SOLUTION, runtime_s=0,
               run_config=RunConfig(), objective=3.0)


@pytest.mark.parametrize("kwargs", [{"start_slot": 4, "end_slot": 4},
                                    {"start_slot": -1, "end_slot": 2},
                                    {"energy_kwh": -1}])
def test_invalid_session(kwargs):
    data = {"vehicle": 0, "station": 0, "start_slot": 0, "end_slot": 2, "energy_kwh": 1, **kwargs}
    with pytest.raises(ValidationError):
        ChargingSession(**data)


@pytest.mark.parametrize("kwargs", [{"solver_seed": -1}, {"time_limit_s": 0}, {"threads": 0},
                                    {"mip_gap": -0.1}, {"unknown": 1}])
def test_invalid_run_config(kwargs):
    with pytest.raises(ValidationError):
        RunConfig(**kwargs)


# --- ModelData ---------------------------------------------------------------

def test_model_data_translates_the_instance(instance):
    data = ModelData.from_instance(instance)
    n_e, n_t = len(instance.employees), instance.day.n_slots
    assert data.meeting.shape == (n_e, n_t) and data.lunch.shape == (n_t,)
    assert data.slot_hours == 0.25
    assert data.lunch.nonzero()[0].tolist() == instance.day.lunch_slots
    for e in instance.employees:
        assert data.meeting[e.id].nonzero()[0].tolist() == e.meeting_slots
    assert not (data.meeting & data.lunch).any()  # A_e ∩ T_L = ∅
    np.testing.assert_allclose(data.demand_kwh, [v.demand_kwh for v in instance.vehicles])
    np.testing.assert_allclose(data.station_power_kw, [s.max_power_kw for s in instance.stations])
    assert (data.owner_in_meeting == data.meeting[data.owner]).all()


def test_instance_metadata_has_versions(instance):
    assert set(instance.metadata["versions"]) == {"ev_charging_sim", "python", "numpy"}
    assert instance.metadata["versions"]["ev_charging_sim"] == "0.1.0"
