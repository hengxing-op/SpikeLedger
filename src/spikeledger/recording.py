"""Read one continuous recording. One integer time base per recording."""

import csv
import hashlib
import re
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

import numpy as np

from .aied_channel_canonicalization import canonicalize_channel_label
from .aied_edf_channel_role_identity import build_pre_ekg_channel_roster


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as src:
        for block in iter(lambda: src.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def contacts(names):
    ids = [s.strip().upper() for s in names]
    if not ids or any(not re.fullmatch(r"[A-Z]{1,6}[0-9]{1,4}", n) for n in ids):
        raise ValueError("Use contact IDs such as A1,A2,B1 without names or metadata.")
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate contact ID")
    return ids


@dataclass
class Recording:
    data: np.ndarray
    fs: int
    channels: list[str]
    source: str
    mapping: dict
    offset: int = 0

    def __post_init__(self):
        self.channels = contacts(self.channels)
        if self.fs is None or not 200 <= self.fs <= 20000 or self.fs != int(self.fs):
            raise ValueError("Provide an integer sample rate between 200 and 20000 Hz.")
        self.fs = int(self.fs)
        self.data = np.asarray(self.data, dtype=np.float64)
        if self.data.ndim != 2 or len(self.channels) != len(self.data):
            raise ValueError("Expected a channel by sample matrix.")
        if self.data.shape[1] < self.fs * 2 or not np.isfinite(self.data).all():
            raise ValueError("Use at least two continuous seconds of finite signals.")


def _read_edf(path, channels, start, stop):
    from pyedflib import EdfReader

    if not channels:
        raise ValueError("EDF requires a verified list of depth contacts with --channels.")
    names = contacts(channels)
    with path.open("rb") as stream:
        header = stream.read(256)
        if header[192:236].startswith(b"EDF+D"):
            raise ValueError("Discontinuous EDF+D is unsupported. Split into continuous runs.")
    with EdfReader(str(path)) as reader:
        labels = reader.getSignalLabels()
        roster = build_pre_ekg_channel_roster(labels)
        if any(canonicalize_channel_label(n) != n for n in names):
            raise ValueError(
                "Use canonical EDF contact IDs without extra prefixes or zero padding."
            )
        ids = [roster.unique_raw_index(n) for n in names]
        if len(set(ids)) != len(ids):
            raise ValueError("Repeated raw channel index")
        for index in ids:
            raw = labels[index].upper()
            label = re.sub(r"[\s_:-]*REF(?:ERENCE)?(?:[\s_:-]*0+)?$", "", raw.strip())
            if len(re.findall(r"\d+", label)) != 1 or re.search(
                r"\b(?:EOG|EMG|ECG|EKG|RESP|TRIG|DC)\s*\d", label
            ):
                raise ValueError("Only verified monopolar depth contacts are supported.")
        rates = {reader.getSampleFrequency(i) for i in ids}
        lengths = {int(reader.getNSamples()[i]) for i in ids}
        if len(rates) != 1 or len(lengths) != 1:
            raise ValueError("Selected contacts require a shared sample rate and length.")
        scale = {"uv": 1, "mv": 1e3, "v": 1e6}
        units = [
            reader.getPhysicalDimension(i).lower().strip().replace("µ", "u").replace("μ", "u")
            for i in ids
        ]
        if any(u not in scale for u in units):
            raise ValueError("Unexpected or missing voltage unit")
        # Verify the complete crosswalk before reading the first waveform.
        private = dict(
            boundary_index=roster.boundary_raw_index_0based,
            boundary_marker=roster.boundary_marker_kind,
            boundary_label=roster.boundary_raw_label,
            role="intracranial_pre_cardiac",
            raw_indices=ids,
            labels=[labels[i] for i in ids],
            units=units,
        )
        length = lengths.pop()
        end = length if stop is None else stop
        if not start < end <= length:
            raise ValueError("Read window outside EDF")
        data = np.stack(
            [
                reader.readSignal(i, start=start, n=end - start) * scale[u]
                for i, u in zip(ids, units)
            ]
        )
        return data, rates.pop(), names, private


def _rows(stream):
    for i, row in enumerate(stream, 2):
        if not row.strip():
            raise ValueError(f"Blank signal row at line {i} would shift the sample clock")
        yield row


def load_recording(file, fs=None, channels=None, *, start=0, stop=None):
    if start < 0 or (stop is not None and stop <= start):
        raise ValueError("Use a nonnegative start and a larger exclusive stop.")
    path = Path(file)
    sha = digest(path)
    if path.suffix.lower() == ".edf":
        if fs is not None:
            raise ValueError("EDF supplies its own sampling rate. Omit --fs.")
        data, rate, names, private = _read_edf(path, channels, start, stop)
    elif path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as src:
            all_names = contacts(next(csv.reader(src), []))
            names = contacts(channels) if channels else all_names
            ids = [all_names.index(c) for c in names]
            x = np.loadtxt(islice(_rows(src), start, stop), delimiter=",", comments=None, ndmin=2)
            if stop is not None and len(x) != stop - start:
                raise ValueError("Read window outside CSV")
            if x.shape[1] != len(all_names):
                raise ValueError("CSV width differs from header")
            data, rate = x[:, ids].T, fs
            private = dict(role="user_verified_seeg_only", raw_indices=ids, labels=names)
    else:
        raise ValueError("Use a continuous .edf or a SEEG-only .csv")
    if digest(path) != sha:
        raise ValueError("Input changed during read.")
    return Recording(data, rate, names, sha, private, start)


def demo_recording(fs=1000):
    """Deterministic generated voltages with varied peak delays and background."""
    rng = np.random.default_rng(731)
    channels = ["A1", "A2", "A3", "A4", "B1", "B2"]
    t = np.arange(int(fs * 32)) / fs
    data = rng.normal(0, 3.5, (6, len(t)))
    for ch in range(6):
        for freq in [2.3, 4.7, 8, 12.5, 21, 32]:
            data[ch] += rng.uniform(1, 5) * np.sin(
                2 * np.pi * (freq + rng.uniform(-0.4, 0.4)) * t + rng.random() * 6
            )
    for i in range(12):
        when = 1.7 + 2.5 * i
        for ch, delay in enumerate([-0.010, 0, 0.009, 0.016, -0.004, 0.020]):
            if ch >= ([4, 2, 3, 6, 1, 3][i % 6]):
                continue
            amp = [92, 152, 125, 86, 78, 65][ch] * (1 - 0.033 * i) * (-1 if i % 4 == 3 else 1)
            x = t - when - delay - rng.uniform(-0.002, 0.002)
            data[ch] += amp * (
                -np.exp(-((x / 0.012) ** 2))
                + 0.29 * np.exp(-(((x - 0.033) / 0.023) ** 2))
                - 0.13 * np.exp(-(((x - 0.080) / 0.046) ** 2))
            )
    data = np.round(data, 4)
    return Recording(
        data,
        fs,
        channels,
        hashlib.sha256(data.astype("<f8").tobytes()).hexdigest(),
        dict(role="synthetic"),
    )
