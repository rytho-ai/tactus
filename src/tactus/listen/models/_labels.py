"""AudioSet label table: display name ↔ MID for classifier results.

``audioset_labels.csv`` is the 527-class ``class_labels_indices.csv`` distributed
byte-identically by the PANNs and EfficientAT repositories (SHA-256 below). AST names
its own columns; this table supplies their AudioSet MIDs. The ontology itself is
Google's AudioSet (CC BY 4.0).

Reads: importlib.resources · audioset_labels.csv
"""

from __future__ import annotations

import csv
import hashlib
import io
from functools import cache
from importlib.resources import files

AUDIOSET_LABELS_SHA256 = "cdd1049833c4b86127c2773ac0d14a2754b6a6d0d1798002ed5c66e699708429"


@cache
def audioset_labels() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return (display names, MIDs) in the packaged CSV's row order."""
    data = files(__package__).joinpath("audioset_labels.csv").read_bytes()
    if hashlib.sha256(data).hexdigest() != AUDIOSET_LABELS_SHA256:
        raise ValueError("packaged AudioSet label table differs from the pinned file")
    rows = list(csv.DictReader(io.StringIO(data.decode())))
    names = tuple(r["display_name"] for r in rows)
    mids = tuple(r["mid"] for r in rows)
    if len(rows) != 527 or len(set(names)) != 527 or len(set(mids)) != 527:
        raise ValueError("AudioSet label table must hold 527 unique names and MIDs")
    return names, mids


def mids_for_names(names) -> list[str]:
    """Map display names to MIDs; every name must exist exactly once."""
    table = dict(zip(*audioset_labels()))
    missing = [n for n in names if n not in table]
    if missing:
        raise ValueError(f"labels absent from the AudioSet table: {missing[:5]}")
    return [table[n] for n in names]


def names_for_mids(mids) -> list[str]:
    """Map MIDs to display names; every MID must exist in the AudioSet table."""
    names, table_mids = audioset_labels()
    table = dict(zip(table_mids, names))
    missing = [m for m in mids if m not in table]
    if missing:
        raise ValueError(f"MIDs absent from the AudioSet table: {missing[:5]}")
    return [table[m] for m in mids]
