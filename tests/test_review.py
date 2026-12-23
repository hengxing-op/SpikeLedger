import csv
import json
import shutil

import pytest

from spikeledger.packets import build, write_csv
from spikeledger.receipts import FIELDS, merge, resolve
from spikeledger.recording import demo_recording


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def write_receipt(out, pack, status="accepted"):
    lines = []
    for event in pack["meta"]["events"]:
        points = resolve(pack["meta"], event, status, "")[1]
        lines.append(
            dict(
                schema="sl1",
                packet=pack["packet"],
                event_id=event["id"],
                status=status,
                edits="",
                sequence=">".join(c for c, t in points),
                samples="|".join(str(t) for c, t in points),
            )
        )
    write_csv(out, FIELDS, lines)
    return out


def imports(tmp_path):
    f = tmp_path / "peaks.csv"
    f.write_text("channel,sample,stage\nA1,1000,W\nA3,1010,W\nA2,1020,W\nB1,2000,unknown\n")
    return f


def test_partial_edit_provenance(tmp_path):
    run = tmp_path / "run"
    pack = build(demo_recording(), run, peaks=imports(tmp_path))["packets"][0]
    receipt = write_receipt(tmp_path / "a.csv", pack)
    lines = read(receipt)
    assert lines[0]["sequence"] == "A1>A3>A2"
    lines[0].update(edits="A3:1030", sequence="A1>A2>A3", samples="1000|1020|1030")
    lines[1].update(status="uncertain", sequence="", samples="")
    modified = tmp_path / "copy (1).csv"
    write_csv(modified, FIELDS, lines)
    assert merge(run, [modified], tmp_path / "result") == (2, 3)
    result = read(tmp_path / "result/confirmed.csv")
    assert [r["source"] for r in result] == ["accepted_original", "accepted_original", "manual"]
    assert result[-1]["seconds"] == "1.03"
    assert read(tmp_path / "result/audit.csv")[-1]["source"] == "uncertain"


def test_ties_scope_and_unreviewed(tmp_path):
    p = imports(tmp_path)
    p.write_text("channel,sample\nA1,10\nA3,10\nA2,10\n")
    pack = build(demo_recording(), tmp_path / "run", peaks=p, targets=["A3", "A2"])["packets"][0]
    m = pack["meta"]
    e = m["events"][0]
    assert resolve(m, e, "accepted", "")[1] == [("A3", 10), ("A2", 10)]
    assert resolve(m, e, "accepted", "A3:x")[1] == [("A2", 10)]
    with pytest.raises(ValueError):
        resolve(m, e, "accepted", "A1:8")
    f = write_receipt(tmp_path / "ok.csv", pack)
    merge(tmp_path / "run", [f], tmp_path / "out")
    audit = read(tmp_path / "out/audit.csv")
    assert audit[0]["source"] == "unreviewed" and not audit[0]["final"]


@pytest.mark.parametrize(
    "bad",
    [
        "A1:-1",
        "A3:999999",
        "A1:0",
        "A7:1100",
        "A1:1000|A1:1001",
        "A1:x|A3:x|A2:x",
        "A1:101.0",
        "B1:x",
        "A2:",
        "C1=2",
    ],
)
def test_invalid_edits(tmp_path, bad):
    meta = build(demo_recording(), tmp_path / "run", peaks=imports(tmp_path))["packets"][0]["meta"]
    with pytest.raises(ValueError):
        resolve(meta, meta["events"][0], "accepted", bad)


