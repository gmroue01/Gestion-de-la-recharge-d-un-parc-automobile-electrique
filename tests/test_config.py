from datetime import time
from pathlib import Path

import pytest
from pydantic import ValidationError

from ev_charging_sim.simulation import EnvironmentConfig, load_config

DEFAULT_CONFIG = Path(__file__).parents[1] / "configs" / "default.yaml"


def valid_data(**overrides):
    data = {
        "seed": 0,
        "employees": {"min": 3, "max": 10},
        "stations": {"min": 1, "max": 3},
        "day": {"start": "08:00", "end": "17:00", "slot_minutes": 15},
        "station_powers": [7.4, 11, 22],
        "vehicle_powers": [7.4, 11, 22],
        "max_charge_demand": 60,
        "meeting_rate": 0.3,
        "meeting_rate_concentration": 10,
        "meeting_durations": [15, 30, 45, 60],
        "demand_diversity": 0.5,
    }
    data.update(overrides)
    return data


def write_yaml(tmp_path, text, name="config.yaml"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_default_config_loads():
    config = load_config(DEFAULT_CONFIG)
    assert config.day.start == time(8, 0)
    assert config.day.n_slots == 36
    assert config.day.lunch_slots == range(16, 20)
    assert config.vehicles == config.employees


def test_lunch_defaults_to_noon():
    config = EnvironmentConfig.model_validate(valid_data())
    assert (config.day.lunch.start, config.day.lunch.end) == (time(12, 0), time(13, 0))
    assert config.day.lunch_slots == range(16, 20)


def test_lunch_slots_follow_slot_length():
    day = {"start": "08:00", "end": "17:00", "slot_minutes": 30,
           "lunch": {"start": "12:00", "end": "13:30"}}
    config = EnvironmentConfig.model_validate(valid_data(day=day, meeting_durations=[30, 60]))
    assert config.day.lunch_slots == range(8, 11)


def day_with_lunch(start, end, slot_minutes=15):
    return {"day": {"start": "08:00", "end": "17:00", "slot_minutes": slot_minutes,
                    "lunch": {"start": start, "end": end}}}


def test_valid_data():
    config = EnvironmentConfig.model_validate(valid_data())
    assert config.station_powers == [7.4, 11.0, 22.0]
    assert config.max_charge_demand == 60.0
    assert config.mean_charge_demand == 30.0
    assert config.meeting_durations_slots == [1, 2, 3, 4]
    assert len(config.day.available_slots) == 32
    assert config.day.longest_free_run == 16  # 08:00-12:00 and 13:00-17:00 are both 16 slots


def test_demand_feasibility_uses_diversity():
    # Q_bar = 50 kWh > 3.7 kW * 9 h = 33.3 kWh, but delta = 0.5 lets demands go down to 25 kWh.
    data = valid_data(max_charge_demand=100, demand_diversity=0.5, vehicle_powers=[3.7, 22])
    EnvironmentConfig.model_validate(data)


@pytest.mark.parametrize(
    "overrides",
    [
        {"employees": {"min": 0, "max": 3}},                  # not in N*
        {"employees": {"min": 5, "max": 3}},                  # min > max
        {"stations": {"min": 1.5, "max": 3}},                 # not an integer
        {"day": {"start": "17:00", "end": "08:00", "slot_minutes": 15}},  # start >= end
        {"day": {"start": "08:00", "end": "08:00", "slot_minutes": 15}},
        {"day": {"start": "08:00", "end": "17:00", "slot_minutes": 7}},   # 540 % 7 != 0
        {"day": {"start": "08:00", "end": "17:00", "slot_minutes": 0}},
        {"day": {"start": "8h00", "end": "17:00", "slot_minutes": 15}},   # bad format
        {"day": {"start": "25:00", "end": "26:00", "slot_minutes": 15}},
        day_with_lunch("13:00", "12:00"),                     # lunch start >= end
        day_with_lunch("07:00", "08:30"),                     # starts before the day
        day_with_lunch("16:30", "17:30"),                     # ends after the day
        day_with_lunch("12:10", "13:00"),                     # not on a 15 min boundary
        day_with_lunch("12:00", "13:00", slot_minutes=45),    # 12:00 not on a 45 min boundary
        day_with_lunch(1200, "13:00"),                        # unquoted time
        {"day": {"start": "08:00", "end": "17:00", "slot_minutes": 15,
                 "lunch": {"start": "12:00", "end": "13:00", "x": 1}}},  # unknown key
        {"station_powers": []},                               # empty
        {"station_powers": [7.4, 10]},                        # 10 not in P
        {"vehicle_powers": [11, 11]},                         # duplicate
        {"max_charge_demand": 0},                             # Q_max > 0
        {"meeting_rate": 1.2},                                # rho in [0, 1]
        {"demand_diversity": -0.1},                           # delta in [0, 1]
        {"meeting_rate": True},                               # bool is not a number
        {"meeting_rate_concentration": 0},                    # kappa > 0
        {"meeting_durations": []},                            # D not empty
        {"meeting_durations": [15, 15]},                      # duplicate
        {"meeting_durations": [15, 20]},                      # 20 not a multiple of Delta
        {"meeting_durations": [0]},
        {"meeting_durations": [15, 300]},                     # longer than the morning (240 min)
        {"max_charge_demand": 100, "demand_diversity": 0,     # Q_bar = 50 > 3.7 kW * 9 h
         "vehicle_powers": [3.7, 22]},
        {"vehicles": {"min": 3, "max": 10}},                  # derived, not a parameter
        {"unknown_key": 1},                                   # typo protection
    ],
)
def test_invalid_data(overrides):
    with pytest.raises(ValidationError):
        EnvironmentConfig.model_validate(valid_data(**overrides))


def test_missing_field():
    data = valid_data()
    del data["meeting_rate"]
    with pytest.raises(ValidationError):
        EnvironmentConfig.model_validate(data)


def test_unquoted_time_is_rejected(tmp_path):
    text = DEFAULT_CONFIG.read_text(encoding="utf-8").replace('"17:00"', "17:00")
    with pytest.raises(ValidationError, match="between quotes"):
        load_config(write_yaml(tmp_path, text))


def test_non_yaml_extension_is_rejected(tmp_path):
    path = write_yaml(tmp_path, DEFAULT_CONFIG.read_text(encoding="utf-8"), "config.toml")
    with pytest.raises(ValueError, match="YAML"):
        load_config(path)


def test_yaml_root_must_be_a_mapping(tmp_path):
    with pytest.raises(ValueError, match="mapping"):
        load_config(write_yaml(tmp_path, "- 1\n- 2\n"))


def test_config_is_immutable():
    config = load_config(DEFAULT_CONFIG)
    with pytest.raises(ValidationError):
        config.seed = 1
