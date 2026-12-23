import os

import numpy as np
import pytest

from spikeledger.cnn import _file, _legacy_headers, _models, scorer


def test_unknown_file_is_refused_before_loading(tmp_path):
    p = tmp_path / "untrusted.pt"
    p.write_bytes(b"example")
    with pytest.raises(ValueError):
        _file(p)
    with pytest.raises(ValueError):
        _legacy_headers(b"example", [])


@pytest.mark.skipif(
    not os.environ.get("AIED_MODEL"), reason="Optional upstream checkpoint required"
)
def test_pinned_model():
    import torch

    torch.set_num_threads(1)
    path = os.environ["AIED_MODEL"]
    legacy, model = _models(path)
    x = torch.linspace(-1, 1, 3 * 226 * 226).reshape(1, 3, 226, 226)
    with torch.inference_mode():
        torch.testing.assert_close(legacy(x), model(x))
    rng = np.random.default_rng(5)
    signal = rng.normal(0, 1, 1200)
    result = scorer(path)(signal, [{"coarse": 30}, {"coarse": 500}], 200)
    assert result[0] is None and 0 <= result[1] <= 1
