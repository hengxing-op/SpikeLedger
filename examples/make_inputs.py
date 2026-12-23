"""Write a deterministic SEEG-only CSV and a few hand-specified example peaks."""

import argparse
from pathlib import Path

import numpy as np

from spikeledger.packets import fresh
from spikeledger.recording import demo_recording


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="New directory")
    dest = parser.parse_args().out
    rec = demo_recording()
    with fresh(dest) as root:
        np.savetxt(
            root / "traces.csv",
            rec.data.T,
            fmt="%.4f",
            header=",".join(rec.channels),
            delimiter=",",
            comments="",
        )
        # Illustrative estimates, independent of the automatic template detector.
        (root / "peaks.csv").write_text(
            "channel,sample\nA1,1690\nA2,1700\nA3,1709\nA4,1716\nA1,4190\nA2,4200\n",
            encoding="utf8",
        )
    print(f"Created synthetic traces.csv (1000 Hz) and peaks.csv in {dest}")


if __name__ == "__main__":
    main()
