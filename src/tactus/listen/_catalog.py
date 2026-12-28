"""Measurement categories used for CLI discovery."""

from . import join, level, mix, pitch, rhythm, spectral

CATEGORIES = {
    "level": level,
    "mix": mix,
    "spectral": spectral,
    "rhythm": rhythm,
    "join": join,
    "pitch": pitch,
}
