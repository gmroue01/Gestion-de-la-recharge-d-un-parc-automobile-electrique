"""Experiments: series of configurations where one parameter varies at a time.

A sweep file (YAML) gives a reference configuration (a base config and
overrides), the seeds, and one series per studied parameter. In a series,
only that parameter changes; the others keep their reference value.
"""

from pathlib import Path
from typing import Any, NamedTuple

import yaml
from pydantic import Field, field_validator

from .config import EnvironmentConfig, StrictModel


class SeedsConfig(StrictModel):
    """Seeds start, ..., start + count - 1, shared by every configuration.

    Using the same seeds everywhere (common random numbers) makes the
    configurations of a series differ only by the studied parameter.
    """

    count: int = Field(ge=1)
    start: int = Field(default=0, ge=0)

    @property
    def values(self) -> range:
        return range(self.start, self.start + self.count)


class SeriesConfig(StrictModel):
    """One studied parameter and its values."""

    parameter: str  # dotted path in the config, for example "meetings.rate"
    values: tuple[Any, ...] = Field(min_length=1)

    @field_validator("values")
    @classmethod
    def check_no_duplicates(cls, values: tuple[Any, ...]) -> tuple[Any, ...]:
        if len(set(values)) != len(values):
            raise ValueError("series values must not contain duplicates")
        return values


class SweepConfig(StrictModel):
    """A whole experiment, as read from a sweep file."""

    name: str = Field(pattern=r"^[A-Za-z0-9_-]+$")  # used as the output folder name
    base: Path  # base config file, relative to the sweep file's folder or absolute
    overrides: dict[str, Any] = Field(default_factory=dict)
    seeds: SeedsConfig
    sweeps: dict[str, SeriesConfig] = Field(min_length=1)


class SweepPoint(NamedTuple):
    """One configuration of a series."""

    series: str  # name of the series, for example "rho"
    parameter: str  # dotted path of the varied parameter
    value: Any  # its value in this configuration
    config: EnvironmentConfig


def set_parameter(data: dict, parameter: str, value: Any) -> None:
    """Set a dotted parameter ("meetings.rate") in a config dict, in place.

    The key must already exist, so that a typo raises an error instead of
    adding an unknown key.
    """
    *parents, key = parameter.split(".")
    node = data
    for name in parents:
        if not isinstance(node.get(name), dict):
            raise KeyError(f"unknown parameter {parameter!r}")
        node = node[name]
    if key not in node:
        raise KeyError(f"unknown parameter {parameter!r}")
    node[key] = value


def with_parameters(config: EnvironmentConfig, changes: dict[str, Any]) -> EnvironmentConfig:
    """Return a copy of the config with the given parameters changed.

    The copy is validated again: a change that breaks a constraint (for
    example |B| > |V|) raises an error.
    """
    data = config.model_dump(mode="json")
    for parameter, value in changes.items():
        set_parameter(data, parameter, value)
    return EnvironmentConfig.model_validate(data)


def load_sweep(path: str | Path) -> tuple[SweepConfig, EnvironmentConfig]:
    """Read a sweep file and return it with its reference configuration."""
    path = Path(path)
    with open(path, encoding="utf-8") as f:
        sweep = SweepConfig.model_validate(yaml.safe_load(f) or {})

    base_path = sweep.base if sweep.base.is_absolute() else path.parent / sweep.base
    with open(base_path, encoding="utf-8") as f:
        base = EnvironmentConfig.model_validate(yaml.safe_load(f) or {})
    reference = with_parameters(base, sweep.overrides)
    return sweep, reference


def sweep_points(sweep: SweepConfig, reference: EnvironmentConfig) -> list[SweepPoint]:
    """Every configuration of every series, all validated before any generation."""
    return [
        SweepPoint(name, series.parameter, value, with_parameters(reference, {series.parameter: value}))
        for name, series in sweep.sweeps.items()
        for value in series.values
    ]
