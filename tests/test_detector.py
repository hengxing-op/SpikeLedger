"""Generated signals only. These tests do not measure clinical accuracy."""

import csv
import json

import numpy as np
import pytest
from pyedflib import highlevel

from spikeledger.aied_channel_canonicalization import (
    canonicalize_channel_label,
    validate_ref0_canonicalization,
)
from spikeledger.aied_edf_channel_role_identity import ChannelRoleIdentityError
from spikeledger.cli import main
from spikeledger.detection import detect, group_events
from spikeledger.packets import build
from spikeledger.recording import Recording, demo_recording, load_recording


def test_generic_contact_formats_after_role_selection():
    for raw, expected in {
        "EEG C3-Ref-0": "C3",
        "EEG F4-Ref-0": "F4",
        "POL E1": "E1",
        "POLE1": "E1",
        "POLK10": "K10",
        "ASEEG1": "A1",
        "BSEEG2": "B2",
        "A-site1": "A1",
        "A-left-site1": "A1",
        "K-area-site1": "K1",
        "CC1": "CC1",
    }.items():
        actual = canonicalize_channel_label(raw)
        assert actual == expected
        validate_ref0_canonicalization(raw, actual)


@pytest.mark.parametrize("rate", [200, 256, 512, 1000, 1024, 2000])
def test_native_timing_and_no_sleep_required(tmp_path, rate):
    rng = np.random.default_rng(42)
    x = rng.normal(0, 0.3, (2, rate * 6))
    times = [rate + 3, rate * 4 + 1]
    for t, polarity in zip(times, [1, -1]):
        half = round(0.029 * rate)
        x[0, t - half : t + half + 1] += polarity * 70 * np.bartlett(2 * half + 1)
    src = tmp_path / "synthetic.csv"
    np.savetxt(src, x.T, delimiter=",", header="A1,A2", comments="")
    rec = load_recording(src, rate)
    _, peaks = detect(rec)
    assert [p["channel"] for p in peaks] == ["A1", "A1"]
    assert [p["sample"] for p in peaks] == times
    assert all("stage" not in p for p in peaks)
    assert build(rec, tmp_path / "output")["events"] == 2


def test_clustering_limits_and_repeat_contact():
    rows = [
        dict(channel=c, sample=t, keep=True)
        for c, t in [("A1", 1), ("A2", 31), ("A3", 32), ("A3", 33)]
    ]
    assert [len(g) for g in group_events(rows, 1000)] == [2, 1, 1]
    rows[0]["keep"] = False
    assert [len(g) for g in group_events(rows, 1000)] == [2, 1]


def test_reference_is_explicit():
    x = np.random.default_rng(1).normal(0, 1, (5, 12000))
    for i in (3000, 6000, 9000):
        x[0, i - 30 : i + 31] += 350 * np.bartlett(61)
    rec = Recording(x, 1000, ["C1", "C2", "C3", "C4", "C5"], "fixture", {})
    _, recorded = detect(rec)
    _, average = detect(rec, reference="average")
    assert [p["channel"] for p in recorded] == ["C1"] * 3
    assert len(average) > len(recorded)
    assert len(group_events(average, 1000)) == 3


def test_flat_no_candidates(tmp_path):
    result = build(Recording(np.zeros((1, 500)), 250, ["A1"], "demo", {}), tmp_path / "run")
    assert result["events"] == 0 and result["packets"] == []
    assert (tmp_path / "run/candidates.csv").exists()


@pytest.mark.parametrize("headers", ["A1,A1", "A1,a1", "Name,Age", "A1,<svg>", "A1,EEG C3", "X,2"])
def test_unsafe_csv_headers(tmp_path, headers):
    src = tmp_path / "test.csv"
    src.write_text(headers + "\n" + "0,0\n" * 800)
    with pytest.raises(ValueError):
        load_recording(src, 200)


@pytest.mark.parametrize("value", ["nan", "inf", "", "2,3"])
def test_bad_row_cannot_shift_clock(tmp_path, value):
    path = tmp_path / "in.csv"
    path.write_text("A1\n" + "1\n" * 500 + value + "\n")
    with pytest.raises(ValueError):
        load_recording(path, 200)


