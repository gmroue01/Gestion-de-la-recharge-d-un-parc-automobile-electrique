# Gestion de la recharge d'un parc automobile électrique

*Charging management for an electric vehicle fleet.*

A company has a fleet of electric vehicles, one per employee, and only a few
charging stations. Each vehicle needs some time on a charger during the working
day. To plug in or unplug a car, its driver has to walk to the station, so a
charge can only start or end in a slot where the employee is free. The goal of
this project is to **schedule the charges** so that every vehicle gets the
charge it needs, without going over the number of stations and without
disturbing the employees' agendas.

The project is a simulation environment in two independent parts:

1. **Instance generation**: random but realistic employee agendas, exported
   as portable JSON instances.
2. **Optimization models**: models that read an instance and return a
   charging schedule. The first one is a MILP model solved with Gurobi.

The two parts only share the instance format. A model never depends on the
generator, so instances can be generated on one machine and solved on another
(for example on Google Colab), and new models can be added without changing
the environment.

## Project structure

```
.
├── src/
│   └── ev_charging_sim/   # Python package (all source code goes here)
│       ├── __init__.py
│       ├── cli.py            # `ev-charging-sim` command
│       ├── versions.py       # software versions stored in instances and results
│       ├── schema/
│       │   ├── instance.py   # instance format (JSON): environment -> model
│       │   └── result.py     # RunConfig (solver seed, limits) and Result: model -> environment
│       ├── models/
│       │   └── base.py       # Model interface (solve / run) and instance -> arrays translation
│       ├── simulation/
│       │   ├── config.py     # environment parameters, validated with Pydantic
│       │   └── generator.py  # draws instances from a config (rho, kappa, D, delta)
│       └── visualization/
│           └── instance.py   # agenda Gantt chart and summary of the draws
├── configs/               # YAML environment configurations
│   └── default.yaml
├── tests/                 # pytest tests
├── pyproject.toml         # metadata, dependencies, build config (hatchling)
├── README.md
└── LICENSE
```

Dependencies between subpackages:

```
schema/          shared formats, depends on nothing
simulation/      instance generation, depends only on schema
models/          solvers (MILP, ...), depend only on schema
visualization/   figures, depends only on schema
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

```

Then install the package in editable mode (code changes apply without
reinstalling), with the extras you need:

| Use                          | Command                         | Installs                                 |
|------------------------------|---------------------------------|------------------------------------------|
| Generate instances only      | `pip install -e .`              | `numpy`, `pandas`, `matplotlib`          |
| Run the MILP model           | `pip install -e ".[milp]"`      | the above + `gurobipy`                   |
| Develop                      | `pip install -e ".[milp,dev]"`  | the above + `pytest`                     |

### Command line

```bash
# Draw 10 instances from a configuration, with their figures
ev-charging-sim generate configs/default.yaml -n 10 --out agendas --plot

# Draw the figures of existing instances (png, pdf or svg)
ev-charging-sim plot agendas/instance_0.json --format pdf
```

Instance `i` only depends on the configuration seed and on `i`, so
`--start 5 -n 1` gives the same instance as the 6th one of `-n 10`.
`python -m ev_charging_sim ...` works too. See `ev-charging-sim generate --help`.

### On Google Colab

Install straight from GitHub, without cloning the repository:

```python
!pip install "ev-charging-sim[milp] @ git+https://github.com/gmroue01/Gestion-de-la-recharge-d-un-parc-automobile-electrique"
```

Then upload the instance files you generated locally and solve them there.

### Tests

Run the tests:

```bash
pytest
```

### Gurobi license

The `milp` extra installs `gurobipy` with a restricted license that only solves small
models. For bigger instances you need a full license. Academic licenses are
free: see [gurobi.com/academia](https://www.gurobi.com/academia/).

## License

MIT — see [LICENSE](LICENSE).
