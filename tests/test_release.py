"""Check release fixtures without relying on platform-specific detector rounding."""

import base64
import json
import re
import shutil
import subprocess
from importlib.resources import files
from pathlib import Path

import numpy as np
import pytest

from spikeledger import __version__
from spikeledger.detection import detect
from spikeledger.receipts import _load
from spikeledger.recording import demo_recording

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "demo"


def test_example_matches_its_manifest_and_current_review_ui():
    meta, packets = _load(EXAMPLE)
    assert len(packets) == 1
    packet = next(iter(packets.values()))
    assert packet["meta"]["demo"] is True
    assert meta["settings"]["version"] == __version__
    assert meta["events"] == 12 and meta["candidates"] == 37
    html = (EXAMPLE / packet["page"]).read_text(encoding="utf8")
    raw = html.split('<script id="packet" type="application/json">')[1].split("</script>")[0]
    template = files("spikeledger").joinpath("review.html").read_text(encoding="utf8")
    expected = template.replace("@@ID@@", packet["packet"]).replace("@@DATA@@", raw)
    assert html == expected


def test_no_remote_review_dependencies():
    html = (EXAMPLE / "review-001.html").read_text(encoding="utf8")
    assert "connect-src 'none'" in html
    assert "default-src 'none'" in html
    assert not re.search(r"<(?:script|link|iframe|img)\b[^>]+(?:src|href)\s*=", html, re.I)
    assert not re.search(r"\b(?:fetch|XMLHttpRequest|WebSocket|sendBeacon)\s*\(", html)


def test_public_waveforms_come_from_the_generator():
    rec = demo_recording()
    signals, _ = detect(rec)
    source = json.loads((EXAMPLE / "source-map.json").read_text(encoding="utf8"))
    assert source["role"] == "synthetic" and source["source_sha256"] == rec.source
    assert set(source) == {"role", "source_sha256", "recording_id", "samples", "first_sample"}
    html = (EXAMPLE / "review-001.html").read_text(encoding="utf8")
    raw = html.split('<script id="packet" type="application/json">')[1].split("</script>")[0]
    page = json.loads(raw)
    assert set(page) == {"meta", "waves"}
    assert page["meta"]["settings"]["channels"] == rec.channels
    for event, wave in zip(page["meta"]["events"], page["waves"], strict=True):
        assert set(event) == {"id", "anchor", "start", "end", "points"}
        actual = np.frombuffer(base64.b64decode(wave, validate=True), dtype="<f4")
        expected = signals[:, event["start"] : event["end"]].ravel()
        np.testing.assert_allclose(actual, expected, atol=1e-5, rtol=1e-6)


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is needed to check ignore rules")
def test_only_named_project_files_are_visible_to_git(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    shutil.copyfile(ROOT / ".gitignore", tmp_path / ".gitignore")
    public = {
        line[2:]
        for line in (ROOT / ".gitignore").read_text().splitlines()
        if line.startswith("!/") and not line.endswith("/")
    }
    private = {
        "run/README.md",
        "run/LICENSE-note.txt",
        "run/.gitignore",
        "run/signals.edf",
        "run/review-001.html",
        "run/result.csv",
        "run/source-map.json",
        "model.pt",
        "src/spikeledger/local.py",
        "tests/test_local.py",
        "examples/private.py",
        "docs/private.md",
        "examples/demo/receipt.csv",
    }
    assert not public.intersection(private)
    for name in public:
        assert (ROOT / name).is_file()
    for name in (public | private) - {".gitignore"}:
        f = tmp_path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.touch()
    visible = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard"], cwd=tmp_path, text=True
    )
    assert set(visible.splitlines()) == public


def test_local_document_links():
    for path in [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]:
        for url in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf8")):
            if url.startswith("https://"):
                continue
            dst = (path.parent / url.split("#")[0]).resolve()
            assert dst.is_relative_to(ROOT) and dst.is_file(), (path.name, url)
