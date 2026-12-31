"""Section transitions and scenes on a synthesized four-bar loop, no external material.

Two kinds of edit, both applied to finished audio. A *move* replaces only the short window
before a downbeat and is punched in with `timing.punch`, so the timeline never shifts: a
stutter that opens a filter, a reversed look at the coming downbeat, a turntable brake and a
crushed grain. A *scene* colours a span: radio band-limiting that opens at a downbeat, a washy
chorus and room, a dub echo throw and a wow that deepens. Every window, curve and amount
below is this example's choice. Run it alone with `uv run python skills/examples/transitions.py
[out.wav]`, or as a work with `tactus run transitions.py --out runs/transitions`.

Reads: numpy · pedalboard · tactus.process/fx/synth/timing · tactus.instruments
"""

import sys

import numpy as np
import pedalboard as pb

from tactus import plugin, process, synth, timing
from tactus.instruments import pads, sampler
from tactus.timing import steps

SR = 48000
BPM = 100
BEAT = 60 / BPM
BAR = 4 * BEAT
BARS = 4
FRAMES = timing.frame_of(BARS * BAR, SR)


def at(bar):
    """Frame of a (fractional) bar line, counting bars from 0."""
    return timing.frame_of(bar * BAR, SR)


def loop():
    """Four bars of drums, a saw bass and an eighth-note arp."""
    t = np.arange(SR // 3) / SR
    kick = np.sin(2 * np.pi * (45 * t + 1.8 * (1 - np.exp(-t / 0.03)))) * np.exp(-t / 0.1)
    snare = synth.noise(len(t), seed=3) * np.exp(-t / 0.06) + 0.4 * np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.05)
    hat = process.svf(synth.noise(len(t), seed=5), SR, mode="highpass", cutoff_hz=7000) * np.exp(-t / 0.03)
    hits = steps.hits("x..x ..x. x... x.x.", "k", bpm=BPM, repeats=BARS, level=0.9)
    hits += steps.hits(".... x... .... x...", "s", bpm=BPM, repeats=BARS)
    hits += steps.hits("x.xx x.xx x.xx x.xx", "h", bpm=BPM, repeats=BARS, level=0.4)
    drums = pads.play(hits, {"k": kick, "s": snare * 0.7, "h": hat * 0.5}, SR, frames=FRAMES)

    tone = process.svf(synth.saw(55.0, SR, frames=SR), SR, mode="lowpass", cutoff_hz=900)
    bass_notes = steps.notes("x.x. x..x x.x. ..x.", [33, 33, 36, 31], bpm=BPM, repeats=BARS, gate=0.8)
    bass = sampler.play(tone, SR, bass_notes, frames=FRAMES, root=33, release_s=0.05)

    bright = process.svf(synth.saw(220.0, SR, frames=SR), SR, mode="lowpass", cutoff_hz=2500)
    arp_notes = steps.notes("xxxx xxxx xxxx xxxx", [57, 60, 64, 67, 64, 60, 72, 67], bpm=BPM, repeats=BARS, gate=0.4)
    arp = sampler.play(bright, SR, arp_notes, frames=FRAMES, root=57, release_s=0.04)
    return 0.8 * drums + 0.6 * bass + 0.18 * arp


# -- moves: the window before a downbeat, punched in -----------------------------------------


def stutter(audio, downbeat, beats=1.0):
    """Retrigger the window's first 16th like a looper while a low-pass opens."""
    a, b = downbeat - timing.frame_of(beats * BEAT, SR), downbeat
    piece = process.fade(audio[a : a + timing.frame_of(BEAT / 4, SR)], SR, in_s=0.004, out_s=0.004)
    sweep = 500.0 * (16000.0 / 500.0) ** np.linspace(0.0, 1.0, b - a)
    return timing.punch(audio, process.svf(np.resize(piece, b - a), SR, mode="lowpass", cutoff_hz=sweep), a, b, SR)


def reverse(audio, downbeat, beats=1.0):
    """Play the coming downbeat backwards, swelling into the real one."""
    a, b = downbeat - timing.frame_of(beats * BEAT, SR), downbeat
    swell = np.linspace(0.0, 1.0, b - a) ** 2
    return timing.punch(audio, audio[b : b + b - a][::-1] * swell, a, b, SR)