@pytest.mark.parametrize(
    "error",
    ["order", "count", "extra", "event", "sequence", "samples", "status", "schema", "packet"],
)
def test_corrupt_receipt(tmp_path, error):
    run = tmp_path / "run"
    p = build(demo_recording(), run)["packets"][0]
    f = write_receipt(tmp_path / "ok.csv", p)
    data = read(f)
    if error == "order":
        data.reverse()
    elif error == "count":
        data.pop()
    elif error == "extra":
        data.append(data[0])
    else:
        data[0]["event_id" if error == "event" else error] = "bad"
    wrong = tmp_path / "wrong.csv"
    write_csv(wrong, FIELDS, data)
    with pytest.raises(ValueError):
        merge(run, [wrong], tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_packet_splits_duplicates_and_pending(tmp_path):
    run = tmp_path / "run"
    m = build(demo_recording(), run, batch_size=4)
    assert len(m["packets"]) >= 2
    first = write_receipt(tmp_path / "part.csv", m["packets"][0])
    with pytest.raises(ValueError, match="Two versions"):
        merge(run, [first, first], tmp_path / "dup")
    with pytest.raises(ValueError, match="Incomplete"):
        merge(run, [first], tmp_path / "fail")
    total, n = merge(run, [first], tmp_path / "partial", partial=True)
    assert total == m["events"] and n > 0
    assert read(tmp_path / "partial/events.csv")[-1]["status"] == "pending"
    remaining = [
        write_receipt(tmp_path / f"p{i}.csv", pack, "rejected")
        for i, pack in enumerate(m["packets"][1:])
    ]
    assert merge(run, [*remaining, first], tmp_path / "all") == (total, n)


@pytest.mark.parametrize(
    "name", ["review-001.html", "source-map.json", "candidates.csv", "manifest.json"]
)
def test_changed_inputs(tmp_path, name):
    run = tmp_path / "run"
    m = build(demo_recording(), run)
    f = write_receipt(tmp_path / "r.csv", m["packets"][0])
    if name == "manifest.json":
        m["packets"][0]["meta"]["events"].reverse()
        (run / name).write_text(json.dumps(m))
    else:
        with (run / name).open("ab") as s:
            s.write(b"!")
    with pytest.raises(ValueError):
        merge(run, [f], tmp_path / "out")


def test_location_independence_and_foreign_receipts(tmp_path):
    a, b = tmp_path / "one", tmp_path / "two"
    p = imports(tmp_path)
    x = build(demo_recording(), a, peaks=p)
    renamed = p.rename(tmp_path / "without identifiers.csv")
    y = build(demo_recording(), b, peaks=renamed)
    assert x == y
    f = write_receipt(tmp_path / "r.csv", x["packets"][0])
    moved = tmp_path / "relocated"
    shutil.copytree(a, moved)
    assert merge(moved, [f], tmp_path / "ok")[0] == 2
    build(demo_recording(), tmp_path / "other", targets=["A1"])
    with pytest.raises(ValueError, match="foreign"):
        merge(tmp_path / "other", [f], tmp_path / "foreign")
    assert str(tmp_path) not in (a / "review-001.html").read_text(encoding="utf8")


def test_no_default_cap(tmp_path):
    p = tmp_path / "peaks.csv"
    p.write_text("channel,sample,stage\n" + "".join(f"A1,{i * 70},W\n" for i in range(401)))
    m = build(demo_recording(), tmp_path / "run", peaks=p)
    assert m["events"] == 401
    assert sum(len(j["meta"]["events"]) for j in m["packets"]) == 401


def test_review_page_contains_only_display_data_and_integrity_fields(tmp_path):
    recording = demo_recording()
    recording.mapping = {"role": "local", "labels": ["PrivateSentinel"]}
    run = tmp_path / "run"
    manifest = build(recording, run, peaks=imports(tmp_path), targets=["A1"])
    page = (run / "review-001.html").read_text(encoding="utf8")
    meta = manifest["packets"][0]["meta"]
    assert set(meta) == {"schema", "settings", "events", "binding", "demo"}
    assert set(meta["settings"]) == {"channels", "fs", "reference", "targets"}
    assert not meta["demo"]
    for value in (recording.source, manifest["recording_id"], "PrivateSentinel", str(tmp_path)):
        assert value not in page
    assert "PrivateSentinel" in (run / "source-map.json").read_text()
    assert "stage" in read(run / "candidates.csv")[0]


def test_local_detector_settings_still_bind_the_receipt(tmp_path):
    run = tmp_path / "input"
    manifest = build(demo_recording(), run)
    receipt = write_receipt(tmp_path / "review.csv", manifest["packets"][0])
    manifest["settings"]["threshold"] = 9
    (run / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="protocol"):
        merge(run, [receipt], tmp_path / "result")


@pytest.mark.parametrize("mode", ["automatic", "peaks", "tagged"])
def test_detection_and_review_do_not_need_study_labels(tmp_path, mode):
    run, out = tmp_path / "run", tmp_path / "out"
    peakfile = None
    if mode != "automatic":
        peakfile = tmp_path / "peaks.csv"
        peakfile.write_text(
            "channel,sample,stage\nA1,1000,W\nA2,1003,N2\nA1,2000,post\n"
            if mode == "tagged"
            else "channel,sample\nA1,1000\nA2,1003\nA1,2000\n"
        )
    pack = build(demo_recording(), run, peaks=peakfile)["packets"][0]
    assert all("stage" not in e for e in pack["meta"]["events"])
    receipt = write_receipt(tmp_path / "results.csv", pack)
    merge(run, [receipt], out)
    events = read(out / "events.csv")
    candidates = read(run / "candidates.csv")
    if mode == "tagged":
        assert [c["stage"] for c in candidates] == ["W", "N2", "post"]
        assert [e["stage"] for e in events] == ["mixed", "post"]
    else:
        assert "stage" not in candidates[0] and "stage" not in events[0]


@pytest.mark.parametrize("content", ["A1,30\nA1,30", "A1,9999999", "A1,-1", "A0,31", "A1,2.5"])
def test_invalid_external_candidates(tmp_path, content):
    f = tmp_path / "bad.csv"
    f.write_text("channel,sample\n" + content + "\n")
    with pytest.raises(ValueError):
        build(demo_recording(), tmp_path / "bad", peaks=f)
    assert not (tmp_path / "bad").exists()
