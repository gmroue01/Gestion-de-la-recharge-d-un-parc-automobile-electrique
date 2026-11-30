# Gestion de la recharge d'un parc automobile électrique

*Charging management for an electric vehicle fleet.*

A company has a fleet of electric vehicles, one per employee, and only a few
charging stations. Each vehicle needs some time on a charger during the working
day. To plug in or unplug a car, its driver has to walk to the station, so a
charge can only start or end in a slot where the employee is free. The goal of
this project is to **schedule the charges** so that every vehicle gets the
charge it needs, without going over the number of stations and without
disturbing the employees' agendas.

The project is a simulation environment in two parts:

1. **Instance generation**: random but realistic employee agendas.
2. **Optimization**: a MILP model, solved with Gurobi, that finds the best
   charging schedule for each employee's vehicle.

## Project structure

```
.
├── src/
│   └── ev_fleet_charging/   # Python package (all source code goes here)
│       └── __init__.py
├── tests/                   # pytest tests
├── pyproject.toml           # metadata, dependencies, build config (hatchling)
├── README.md
└── LICENSE
```

Generated outputs (`agendas/`, `results/`) are ignored by git.

## Project status

> The `development` branch is being restarted with a packaged layout.
> The previous prototype (flat scripts) is still in git history, at commit
> `afc209e`:
>
> ```bash
> git show afc209e:agenda.py
> ```

What exists so far (in history):

- [x] Random generator of realistic employee agendas
- [x] Export of instances to JSON and CSV
- [x] Gantt chart view of the agendas
- [ ] Optimization model / solver for charge scheduling
- [ ] Result visualization and evaluation

## Problem model

The working day is cut into fixed time slots:

| Parameter        | Value                          |
|------------------|--------------------------------|
| Day              | 8:00 → 17:00                   |
| Slot length      | 15 min (so 36 slots, `t = 0…35`) |
| Lunch break      | 12:00 → 13:00 (slots 16–19)    |

Each employee slot has one of these types:

| Type             | Meaning                                          |
|------------------|--------------------------------------------------|
| `available`      | The employee can go to a station                 |
| `meeting`        | The employee is in a meeting                     |
| `do not disturb` | The employee must not be interrupted             |
| `break`          | Lunch break (same for everyone)                  |

Instance data:

| Symbol | Meaning                                              |
|--------|------------------------------------------------------|
| `E`    | Number of employees                                  |
| `V`    | Number of vehicles (one per employee, so `V = E`)    |
| `p[v]` | Charging time of vehicle `v`, in slots               |
| `B`    | Number of charging stations                          |

## Instance generation (previous prototype)

The prototype's `agenda.py` built random but plausible agendas: each day starts fully
`available`, the lunch break is added, then 5 blocks of 2 to 8 slots of a
random type are placed in free time without overlapping. The default run made
10 instances with `E = V = 3`, `p = 8` slots (2 h) per vehicle and `B = 1`,
and wrote them to `agendas/` (ignored by git):

```
agendas/
├── instance_<i>.json   # full instance
├── agendas_<i>.csv     # one row per employee, one column per slot
└── agendas_<i>.png     # Gantt chart of the agendas
```

### JSON format

```json
{
  "id": 0,
  "nb_employees": 3,
  "nb_vehicules": 3,
  "Charging_time": [8, 8, 8],
  "nb_charging_station": 1,
  "slot_time_labels": ["8:00", "8:15", "...", "16:45"],
  "agendas_per_employee": [
    ["meeting", "meeting", "available", "...", "break", "..."]
  ]
}
```

### CSV format

```csv
employee,8:00,8:15,8:30,...,16:45
0,meeting,meeting,available,...,available
```

## Getting started

Requires Python 3.12+.

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Linux / macOS
source venv/bin/activate

pip install -e ".[dev]"
```

This installs the package in editable mode (code changes apply without
reinstalling), its dependencies (`gurobipy`, `numpy`, `pandas`, `matplotlib`)
and the development tools (`pytest`).

Run the tests:

```bash
pytest
```

### Gurobi license

`pip` installs `gurobipy` with a restricted license that only solves small
models. For bigger instances you need a full license. Academic licenses are
free: see [gurobi.com/academia](https://www.gurobi.com/academia/).

## License

MIT — see [LICENSE](LICENSE).
