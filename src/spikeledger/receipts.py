"""Strict, lossless review receipts. Never infer packet identity from a filename."""

import csv
import json
import re
from pathlib import Path

from .packets import SCHEMA, fingerprint, fresh, review_metadata, write_csv
from .recording import contacts, digest

FIELDS = ["schema", "packet", "event_id", "status", "edits", "sequence", "samples"]
STATUSES = {"pending", "accepted", "uncertain", "rejected"}


def _changes(text, allowed, event):
    changes = {}
    for pair in text.split("|") if text else []:
        channel, sep, value = pair.partition(":")
        if not sep or channel not in allowed or channel in changes:
            raise ValueError("Invalid or repeated contact edit")
        if value == "x":
            if channel not in dict(event["points"]):
                raise ValueError("Cannot suppress a missing suggestion")
            value = None
        elif (
            re.fullmatch(r"0|[1-9][0-9]{0,14}", value)
            and event["start"] <= int(value) < event["end"]
        ):
            value = int(value)
        else:
            raise ValueError("Edit outside the waveform")
        changes[channel] = value
    return changes


def resolve(meta, event, status, edits):
    if status not in STATUSES:
        raise ValueError("Unknown review decision")
    cfg = meta["settings"]
    scope = cfg["targets"] or cfg["channels"]
    suggested = dict(event["points"])
    changes = _changes(edits, scope, event)
    # Stable sorting preserves literal input order at ties, including A1 > A3 > A2.
    combined = {**suggested, **changes}
    points = [(c, t) for c, t in combined.items() if c in scope and t is not None]
    ordered = sorted(points, key=lambda point: point[1]) if status == "accepted" else []
    if status == "accepted" and not ordered:
        raise ValueError("An accepted event must have a peak in scope")
    return changes, ordered


def _check_receipt(rows, packet):
    meta = packet["meta"]
    if len(rows) != len(meta["events"]):
        raise ValueError("Receipt row count mismatch")
    for row, event in zip(rows, meta["events"]):
        if (
            None in row
            or None in row.values()
            or (row["schema"], row["packet"], row["event_id"])
            != (SCHEMA, packet["packet"], event["id"])
        ):
            raise ValueError("Wrong packet, event identity or order")
        _, ordered = resolve(meta, event, row["status"], row["edits"])
        if row["sequence"] != ">".join(c for c, t in ordered) or row["samples"] != "|".join(
            str(t) for c, t in ordered
        ):
            raise ValueError("Receipt disagrees with the supplied edits")


def _load(root):
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf8"))
    if manifest["schema"] != SCHEMA:
        raise ValueError("Unsupported schema")
    if (
        digest(root / "source-map.json") != manifest["map_sha256"]
        or digest(root / "candidates.csv") != manifest["candidate_sha256"]
    ):
        raise ValueError("Local input index changed")
    mapping = json.loads((root / "source-map.json").read_text(encoding="utf8"))
    cfg = manifest["settings"]
    contacts(cfg["channels"])
    if cfg["targets"]:
        contacts(cfg["targets"])
    rid = fingerprint([mapping["source_sha256"], cfg["fs"], cfg["channels"], cfg["reference"]])
    if rid != manifest["recording_id"] or rid != mapping["recording_id"]:
        raise ValueError("Recording identity mismatch")
    seen = set()
    packets = {}
    for i, pack in enumerate(manifest["packets"], 1):
        page = root / f"review-{i:03d}.html"
        if page.name != pack["page"] or digest(page) != pack["html_sha256"]:
            raise ValueError("Review page missing, changed or swapped")
        html = page.read_text(encoding="utf8")
        raw = html.split('<script id="packet" type="application/json">', 1)[1].split(
            "</script>", 1
        )[0]
        import hashlib

        if (
            hashlib.sha256(raw.encode()).hexdigest() != pack["packet"]
            or json.loads(raw)["meta"] != pack["meta"]
            or pack["packet"] in packets
        ):
            raise ValueError("Packet fingerprint or metadata mismatch")
        meta = pack["meta"]
        demo = mapping.get("role") == "synthetic"
        if cfg["version"] in {"0.1.0rc1", "0.1.0rc2"}:
            expected = dict(
                schema=SCHEMA, settings=cfg, recording=rid, demo=demo, events=meta["events"]
            )
        else:
            expected = review_metadata(cfg, rid, demo, meta["events"])
        if meta != expected:
            raise ValueError("Review protocol mismatch")
        for event in meta["events"]:
            if event["id"] != fingerprint([rid, event["points"]])[:32] or event["id"] in seen:
                raise ValueError("Duplicate or inconsistent event")
            seen.add(event["id"])
        packets[pack["packet"]] = pack
    if len(seen) != manifest["events"]:
        raise ValueError("Incomplete event index")
    return manifest, packets


