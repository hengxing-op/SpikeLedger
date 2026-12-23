#!/usr/bin/env python3
"""Strict role-before-name identity helpers for direct EDF SEEG readers.

Supply raw signal-header labels in recording order. Missing cardiac markers
and ambiguous depth contacts stop the import before waveform access.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Mapping, Sequence

from .aied_channel_canonicalization import canonicalize_channel_label

EKG_CANDIDATES = ("EKG", "ECG", "ECGL", "ECGR", "HEART")


class ChannelRoleIdentityError(ValueError):
    """A raw EDF roster cannot establish a unique pre-EKG SEEG identity."""


@dataclass(frozen=True)
class PreEkgChannelRoster:
    """Immutable role-constrained view of a raw EDF signal-header roster."""

    raw_labels: tuple[str, ...]
    boundary_raw_index_0based: int
    boundary_marker_kind: str
    boundary_raw_label: str
    canonical_to_raw_indices: Mapping[str, tuple[int, ...]]

    def raw_indices(self, canonical_label: object) -> tuple[int, ...]:
        canonical = canonicalize_channel_label(canonical_label)
        return tuple(self.canonical_to_raw_indices.get(canonical, ()))

    def unique_raw_index(self, canonical_label: object) -> int:
        canonical = canonicalize_channel_label(canonical_label)
        indices = self.raw_indices(canonical)
        if not indices:
            raise ChannelRoleIdentityError(f"pre_ekg_contact_missing:{canonical or 'EMPTY'}")
        if len(indices) != 1:
            raise ChannelRoleIdentityError(f"pre_ekg_contact_not_unique:{canonical}:{len(indices)}")
        return int(indices[0])


def _clean_raw_label(value: object) -> str:
    return str("" if value is None else value).replace("\x00", "").strip()


def locate_required_pre_ekg_boundary(
    raw_labels: Sequence[object],
) -> tuple[int, str, str]:
    """Check marker names in priority order, then take the first matching label."""

    labels = tuple(_clean_raw_label(value) for value in raw_labels)
    for candidate in EKG_CANDIDATES:
        for index, label in enumerate(labels):
            if candidate in label.upper():
                return int(index), candidate, label
    raise ChannelRoleIdentityError("pre_ekg_boundary_not_found")


def build_pre_ekg_channel_roster(
    raw_labels: Sequence[object],
) -> PreEkgChannelRoster:
    """Resolve channel role before canonicalizing contact names."""

    labels = tuple(_clean_raw_label(value) for value in raw_labels)
    cutoff, marker_kind, marker_label = locate_required_pre_ekg_boundary(labels)
    mapping: dict[str, list[int]] = defaultdict(list)
    for raw_index, raw_label in enumerate(labels[:cutoff]):
        canonical = canonicalize_channel_label(raw_label)
        if canonical:
            mapping[canonical].append(raw_index)
    frozen_mapping = {canonical: tuple(indices) for canonical, indices in mapping.items()}
    return PreEkgChannelRoster(
        raw_labels=labels,
        boundary_raw_index_0based=cutoff,
        boundary_marker_kind=marker_kind,
        boundary_raw_label=marker_label,
        canonical_to_raw_indices=frozen_mapping,
    )
