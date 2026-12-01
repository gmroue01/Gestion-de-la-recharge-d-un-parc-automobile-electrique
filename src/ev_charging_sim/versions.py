"""Versions of the software that produced a file (instance or result).

numpy does not guarantee identical random streams across versions, so an
instance is only reproducible from (theta, s) with the same versions.
"""

from __future__ import annotations

import platform
from importlib.metadata import PackageNotFoundError, version

import numpy as np

DISTRIBUTION = "ev-charging-sim"


def package_version() -> str:
    try:
        return version(DISTRIBUTION)
    except PackageNotFoundError:  # running from sources without installation
        return "unknown"


def environment_versions() -> dict[str, str]:
    """Versions of this package, Python and numpy."""
    return {
        "ev_charging_sim": package_version(),
        "python": platform.python_version(),
        "numpy": np.__version__,
    }
