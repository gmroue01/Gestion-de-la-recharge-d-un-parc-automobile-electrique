"""JSON export of the instances, the format shared with the models.

An instance file is self-contained: it holds the parameters theta, the seed
and every generated array, so a model can read it on another machine (Colab,
a server) without the generator.

Indices: employees and vehicles are 0-based (row i of the agendas is
employee i), slots are 1-based in the model (t = 1 is column 0).
"""

import json
from pathlib import Path

import numpy as np

from .config import EnvironmentConfig
from .generator import Instance

# Version of the file format, to be incremented when the format changes.
FORMAT_VERSION = 1


def instance_to_dict(instance: Instance) -> dict:
    """Convert an instance to plain JSON types."""
    return {
        "format_version": FORMAT_VERSION,
        "seed": instance.seed,
        "config": instance.config.model_dump(mode="json"),
        "relation": instance.relation.tolist(),
        "agendas": instance.agendas.tolist(),
        "meeting_rates": instance.meeting_rates.tolist(),
        "meeting_budgets": instance.meeting_budgets.tolist(),
        "charge_slots": instance.charge_slots.tolist(),
    }


def instance_from_dict(data: dict) -> Instance:
    """Rebuild an instance from instance_to_dict's output (the config is revalidated)."""
    version = data.get("format_version")
    if version != FORMAT_VERSION:
        raise ValueError(f"unsupported format_version {version!r}, expected {FORMAT_VERSION}")
    return Instance(
        config=EnvironmentConfig.model_validate(data["config"]),
        seed=data["seed"],
        relation=np.array(data["relation"], dtype=int).reshape(-1, 2),
        agendas=np.array(data["agendas"], dtype=np.int8),
        meeting_rates=np.array(data["meeting_rates"], dtype=float),
        meeting_budgets=np.array(data["meeting_budgets"], dtype=int),
        charge_slots=np.array(data["charge_slots"], dtype=int),
    )


def save_instance(instance: Instance, path: str | Path) -> None:
    """Write an instance to a JSON file (parent folders are created)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(instance_to_dict(instance), f, separators=(",", ":"))


def load_instance(path: str | Path) -> Instance:
    """Read an instance written by save_instance."""
    with open(path, encoding="utf-8") as f:
        return instance_from_dict(json.load(f))
