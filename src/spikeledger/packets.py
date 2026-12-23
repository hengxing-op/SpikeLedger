"""Portable, path-independent packets. Keep source maps local."""

import base64
import csv
import json
from contextlib import contextmanager
from hashlib import sha256
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import __version__
from .detection import detect, group_events, imported
from .recording import contacts

SCHEMA = "sl1"
MAX_PAGE_BYTES = 24_000_000


def canonical(obj):
    return json.dumps(
        obj, separators=(",", ":"), ensure_ascii=True, sort_keys=True, allow_nan=False
    )


def fingerprint(obj):
    return sha256(canonical(obj).encode()).hexdigest()


def review_metadata(settings, recording_id, demo, events):
    """Expose only display settings. Bind the page to its local run and event list."""
    return dict(
        schema=SCHEMA,
        settings={k: settings[k] for k in ("channels", "fs", "reference", "targets")},
        binding=fingerprint([recording_id, settings, [e["id"] for e in events]]),
        demo=demo,
        events=events,
    )


@contextmanager
def fresh(path):
    """Build in a sibling directory; never clean, overwrite or append prior work."""
    dest = Path(path).absolute()
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Choose a new output directory.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent, prefix=".sl-") as temp:
        build = Path(temp) / "new"
        build.mkdir()
        yield build
        if dest.exists() or dest.is_symlink():
            raise FileExistsError("Output already exists.")
        build.rename(dest)


def write_csv(path, keys, rows):
    with path.open("x", encoding="utf8", newline="") as handle:
        out = csv.DictWriter(handle, fieldnames=keys)
        out.writeheader()
        out.writerows(rows)


def _render(root, number, meta, waves):
    page = f"review-{number:03d}.html"
    raw = canonical(dict(meta=meta, waves=waves)).replace("<", r"\u003c")
    packet = sha256(raw.encode()).hexdigest()
    template = files("spikeledger").joinpath("review.html").read_text(encoding="utf8")
    html = template.replace("@@ID@@", packet).replace("@@DATA@@", raw).encode("utf8")
    (root / page).write_bytes(html)
    return dict(page=page, packet=packet, html_sha256=sha256(html).hexdigest(), meta=meta)


def build(
    recording,
    out,
    *,
    threshold=8.0,
    group_ms=30,
    reference="recorded",
    targets=None,
    peaks=None,
    model=None,
    batch_size=80,
):
    """Detect or import candidates, export all rows and bounded HTML review pages."""
    if not 1 <= batch_size <= 500:
        raise ValueError("Batch size must be between 1 and 500.")
    channels = recording.channels
    fs = recording.fs
    if len(channels) > 256:
        raise ValueError("Use batches of at most 256 recorded contacts.")
    targets = contacts(targets) if targets is not None else []
    if not set(targets).issubset(channels):
        raise ValueError("Unknown target")
    settings = dict(
        reference=reference,
        group_ms=group_ms,
        fs=fs,
        channels=channels,
        mode="import" if peaks else "template",
        targets=targets,
        version=__version__,
        first_sample=recording.offset,
        stop_sample=recording.offset + recording.data.shape[1],
    )
    with fresh(out) as root:
        if peaks is not None:
            if model or reference != "recorded" or threshold != 8:
                raise ValueError(
                    "Imported peaks require unmodified signals and no detector options."
                )
            traces, rows = recording.data, imported(peaks, recording)
        else:
            cnn = None
            if model is not None:
                from .cnn import OFFICIAL_SHA256, scorer

                cnn = scorer(model)
                settings["cnn_sha256"] = OFFICIAL_SHA256
            traces, rows = detect(recording, threshold, reference, cnn)
            settings["threshold"] = threshold
        for row in rows:
            row["sample"] += recording.offset
            row["coarse"] += recording.offset
        groups = group_events(rows, fs, group_ms)
        recording_id = fingerprint([recording.source, fs, channels, reference])
        manifest = dict(
            schema=SCHEMA,
            recording_id=recording_id,
            settings=settings,
            packets=[],
            candidates=len(rows),
            events=len(groups),
        )
        private = dict(
            recording_id=recording_id,
            source_sha256=recording.source,
            samples=traces.shape[1],
            first_sample=recording.offset,
            **recording.mapping,
        )
        (root / "source-map.json").write_text(canonical(private), encoding="utf8")
        demo = recording.mapping.get("role") == "synthetic"
        events = []
        waves = []
        size = 0

        def flush():
            if events:
                meta = review_metadata(settings, recording_id, demo, events.copy())
                item = _render(root, len(manifest["packets"]) + 1, meta, waves)
                manifest["packets"].append(item)
                events.clear()
                waves.clear()

        ids = set()
        for group in groups:
            picks = [[p["channel"], p["sample"]] for p in group]
            uid = fingerprint([recording_id, picks])[:32]
            if uid in ids:
                raise ValueError("Event identity collision")
            ids.add(uid)
            for row in group:
                row["event_id"] = uid
            anchor = picks[0][1]
            lo = max(recording.offset, anchor - round(0.30 * fs))
            hi = min(recording.offset + traces.shape[1], anchor + round(0.40 * fs) + 1)
            wave = traces[:, lo - recording.offset : hi - recording.offset].astype("<f4")
            if not np.isfinite(wave).all():
                raise ValueError("Nonfinite display voltage")
            buf = base64.b64encode(wave.tobytes()).decode("ascii")
            if len(buf) > MAX_PAGE_BYTES:
                raise ValueError("Reduce the number of channels per recording.")
            if len(events) >= batch_size or size + len(buf) > MAX_PAGE_BYTES:
                flush()
                size = 0
            events.append(
                dict(
                    id=uid,
                    anchor=anchor,
                    start=lo,
                    end=hi,
                    points=picks,
                )
            )
            waves.append(buf)
            size += len(buf)
        flush()
        # Only the analyst's local table retains explicitly imported study labels.
        extra = ["stage"] if rows and "stage" in rows[0] else []
        write_csv(
            root / "candidates.csv",
            ["event_id", "channel", "sample", "coarse", *extra, "score", "cnn", "keep"],
            rows,
        )
        manifest["candidate_sha256"] = sha256((root / "candidates.csv").read_bytes()).hexdigest()
        manifest["map_sha256"] = sha256((root / "source-map.json").read_bytes()).hexdigest()
        (root / "manifest.json").write_text(canonical(manifest), encoding="utf8")
        return manifest