def brake(audio, downbeat, beats=2.0):
    """A turntable stopping: speed falls to zero and the sound ends silent."""
    a, b = downbeat - timing.frame_of(beats * BEAT, SR), downbeat
    u = np.arange(b - a) / (b - a)
    slowed = process.varispeed(audio[a:b], SR, 1.0 - u) * np.sqrt(1.0 - u)
    return timing.punch(audio, slowed, a, b, SR, fade_out=False)


def crush(audio, downbeat, beats=2.0):
    """An old-sampler grain (11 kHz, 8 bits) over the window."""
    a, b = downbeat - timing.frame_of(beats * BEAT, SR), downbeat
    return timing.punch(audio, process.crush(audio[a:b], SR, rate=11025.0, bits=8, mix=0.85), a, b, SR)


# -- scenes: spans of the loop ----------------------------------------------------------------


def span(start_bar, end_bar, ramp_beats=1.0):
    """A (FRAMES,) mask: 1 between the bars, with linear ramps at both ends."""
    mask = np.zeros(FRAMES)
    a, b, ramp = at(start_bar), at(end_bar), timing.frame_of(ramp_beats * BEAT, SR)
    mask[a:b] = 1.0
    mask[a : a + ramp] = np.linspace(0.0, 1.0, ramp)
    mask[b - ramp : b] = np.linspace(1.0, 0.0, ramp)
    return mask


def radio(audio, until_bar):
    """Small-speaker band limit (400 Hz - 3 kHz, a little driven) that opens in 20 ms at the downbeat."""
    t = np.clip((np.arange(len(audio)) - at(until_bar)) / timing.frame_of(0.02, SR), 0.0, 1.0)
    band = process.svf(audio, SR, mode="highpass", cutoff_hz=400.0 * (20.0 / 400.0) ** t)
    band = process.svf(band, SR, mode="lowpass", cutoff_hz=3000.0 * (19000.0 / 3000.0) ** t)
    return (1 - t) * process.saturate(band, SR, drive_db=6.0, mix=0.5) + t * audio


def washy(audio, start_bar, end_bar):
    """A deep chorus into a big room, faded in and out over the span."""
    wet = plugin.process(
        pb.Pedalboard([
            pb.Chorus(rate_hz=0.35, depth=0.6, centre_delay_ms=12.0, feedback=0.15, mix=0.6),
            pb.Reverb(room_size=0.88, damping=0.4, wet_level=0.4, dry_level=0.75),
        ]),
        audio, SR)
    mask = span(start_bar, end_bar)
    return audio * (1 - mask) + wet * mask


def throw(audio, start_bar, end_bar):
    """Send a window into a dark, repeating echo (dub style) and add it back."""
    send = audio * span(start_bar, end_bar, ramp_beats=0.1)
    echo = process.delay(send, SR, delay_seconds=0.75 * BEAT, feedback=0.55)[: len(audio)]
    echo = process.svf(process.svf(echo, SR, mode="highpass", cutoff_hz=400.0), SR, mode="lowpass", cutoff_hz=2200.0)
    return audio + 0.6 * echo


def wow(audio, start_bar, end_bar, rate_hz=0.6, base_ms=3.0, from_ms=0.2, to_ms=2.5):
    """Tape wow whose depth grows from `from_ms` to `to_ms` across the span, via a per-frame delay curve."""
    depth = np.interp(np.arange(len(audio)), [at(start_bar), at(end_bar)], [from_ms, to_ms])
    phase = np.cumsum(np.full(len(audio), 2 * np.pi * rate_hz / SR))
    curve = (base_ms + depth * np.sin(phase)) * 1e-3
    return process.delay(audio, SR, delay_seconds=curve, feedback=0.0)[: len(audio)]


def render():
    mix = wow(loop(), 2, 4)
    mix = throw(washy(radio(mix, until_bar=1), 2, 3), 1.25, 1.5)
    for move, downbeat in ((stutter, 1), (reverse, 2), (brake, 3), (crush, BARS)):  # the last one ends the loop
        mix = move(mix, at(downbeat))
    mix *= 0.9 / max(1.0, np.abs(mix).max())
    return {"sample_rate": SR, "outputs": {"mix": mix}}


if __name__ == "__main__":
    import soundfile

    mix = render()["outputs"]["mix"]
    print(f"{len(mix) / SR:.2f} s, peak {np.abs(mix).max():.3f}, finite {bool(np.isfinite(mix).all())}")
    if len(sys.argv) > 1:
        soundfile.write(sys.argv[1], mix, SR, subtype="FLOAT")
