"""Offline entry point for the Windows x64 portable build."""
import ctypes
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def check(work):
    """Exercise the desktop runtime without opening a window or reading user data."""
    import csv
    import tkinter as tk
    import pyedflib
    from spikeledger.cli import execute, parser
    from spikeledger.receipts import _load

    window = tk.Tk()
    window.withdraw()
    window.update_idletasks()
    window.destroy()
    _load(ROOT / "examples/demo")
    out = Path(work) / "probe"
    execute(parser().parse_args([
        "detect", str(ROOT / "examples/traces.csv"), "--fs", "1000",
        "--cnn", str(ROOT / "model/model_aied.pt"), "-o", str(out),
    ]))
    _load(out)
    with (out / "candidates.csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or not all(r["cnn"] and 0 <= float(r["cnn"]) <= 1 for r in rows):
        raise RuntimeError("No valid synthetic scores")


def main():
    # Use only the portable libraries and Windows. Do not read user Python config.
    os.environ["TCL_LIBRARY"] = str(HERE / "tcl/tcl8.6")
    os.environ["TK_LIBRARY"] = str(HERE / "tcl/tk8.6")
    os.environ.pop("TCLLIBPATH", None)
    os.environ.pop("MATPLOTLIBRC", None)
    os.environ.pop("BROWSER", None)
    os.environ["MPLBACKEND"] = "Agg"
    os.environ["PATH"] = os.pathsep.join(
        [str(HERE), str(Path(os.environ["SystemRoot"]) / "System32"), os.environ["SystemRoot"]]
    )
    os.environ["OMP_NUM_THREADS"] = str(min(4, os.cpu_count() or 1))
    if sys.stdout is None or sys.stderr is None:
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf8")

    with TemporaryDirectory(prefix="SpikeLedger-") as cache:
        os.environ["MPLCONFIGDIR"] = cache
        if sys.argv[1:] == ["--self-test"]:
            check(cache)
            return
        from spikeledger.desktop import launch

        launch(bundled_model=ROOT / "model/model_aied.pt", example_csv=ROOT / "examples/traces.csv")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        if sys.argv[1:] == ["--self-test"]:
            sys.exit(2)
        ctypes.windll.user32.MessageBoxW(
            None, f"Startup failed. Extract the full archive.\n\n{exc}", "SpikeLedger", 16
        )
        sys.exit(2)
