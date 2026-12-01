from pathlib import Path

import numpy as np
import pytest

from ev_charging_sim.schema import Instance, load_instance, save_instance
from ev_charging_sim.simulation import (
    EnvironmentConfig,
    charge_cap,
    generate_agenda,
    generate_demand,
    generate_instance,
    generate_instances,
    load_config,
)

DEFAULT_CONFIG = Path(__file__).parents[1] / "configs" / "default.yaml"


@pytest.fixture
def config() -> EnvironmentConfig:
    return load_config(DEFAULT_CONFIG)


def with_(config: EnvironmentConfig, **changes) -> EnvironmentConfig:
    return EnvironmentConfig.model_validate({**config.model_dump(), **changes})


# --- Reproducibility ---------------------------------------------------------

def test_same_seed_same_instance(config):
    assert generate_instance(config, 3) == generate_instance(config, 3)


def test_instance_does_not_depend_on_batch_size(config):
    assert generate_instances(config, 2)[1] == generate_instances(config, 5)[1]


def test_different_index_or_seed_differ(config):
    assert generate_instance(config, 0) != generate_instance(config, 1)
    assert generate_instance(config, 0) != generate_instance(with_(config, seed=1), 0)


# --- Instance content --------------------------------------------------------

def test_instance_respects_config(config):
    for inst in generate_instances(config, 30):
        n_e = len(inst.employees)
        assert config.employees.min <= n_e <= config.employees.max
        assert len(inst.vehicles) == n_e  # |V| = |E|
        assert config.stations.min <= len(inst.stations) <= config.stations.max
        assert {s.max_power_kw for s in inst.stations} <= set(config.station_powers)
        assert {v.max_power_kw for v in inst.vehicles} <= set(config.vehicle_powers)
        assert inst.day.n_slots == 36
        assert inst.day.lunch_slots == list(range(16, 20))

        p_max_station = max(s.max_power_kw for s in inst.stations)
        for v in inst.vehicles:
            cap = min(v.max_power_kw, p_max_station) * 15 / 60 * 36
            assert 0 < v.demand_kwh <= min(config.max_charge_demand, cap)

        for e in inst.employees:
            assert not set(e.meeting_slots) & set(inst.day.lunch_slots)  # A_e ∩ T_L = ∅


def test_json_round_trip(config, tmp_path):
    inst = generate_instance(config, 0)
    save_instance(inst, tmp_path / "instance_0.json")
    assert load_instance(tmp_path / "instance_0.json") == inst


def test_schema_rejects_meeting_during_lunch(config):
    data = generate_instance(config, 0).model_dump()
    data["employees"][0]["meeting_slots"] = [16]
    with pytest.raises(ValueError, match="lunch"):
        Instance.model_validate(data)


def test_schema_rejects_non_bijective_owner(config):
    data = generate_instance(with_(config, employees={"min": 3, "max": 3}), 0).model_dump()
    data["vehicles"][1]["owner"] = 0
    with pytest.raises(ValueError, match="bijection"):
        Instance.model_validate(data)


# --- Agendas (rho, kappa, D) -------------------------------------------------

AVAILABLE = [t for t in range(36) if t not in range(16, 20)]
DURATIONS = [1, 2, 3, 4]


def test_rho_zero_and_one():
    rng = np.random.default_rng(0)
    assert generate_agenda(0, 10, AVAILABLE, DURATIONS, rng) == []
    assert generate_agenda(1, 10, AVAILABLE, DURATIONS, rng) == AVAILABLE


def test_meetings_are_blocks_of_D_without_crossing_lunch():
    rng = np.random.default_rng(1)
    for _ in range(200):
        agenda = generate_agenda(0.5, 10, AVAILABLE, [4], rng)  # 1 h meetings only
        assert len(agenda) % 4 == 0
        assert set(agenda) <= set(AVAILABLE)


@pytest.mark.parametrize("rho", [0.1, 0.3, 0.6, 0.9])
def test_mean_meeting_rate_close_to_rho(rho):
    rng = np.random.default_rng(2)
    rates = [len(generate_agenda(rho, 10, AVAILABLE, DURATIONS, rng)) / len(AVAILABLE)
             for _ in range(2000)]
    assert np.mean(rates) == pytest.approx(rho, abs=0.02)


def test_kappa_controls_dispersion():
    rng = np.random.default_rng(3)

    def spread(kappa):
        return np.std([len(generate_agenda(0.4, kappa, AVAILABLE, DURATIONS, rng))
                       for _ in range(1000)])

    assert spread(100) < spread(2)


# --- Demands (delta) ---------------------------------------------------------

def test_delta_zero_gives_q_bar():
    rng = np.random.default_rng(0)
    assert {generate_demand(0, 60, 1000, rng) for _ in range(20)} == {30}


def test_delta_one_covers_the_interval():
    rng = np.random.default_rng(0)
    q = [generate_demand(1, 60, 1000, rng) for _ in range(5000)]
    assert 0 < min(q) < 1 and 59 < max(q) <= 60


def test_demand_is_capped_by_conditioning():
    rng = np.random.default_rng(0)
    q = [generate_demand(0.5, 60, 35, rng) for _ in range(2000)]  # U[15, 45] given Q <= 35
    assert 15 <= min(q) and max(q) <= 35
    assert np.mean(q) == pytest.approx(25, abs=0.5)


def test_infeasible_demand_raises():
    with pytest.raises(ValueError, match="no feasible demand"):
        generate_demand(0, 100, 33.3, np.random.default_rng(0))


def test_charge_cap_uses_fastest_station():
    # 22 kW vehicle, 11 kW best station, 36 slots of 15 min = 9 h -> 99 kWh
    assert charge_cap(22, [3.7, 11], 15, 36) == pytest.approx(99)
