"""Native-sample alignment for bounded processing on both file formats."""

import csv

import numpy as np
import pytest
from pyedflib import highlevel

from spikeledger.cli import main
from spikeledger.packets import build
from spikeledger.recording import load_recording


@pytest.mark.parametrize("suffix", [".csv", ".edf"])
def test_source_sample_roundtrip(tmp_path, suffix):
    x = np.random.default_rng(7).normal(0, 0.2, 12000)
    x[7270:7331] += 80 * np.bartlett(61)
    p = tmp_path / ("signal" + suffix)
    kw = {"channels": ["C3"]}
    if suffix == ".csv":
        np.savetxt(p, x, header="C3", comments="")
        kw["fs"] = 1000
    else:
        signals = [x, x * 0, x * 0]
        headers = highlevel.make_signal_headers(
            ["EEG C3-Ref", "EKG", "EEG C3-Ref"], sample_frequency=1000
        )
        highlevel.write_edf(str(p), signals, headers, header=highlevel.make_header())
    rec = load_recording(p, **kw, start=5000, stop=11000)
    assert rec.offset == 5000 and rec.data.shape == (1, 6000)
    assert rec.data[0].argmax() == 2300
    manifest = build(rec, tmp_path / "run")
    event = manifest["packets"][0]["meta"]["events"][0]
    assert event["anchor"] == 7300
    assert (event["start"], event["end"]) == (7000, 7701)
    ext = tmp_path / "peaks.csv"
    ext.write_text("channel,sample\nC3,7300\n")
    other = build(rec, tmp_path / "import", peaks=ext)
    assert other["packets"][0]["meta"]["events"][0]["id"] == event["id"]
    ext.write_text("channel,sample\nC3,3999\n")
    with pytest.raises(ValueError):
        build(rec, tmp_path / "bad", peaks=ext)
    with pytest.raises(ValueError):
        load_recording(p, **kw, start=0, stop=15000)


def test_cli_options_and_empty_state(tmp_path):
    z = tmp_path / "a.csv"
    z.write_text("A1\n" + "0\n" * 4500)
    p = tmp_path / "peaks.csv"
    p.write_text("channel,sample\nA1,2210\n")
    folder = tmp_path / "out"
    assert (
        main(
            [
                "detect",
                str(z),
                "--fs",
                "500",
                "--start",
                "1000",
                "--stop",
                "3000",
                "--peaks",
                str(p),
                "-o",
                str(folder),
            ]
        )
        == 0
    )
    with (folder / "candidates.csv").open() as f:
        assert next(csv.DictReader(f))["sample"] == "2210"
    assert (
        main(["detect", str(z), "--fs", "500", "--start", "-1", "-o", str(tmp_path / "bad")]) == 1
    )
