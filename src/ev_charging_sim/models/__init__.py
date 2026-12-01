"""Optimization models. Depend only on the shared schema, never on the simulation."""

from .base import Model, ModelData, SolverOutput

__all__ = ["Model", "ModelData", "SolverOutput"]
