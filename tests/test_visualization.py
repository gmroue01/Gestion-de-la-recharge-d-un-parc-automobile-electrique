from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no display needed

import matplotlib.pyplot as plt
import pytest

from ev_charging_sim.schema import Instance
from ev_charging_sim.simulation import generate_instance, load_config
from ev_charging_sim.visualization import plot_agendas, plot_instance_summary, save_figure
from ev_charging_sim.visualization.instance import _hour_ticks, _runs

DEFAULT_CONFIG = Path(__file__).parents[1] / "configs" / "default.yaml"


@pytest.fixture
def instance():
    return generate_instance(load_config(DEFAULT_CONFIG), 0)


def test_runs_groups_consecutive_slots():
    assert _runs([]) == []
    assert _runs([1, 2, 3, 7, 9, 10]) == [(1, 3), (7, 1), (9, 2)]


def test_hour_ticks(instance):
    ticks, labels = _hour_ticks(instance)
    assert ticks == list(range(0, 37, 4))
    assert labels[0] == "08:00" and labels[-1] == "17:00"


@pytest.mark.parametrize("plot", [plot_agendas, plot_instance_summary])
def test_figures_are_saved(instance, plot, tmp_path):
    path = tmp_path / "figure.png"
    save_figure(plot(instance), path)
    assert path.stat().st_size > 0
    assert not plt.get_fignums()  # figure released


def test_agendas_one_row_per_employee(instance):
    fig = plot_agendas(instance)
    labels = [t.get_text() for t in fig.axes[0].get_yticklabels()]
    assert labels == [f"e{e.id}" for e in instance.employees]
    plt.close(fig)


def test_summary_without_metadata(instance):
    # An instance written by hand has no generator config: no reference lines, no crash.
    bare = Instance.model_validate({**instance.model_dump(), "metadata": {}})
    plt.close(plot_instance_summary(bare))
