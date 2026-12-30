"""Prepare a listening passage in memory using the published WAV encoding."""

from pathlib import Path

import numpy as np
import soundfile as sf

from .. import render_store
from .._excerpt import frame_bounds, resolve_range
from ..store import encode_pcm24


def _bounds(seconds: list[float | None], rate: int, length: int) -> tuple[int, int]:
    start, end = frame_bounds(seconds, rate)
    stop = length if end is None else min(end, length)
    if start >= stop:
        raise ValueError("range selects no audio frames")
    return start, stop


def audition(
    source: str | Path | np.ndarray,
    sample_rate: int | None = None,
    *,
    range: list[float | None] | None = None,
    output: str | None = None,
) -> bytes:
    """Return a standalone PCM24 WAV in memory, without playback or model delivery.

    Pass a sound file, a run or excerpt directory with one named output, or a
    frames-first mono or stereo array with its sample_rate in Hz. A directory
    read verifies all published audio on every call, without re-rendering.

    Optional range=[start, end] uses seconds, rounded to the nearest frame
    (half ties later). The end is exclusive and capped at the source length.
    Use None for the end to hear the rest. Empty selections raise ValueError.
    Preserves rate, channels and gain subject to PCM24 quantization and
    full-scale clipping. Even a whole file is re-encoded.
    """
    seconds = resolve_range(range) if range is not None else [0.0, None]
    path = None if isinstance(source, np.ndarray) else Path(source)
    is_run = path is not None and path.is_dir()
    if output is not None and not is_run:
        raise ValueError("output is only valid for a run or excerpt directory")
    if path is not None and sample_rate is not None:
        raise ValueError("sample_rate is read from the source path, supply it only for arrays")

    if isinstance(source, np.ndarray):
        if (
            isinstance(sample_rate, bool)
            or not isinstance(sample_rate, (int, np.integer))
            or sample_rate < 1
        ):
            raise ValueError("array sample_rate must be a positive integer in Hz")
        if source.ndim not in (1, 2) or source.dtype.kind not in "fiu":
            raise ValueError("audio must be a real mono or stereo array")
        rate = int(sample_rate)
        audio = source
    elif is_run:
        if not isinstance(output, str) or not output:
            raise ValueError("specify output for a run or excerpt directory")
        published = render_store.read_published(path)
        if output not in published.outputs:
            raise ValueError(f"unknown output {output!r}, choose from {list(published.outputs)}")
        rate = published.sample_rate
        audio = published.outputs[output]
    else:
        with sf.SoundFile(path) as stream:
            rate = stream.samplerate
            start, stop = _bounds(seconds, rate, len(stream))
            stream.seek(start)
            return encode_pcm24(stream.read(stop - start), rate)[0]

    start, stop = _bounds(seconds, rate, len(audio))
    return encode_pcm24(audio[start:stop], rate)[0]
