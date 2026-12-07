"""Relation R between the employees E and the vehicles V.

R is a subset of E x V: (e, v) in R means that employee e is assigned to
vehicle v. Seen as the bipartite graph G = (E u V, R), the constraints are:

    for every node x in E u V, deg(x) >= 1   (no employee without vehicle,
                                             no vehicle without employee)

For now R is a bijection (deg(x) = 1 for every node, so |E| = |V|). Employees
and vehicles are only told apart by their data (agenda, C_v), which are drawn
i.i.d., so the bijection e_i <-> v_i loses no generality and needs no draw.

Employees and vehicles are numbered from 0, like the rows of the arrays.
"""

import numpy as np


def build_relation(n_employees: int, n_vehicles: int) -> np.ndarray:
    """Build the bijection R = {(i, i)}, as an array of shape (|R|, 2)."""
    if n_employees != n_vehicles:
        raise ValueError(
            f"a bijection needs |E| = |V|, got {n_employees} and {n_vehicles}"
        )
    indices = np.arange(n_employees)
    return np.column_stack([indices, indices])


def check_relation(relation: np.ndarray, n_employees: int, n_vehicles: int) -> None:
    """Check that R is a subset of E x V with no isolated node (deg(x) >= 1)."""
    employees, vehicles = relation[:, 0], relation[:, 1]
    if (employees < 0).any() or (employees >= n_employees).any():
        raise ValueError("R contains an employee outside E")
    if (vehicles < 0).any() or (vehicles >= n_vehicles).any():
        raise ValueError("R contains a vehicle outside V")
    if len({tuple(pair) for pair in relation.tolist()}) != len(relation):
        raise ValueError("R contains the same pair twice")
    deg_e = np.bincount(employees, minlength=n_employees)  # |V_e|
    deg_v = np.bincount(vehicles, minlength=n_vehicles)  # |E_v|
    if (deg_e == 0).any():
        raise ValueError(f"employees without vehicle: {np.flatnonzero(deg_e == 0).tolist()}")
    if (deg_v == 0).any():
        raise ValueError(f"vehicles without employee: {np.flatnonzero(deg_v == 0).tolist()}")