def edf(tmp_path, names, units="uV", rate=1000):
    path = tmp_path / "recording.edf"
    labels = highlevel.make_signal_headers(names, dimension=units, sample_frequency=rate)
    x = np.stack([np.full(rate * 3, float(i)) for i in range(len(names))])
    assert highlevel.write_edf(str(path), x, labels, header=highlevel.make_header())
    return path


def test_real_edf_roles_and_native_index(tmp_path):
    names = [
        "EEG C1-Ref",
        "EEG C2-Ref",
        "EEG C3-Ref",
        "EEG C4-Ref",
        "EEG C5-Ref",
        "EKG",
        "EEG F3-Ref",
        "EEG C3-Ref",
        "EEG P3-Ref",
        "EEG F4-Ref",
        "EEG C4-Ref",
        "EEG P4-Ref",
    ]
    path = edf(tmp_path, names)
    r = load_recording(path, channels=["C4", "C3"])
    assert r.mapping["raw_indices"] == [3, 2] and r.mapping["boundary_index"] == 5
    assert r.fs == 1000
    assert r.mapping["boundary_marker"] == "EKG"
    with pytest.raises(ChannelRoleIdentityError):
        load_recording(path, channels=["P3"])
    with pytest.raises(ValueError):
        load_recording(path)


@pytest.mark.parametrize(
    "names", [["A1", "A2"], ["A1", "EEG A1-Ref", "ECG"], ["EKG", "A1"], ["A1-A2", "HEART"]]
)
def test_fail_closed(tmp_path, names):
    with pytest.raises(ValueError):
        load_recording(edf(tmp_path, names), channels=["A2" if "-" in names[0] else "A1"])


def test_volts(tmp_path):
    r = load_recording(edf(tmp_path, ["A1", "A2", "ECGR"], units="mV"), channels=["A2"])
    assert np.isclose(r.data[0].mean(), 1000, atol=10)


@pytest.mark.parametrize(
    "label,requested",
    [("A1-2", "A2"), ("A1A2", "A2"), ("A2", "ASEEG2"), ("A2", "A02")],
)
def test_edf_reject_ambiguous_label_or_selection(tmp_path, label, requested):
    with pytest.raises(ValueError):
        load_recording(edf(tmp_path, [label, "EKG"]), channels=[requested])


def test_edf_reference_suffix_preserved(tmp_path):
    rec = load_recording(edf(tmp_path, ["EEG A1-Ref-0", "EKG"]), channels=["A1"])
    assert rec.mapping["raw_indices"] == [0]


def test_edf_discontinuous(tmp_path):
    path = edf(tmp_path, ["A1", "ECG"])
    raw = bytearray(path.read_bytes())
    raw[192:197] = b"EDF+D"
    path.write_bytes(raw)
    with pytest.raises(ValueError, match="Discontinuous"):
        load_recording(path, channels=["A1"])


def test_cli(tmp_path):
    out = tmp_path / "demo"
    assert main(["demo", "-o", str(out)]) == 0
    assert json.loads((out / "manifest.json").read_text())["events"] > 0
    assert main(["demo", "-o", str(out)]) == 1
    assert main(["detect", str(tmp_path / "missing.csv"), "-o", str(tmp_path / "other")]) == 1
    assert not (tmp_path / "other").exists()


def test_unscored_border_and_negative_are_preserved(tmp_path, monkeypatch):
    import spikeledger.cnn as m

    monkeypatch.setattr(
        m, "scorer", lambda path: lambda x, rows, fs: [None] + [0.1] * (len(rows) - 1)
    )
    meta = build(demo_recording(), tmp_path / "run", model="mock")
    with (tmp_path / "run/candidates.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert any(r["cnn"] == "" and r["keep"] == "True" for r in rows)
    assert any(r["keep"] == "False" for r in rows)
    assert len(rows) == meta["candidates"]
