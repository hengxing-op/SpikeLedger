"""Template proposals, native sample refinement and explicit event grouping."""

import csv
from math import gcd

import numpy as np
from scipy import signal


def template_candidates(x, threshold):
    """AiED-inspired triangular template score, operating exclusively at 200 Hz."""
    kernel = np.array([-2, -1, 1, 2]) / 8
    template = np.convolve(kernel, np.convolve(signal.windows.triang(12), kernel, "valid"))
    corr = np.convolve(x - np.mean(x), template, "valid")
    bg = np.full(200, 1 / 200)
    variance = np.convolve(corr * corr, bg, "valid") - np.convolve(corr, bg, "valid") ** 2
    sigma = np.sqrt(max(0.0, np.median(variance)))
    if sigma <= 1e-10:
        return
    score = np.abs(corr - corr.mean()) / sigma
    for peak in signal.find_peaks(score, height=threshold, distance=13)[0]:
        yield int(peak + 6), float(score[peak])


def _refine(y, center, rate):
    start = max(0, center - round(rate * 0.015))
    stop = min(len(y), center + round(rate * 0.005) + 1)
    pre = y[max(0, center - round(rate * 0.16)) : max(0, center - round(rate * 0.11))]
    base = float(np.mean(pre)) if len(pre) else float(np.median(y[start:stop]))
    return int(start + np.argmax(np.abs(y[start:stop] - base)))


def _at_200(x, fs):
    div = gcd(200, fs)
    return signal.resample_poly(x, 200 // div, fs // div)


def detect(recording, threshold=8.0, reference="recorded", cnn=None):
    if not 0 < threshold <= 1000:
        raise ValueError("Threshold must be in (0, 1000].")
    if reference not in ("recorded", "average"):
        raise ValueError("Unsupported reference")
    if reference == "average" and len(recording.channels) < 2:
        raise ValueError("Average reference needs at least two contacts.")
    fs = recording.fs
    data = recording.data
    if reference == "average":
        data = data - data.mean(axis=0)
    hp = signal.butter(2, 1, btype="highpass", fs=fs, output="sos")
    traces = signal.sosfiltfilt(hp, data, axis=1)
    peaks = []
    for label, trace in zip(recording.channels, traces):
        x = _at_200(trace, fs)
        proposed = []
        for center, score in template_candidates(x, threshold):
            native = min(round(center * fs / 200), len(trace) - 1)
            fine = _refine(trace, native, fs)
            proposed.append(
                dict(
                    channel=label,
                    sample=fine,
                    coarse=native,
                    score=round(score, 5),
                    cnn=None,
                    keep=True,
                )
            )
        if cnn is not None and proposed:
            for row, p in zip(proposed, cnn(x, proposed, fs), strict=True):
                # Border proposals have no full spectrogram. Keep and flag for review.
                row.update(cnn=p, keep=p is None or p >= 0.5)
        peaks.extend(proposed)
    return traces, peaks


def imported(path, recording):
    """Preserve the incoming row order at ties. Never read arbitrary file references."""
    peaks = []
    seen = set()
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames not in (["channel", "sample"], ["channel", "sample", "stage"]):
            raise ValueError("Expected channel,sample and optionally stage")
        for i, row in enumerate(reader, 2):
            ch = row["channel"]
            stage = row.get("stage") or "unknown"
            if (
                None in row
                or ch not in recording.channels
                or not (row["sample"] or "").isascii()
                or not row["sample"].isdigit()
            ):
                raise ValueError(f"Bad channel or integer sample on line {i}")
            t = int(row["sample"]) - recording.offset
            if not 0 <= t < recording.data.shape[1] or (ch, t) in seen:
                raise ValueError(f"Out-of-range or duplicate peak on line {i}")
            if stage not in {"W", "N1", "N2", "N3", "REM", "unknown", "pre", "post", "ictal"}:
                raise ValueError(f"Unknown stage on line {i}")
            seen.add((ch, t))
            peak = dict(channel=ch, sample=t, coarse=t, score=None, cnn=None, keep=True)
            if "stage" in row:
                peak["stage"] = stage
            peaks.append(peak)
    return peaks


def group_events(peaks, fs, group_ms=30):
    """Bound the full span. A second peak on one contact opens a new event."""
    if not 0 <= group_ms <= 100:
        raise ValueError("Use a grouping span between 0 and 100 ms.")
    events = []
    for p in sorted((p for p in peaks if p["keep"]), key=lambda p: p["sample"]):
        t = p["sample"]
        if (
            not events
            or (t - events[-1][0]["sample"]) * 1000 > fs * group_ms
            or any(x["channel"] == p["channel"] for x in events[-1])
        ):
            events.append([])
        events[-1].append(p)
    return events
