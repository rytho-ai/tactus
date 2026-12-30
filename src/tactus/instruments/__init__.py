"""Instruments: familiar ways of making music as plain functions.

Use sampler, multisample or pads for recorded material and piano for modeled
keys and pedals. For a struck plate, start with modal and optionally replace
the mallet, plate or body with your own functions.

Events use absolute seconds: a note is (start_s, pitch, duration_s, velocity) with a
MIDI pitch number (fractions allowed) and velocity 0..1. A pad hit is
(start_s, pad, velocity).

Reads: multisample · pads · sampler · _piano · _modal
"""

from . import multisample, pads, sampler
from ._modal import body, mallet, modal, plate
from ._piano import piano

__all__ = ["body", "mallet", "modal", "multisample", "pads", "piano", "plate", "sampler"]
