"""Instance generation. Depends only on the shared schema, never on the models."""

from .config import (
    AC_POWERS_KW,
    DC_POWERS_KW,
    POWERS_KW,
    DayConfig,
    EnvironmentConfig,
    IntRange,
    LunchConfig,
    load_config,
)
from .generator import (
    charge_cap,
    generate_agenda,
    generate_demand,
    generate_instance,
    generate_instances,
)

__all__ = [
    "AC_POWERS_KW",
    "DC_POWERS_KW",
    "POWERS_KW",
    "DayConfig",
    "EnvironmentConfig",
    "IntRange",
    "LunchConfig",
    "load_config",
    "charge_cap",
    "generate_agenda",
    "generate_demand",
    "generate_instance",
    "generate_instances",
]
