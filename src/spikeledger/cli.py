"""Command line front end. Reading data is always an explicit local action."""

import argparse
import csv
import sys
from pathlib import Path

from . import __version__
from .packets import build
from .receipts import merge
from .recording import demo_recording, load_recording


def parser():
    p = argparse.ArgumentParser(
        prog="spikeledger", description="Local SEEG candidate detection and offline peak review"
    )
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("gui", help="Start the desktop file picker")
    for task, title in [
        ("demo", "Generate synthetic review pages"),
        ("detect", "Create review pages from one continuous recording"),
    ]:
        d = sub.add_parser(task, help=title)
        d.add_argument("-o", "--out", required=True, type=Path, help="New directory")
        d.add_argument("--batch-size", type=int, default=80, help="Maximum events per page")
        d.add_argument("--targets", help="Comma-separated contacts in review scope")
        if task == "detect":
            d.add_argument("source", type=Path)
            d.add_argument("--fs", type=int, help="CSV only, integer Hz")
            d.add_argument("--start", type=int, default=0, help="First source sample (zero-based)")
            d.add_argument("--stop", type=int, help="Exclusive source sample limit")
            d.add_argument("--channels", help="Comma-separated depth contacts, required for EDF")
            d.add_argument(
                "--peaks", type=Path, help="Import native-sample candidates instead of detecting"
            )
            d.add_argument(
                "--threshold", type=float, default=8, help="Template threshold (default 8)"
            )
            d.add_argument("--reference", choices=["recorded", "average"], default="recorded")
            d.add_argument(
                "--group-ms",
                type=float,
                default=30,
                help="Maximum span from first peak (default 30)",
            )
            d.add_argument("--cnn", type=Path, help="Path to the original, pinned AiED file")
    m = sub.add_parser("merge", help="Check receipts and export adjudicated peak tables")
    m.add_argument("run", type=Path, help="Directory with manifest and pages")
    m.add_argument("receipts", type=Path, nargs="+", help="One CSV per packet")
    m.add_argument("-o", "--out", required=True, type=Path)
    m.add_argument(
        "--partial", action="store_true", help="Explicitly retain all missing decisions as pending"
    )
    return p


def names(raw):
    return raw.split(",") if raw else None


def execute(options):
    return run_with_messages(options)[0]


def _count(n, noun):
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def run_with_messages(options):
    """Run once and provide the same counts for both desktop languages."""
    if options.action == "merge":
        n, k = merge(options.run, options.receipts, options.out, partial=options.partial)
        return (
            f"{_count(n, 'event')} · {_count(k, 'confirmed peak')}",
            f"{n} 个事件 · {k} 个已确认峰",
        )
    common = dict(batch_size=options.batch_size, targets=names(options.targets))
    if options.action == "demo":
        meta = build(demo_recording(), options.out, **common)
    else:
        recording = load_recording(
            options.source,
            options.fs,
            names(options.channels),
            start=options.start,
            stop=options.stop,
        )
        meta = build(
            recording,
            options.out,
            peaks=options.peaks,
            model=options.cnn,
            reference=options.reference,
            threshold=options.threshold,
            group_ms=options.group_ms,
            **common,
        )
    proposals, events, pages = meta["candidates"], meta["events"], len(meta["packets"])
    return (
        f"{_count(proposals, 'proposal')} · {_count(events, 'review event')} · "
        f"{_count(pages, 'HTML page')}",
        f"{proposals} 个候选峰 · {events} 个待复核事件 · {pages} 个网页",
    )


def main(argv=None):
    opts = parser().parse_args(argv)
    try:
        if opts.action == "gui":
            from .desktop import launch

            launch()
        else:
            print(execute(opts))
            print(f"Output: {opts.out.resolve()}")
    except (OSError, ValueError, ImportError, RuntimeError, KeyError, IndexError, csv.Error) as err:
        print(f"SpikeLedger: {err}", file=sys.stderr)
        return 1
    return 0
