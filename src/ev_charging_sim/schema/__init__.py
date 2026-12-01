"""Shared formats: the only contract between simulation and models.

- ``Instance``: what the environment gives to a model.
- ``RunConfig``: how the model is run (solver seed omega, limits).
- ``Result``: what a model gives back, whatever the model.
"""

from .instance import (
    SCHEMA_VERSION,
    Day,
    Employee,
    Instance,
    Station,
    Vehicle,
    load_instance,
    save_instance,
)
from .result import (
    RESULT_SCHEMA_VERSION,
    ChargingSession,
    Result,
    RunConfig,
    Status,
    load_result,
    save_result,
)

__all__ = [
    "SCHEMA_VERSION",
    "Day",
    "Employee",
    "Instance",
    "Station",
    "Vehicle",
    "load_instance",
    "save_instance",
    "RESULT_SCHEMA_VERSION",
    "ChargingSession",
    "Result",
    "RunConfig",
    "Status",
    "load_result",
    "save_result",
]
