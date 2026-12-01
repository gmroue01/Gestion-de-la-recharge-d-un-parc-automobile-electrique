import json
from pathlib import Path

import pytest

from ev_charging_sim.cli import main
from ev_charging_sim.schema import load_instance

DEFAULT_CONFIG = str(Path(__file__).parents[1] / "configs" / "default.yaml")


def test_generate_writes_instances(tmp_path):
    assert main(["generate", DEFAULT_CONFIG, "-n", "3", "--out", str(tmp_path)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "instance_0.json", "instance_1.json", "instance_2.json"
    ]
    assert load_instance(tmp_path / "instance_2.json").id == 2


def test_generate_with_plot_and_start(tmp_path):
    args = ["generate", DEFAULT_CONFIG, "-n", "1", "--start", "4", "--out", str(tmp_path),
            "--plot", "--format", "svg"]
    assert main(args) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "agendas_4.svg", "instance_4.json", "summary_4.svg"
    ]


def test_start_gives_the_same_instance(tmp_path):
    main(["generate", DEFAULT_CONFIG, "-n", "3", "--out", str(tmp_path / "a")])
    main(["generate", DEFAULT_CONFIG, "--start", "2", "--out", str(tmp_path / "b")])
    assert load_instance(tmp_path / "a" / "instance_2.json") == \
        load_instance(tmp_path / "b" / "instance_2.json")


def test_plot_existing_instance(tmp_path):
    main(["generate", DEFAULT_CONFIG, "--out", str(tmp_path)])
    assert main(["plot", str(tmp_path / "instance_0.json"), "--out", str(tmp_path / "fig")]) == 0
    assert sorted(p.name for p in (tmp_path / "fig").iterdir()) == ["agendas_0.png", "summary_0.png"]


def test_invalid_config_returns_error(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text(Path(DEFAULT_CONFIG).read_text(encoding="utf-8").replace(
        "meeting_rate: 0.3", "meeting_rate: 1.5"), encoding="utf-8")
    assert main(["generate", str(bad), "--out", str(tmp_path)]) == 1
    assert "meeting_rate" in capsys.readouterr().err


def test_missing_file_returns_error(tmp_path, capsys):
    assert main(["plot", str(tmp_path / "nope.json")]) == 1
    assert "error" in capsys.readouterr().err


@pytest.mark.parametrize("args", [["generate", DEFAULT_CONFIG, "-n", "0"],
                                  ["generate", DEFAULT_CONFIG, "--start", "-1"],
                                  ["generate", DEFAULT_CONFIG, "--format", "jpg"]])
def test_bad_arguments_exit(args):
    with pytest.raises(SystemExit):
        main(args)
