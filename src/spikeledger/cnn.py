"""Optional CPU scoring for the pinned AiED artifact. No network requests."""

import io
import pickletools
import re
from hashlib import sha256
from pathlib import Path

import numpy as np
from scipy import signal

OFFICIAL_SHA256 = "b60dd6555a756f72e9a83e7e05ae76dd935a7997f1bbcc425ba2340bbff6419c"
SIZE = 44803244


def _file(path):
    f = Path(path)
    if f.stat().st_size != SIZE:
        raise ValueError("AiED model size mismatch")
    data = f.read_bytes()
    if sha256(data).hexdigest() != OFFICIAL_SHA256:
        raise ValueError("Unknown checkpoint. Expected the pinned AiED SHA-256.")
    return data


def _legacy_headers(data, classes):
    """Translate the original nine legacy module records in memory.

    Keep the class globals and their memo indices. Discard embedded source text
    and legacy module persistent IDs. Tensor storage records are left intact.
    This layout applies ONLY to the pinned upstream file.
    """
    if sha256(data).hexdigest() != OFFICIAL_SHA256:
        raise ValueError("Only the original AiED checkpoint is supported")
    allowed = {c.__module__ + " " + c.__name__ for c in classes}
    known = allowed | {
        "collections OrderedDict",
        "torch FloatStorage",
        "torch LongStorage",
        "torch._utils _rebuild_parameter",
        "torch._utils _rebuild_tensor_v2",
    }
    stream = io.BytesIO(data)
    chunks = []
    offset = 0
    for _ in range(4):
        ops = list(pickletools.genops(stream))
        if any(op.name == "GLOBAL" and arg not in known for op, arg, _ in ops):
            raise ValueError("Unexpected model structure")
    for j, (op, val, pos) in enumerate(ops):
        if op.name != "GLOBAL" or val not in allowed:
            continue
        start = j - (2 if ops[j - 1][0].name == "BINGET" else 3)
        stop = next(u for u in range(j + 1, j + 12) if ops[u][0].name == "BINPERSID")
        if ops[start][0].name != "MARK" or ops[stop - 2][0].name != "TUPLE":
            raise ValueError("Unexpected legacy record")
        chunks.append(
            data[offset : ops[start][2]]
            + data[pos : ops[j + 2][2]]
            + data[ops[stop - 1][2] : ops[stop][2]]
        )
        offset = ops[stop + 1][2]
    if len(chunks) != len(allowed):
        raise ValueError("Incomplete legacy model")
    return b"".join(chunks) + data[offset:]


def _models(path):
    data = _file(path)
    import torch
    from torch import nn
    from torchvision.models.resnet import BasicBlock, ResNet, resnet18

    version = re.match(r"^(\d+)\.(\d+)\.(\d+)", torch.__version__)
    if not version or tuple(map(int, version.groups())) < (2, 7, 1):
        raise ValueError("Install the cnn extra with PyTorch >= 2.7.1")
    allow = [
        ResNet,
        BasicBlock,
        nn.Sequential,
        nn.Conv2d,
        nn.Linear,
        nn.ReLU,
        nn.MaxPool2d,
        nn.BatchNorm2d,
        nn.AdaptiveAvgPool2d,
    ]
    stream = io.BytesIO(_legacy_headers(data, allow))
    with torch.serialization.safe_globals(allow):
        legacy = torch.load(stream, map_location="cpu", weights_only=True)
    model = resnet18(weights=None, num_classes=2)
    model.load_state_dict(legacy.state_dict(), strict=True)
    return legacy.eval(), model.eval()


def _image(clip):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from PIL import Image

    fig = Figure(figsize=(3, 3), dpi=300)
    canvas = FigureCanvasAgg(fig)
    ax = fig.subplots()
    ax.specgram(clip, NFFT=51, Fs=200, noverlap=25, detrend="linear", cmap="YlOrRd")
    ax.set_axis_off()
    ax.set(xlim=(0, 2), ylim=(0, 100))
    canvas.draw()
    image = Image.fromarray(np.asarray(canvas.buffer_rgba())[:, :, :3].copy())
    fig.clear()
    return image


def scorer(path):
    """Return class-0 probabilities. Score border windows as unavailable."""
    model = _models(path)[1]
    import torch
    from torchvision import transforms

    transform = transforms.Compose(
        [
            transforms.Resize(224),
            transforms.Pad(1),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ]
    )

    def score(x, rows, rate):
        x = signal.filtfilt(*signal.iirnotch(50, 30, fs=200), x)
        result = [None] * len(rows)
        for first in range(0, len(rows), 16):
            indexes = []
            batch = []
            for i, row in enumerate(rows[first : first + 16], first):
                center = round(row["coarse"] * 200 / rate) - 12
                if 200 <= center <= len(x) - 200:
                    batch.append(transform(_image(x[center - 200 : center + 200])))
                    indexes.append(i)
            if batch:
                with torch.inference_mode():
                    p = model(torch.stack(batch)).softmax(dim=1)[:, 0].tolist()
                for i, v in zip(indexes, p):
                    if not np.isfinite(v):
                        raise ValueError("Nonfinite CNN output")
                    result[i] = v
        return result

    return score