def _optional_labels(root):
    """Recover labels only from the verified local table, including older runs."""
    with (root / "candidates.csv").open(encoding="utf8", newline="") as src:
        reader = csv.DictReader(src)
        if "stage" not in reader.fieldnames:
            return None
        labels = {}
        for row in reader:
            if row["event_id"]:
                labels.setdefault(row["event_id"], set()).add(row["stage"] or "unknown")
    return {k: next(iter(v)) if len(v) == 1 else "mixed" for k, v in labels.items()}


def merge(directory, receipts, out, *, partial=False):
    manifest, packets = _load(Path(directory))
    labels = _optional_labels(Path(directory))
    accepted = {}
    for receipt in receipts:
        with open(receipt, encoding="utf-8-sig", newline="") as src:
            reader = csv.DictReader(src, strict=True)
            if reader.fieldnames != FIELDS:
                raise ValueError("Unexpected receipt columns")
            rows = list(reader)
        if not rows or rows[0]["packet"] not in packets:
            raise ValueError("Empty or foreign receipt")
        key = rows[0]["packet"]
        if key in accepted:
            raise ValueError("Two versions for one packet. Choose a single receipt.")
        _check_receipt(rows, packets[key])
        accepted[key] = rows
    summary = []
    audit = []
    confirmed = []
    cfg = manifest["settings"]
    for pid, packet in packets.items():
        meta = packet["meta"]
        for i, e in enumerate(meta["events"]):
            row = accepted[pid][i] if pid in accepted else {"status": "pending", "edits": ""}
            status = row["status"]
            if status == "pending" and not partial:
                raise ValueError("Incomplete review. Use --partial to retain pending events.")
            changes, final = resolve(meta, e, status, row["edits"])
            base = dict(
                recording=manifest["recording_id"],
                packet=pid,
                event_id=e["id"],
                reference=cfg["reference"],
                fs=cfg["fs"],
                status=status,
                scope="|".join(cfg["targets"]) or "all",
            )
            summary.append(
                dict(
                    **base,
                    anchor=e["anchor"],
                    **({"stage": labels[e["id"]]} if labels is not None else {}),
                    edits=row["edits"],
                    sequence=">".join(c for c, t in final),
                    samples="|".join(str(t) for c, t in final),
                )
            )
            original = dict(e["points"])
            for ch in dict.fromkeys([*original, *changes, *cfg["targets"]]):
                source = "unreviewed"
                if not cfg["targets"] or ch in cfg["targets"]:
                    if status == "accepted":
                        if ch in changes:
                            source = "removed" if changes[ch] is None else "manual"
                        else:
                            source = "accepted_original" if ch in original else "no_peak"
                    else:
                        source = status
                audit.append(
                    dict(
                        **base,
                        channel=ch,
                        original=original.get(ch),
                        edited=changes.get(ch),
                        final=dict(final).get(ch),
                        source=source,
                    )
                )
            for order, (ch, t) in enumerate(final, 1):
                confirmed.append(
                    dict(
                        **base,
                        order=order,
                        channel=ch,
                        sample=t,
                        seconds=round(t / cfg["fs"], 9),
                        source="manual" if ch in changes else "accepted_original",
                    )
                )
    keys = ["recording", "packet", "event_id", "reference", "fs", "status", "scope"]
    extra = ["stage"] if labels is not None else []
    with fresh(out) as root:
        write_csv(
            root / "events.csv", [*keys, "anchor", *extra, "edits", "sequence", "samples"], summary
        )
        write_csv(
            root / "audit.csv", [*keys, "channel", "original", "edited", "final", "source"], audit
        )
        write_csv(
            root / "confirmed.csv",
            [*keys, "order", "channel", "sample", "seconds", "source"],
            confirmed,
        )
    return len(summary), len(confirmed)
