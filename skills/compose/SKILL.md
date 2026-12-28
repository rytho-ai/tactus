---
name: compose
description: Compose, organize, version, and revise songs, beats, loops, or custom Python/Numba DSP works in Tactus. Use for scaffolding multi-part works, designing voices/effects, Git baseline/adoption, A/B auditioning, and delivering receipted renders.
---

# Compose with Tactus

A Tactus work is ordinary Python/NumPy defining a keyword-only `render(*, ...) -> RenderResult`. Use `tactus init` to scaffold, `tactus run` to render with receipts, and `tactus export` to deliver.

## Default song layout (override only when a piece genuinely needs another form)

Separate **tracked musical source** from **untracked outputs** so every edit and every render lands in a predictable place (see [Work layout & navigation](references/work-layout.md) for scaling small files into `score/` and `voices/` packages):

```text
my_song/
├── song.py                  # Thin entry (~30 lines): render(*, ...) -> RenderResult + DAW overrides
├── materials.py             # Pinned sha256 refs + tool() paths (single source of external inputs)
├── score.py (or score/)     # Clock, sections, time_map, pure note/pattern data (no audio math)
├── voices.py (or voices/)   # One @stage function per part -> stereo (frames, 2) float32/float64
├── mix.py                   # Stem gains, bus FX / ducking, master loudness (process.fit_loudness)
├── .tactus/daw-overrides/   # Auto-managed DAW overrides (tactus.daw)
└── runs/ · exports/ · auditions/ · analyses/ · materials/   # [gitignore] uniform output/input dirs
```

### Illustrative layout (`song.py`; supply the piece's notes and voice implementation)

```python
from pathlib import Path
from tactus.runtime import RenderResult, stage
from tactus.sources import load_audio
from tactus.daw import resolve_audio, resolve_midi
from tactus.process import fit_loudness, gain
from tactus.timing import Clock


@stage
def render_lead(notes: list[dict], sample_rate: int, frames: int):
    ...  # return stereo (frames, 2) float32/float64; never mutate inputs


def render(*, bpm: float = 120.0, lead_db: float = 0.0) -> RenderResult:
    sr = 48_000
    clock = Clock(sample_rate=sr, tempo=bpm, meter=4.0)
    _, frames = clock.span(1, 9)  # 8 bars (half-open: bar 1..bar 9 start)
    work_dir = Path(__file__).parent

    lead_notes = resolve_midi(work_dir, "lead", generated_lead_notes)["notes"]
    lead = gain(render_lead(lead_notes, sr, frames), lead_db)
    mix = fit_loudness(lead, sr, target_lufs=-14.0)

    time_map = {"outputs": {"mix": {"grid": clock.grid(1, 8)}}}
    return {"sample_rate": sr, "outputs": {"mix": mix, "lead": lead}, "map": time_map}
```

- **Piece contract:** `render` parameters MUST be keyword-only (`def render(*, ...)`), with JSON-valued defaults. Return `{"sample_rate": int, "outputs": {"mix": audio, ...}}` (optional `"takes"`, `"map"`). Full contract: [runtime reference](../references/runtime.md#the-render-contract).
- **Audio layout:** 1D `(frames,)` for mono, 2D `(frames, channels)` channels-last for stereo. Never mutate input arrays.
- **Stage reuse:** Decorate expensive part renderers with `@stage` and run `tactus run song.py --out runs/b --reuse` so unchanged stems reuse cached outputs.
- **DAW overrides:** Call `resolve_midi(work_dir, key, generated)` or `resolve_audio(work_dir, key, generated, sr)` in `song.py` so human edits adopted via [daw](../daw/SKILL.md) survive future `tactus run` executions automatically.

## Workflow: init → commit → render → audition → adopt

1. **Create the work, write its musical source, then commit before the first render:**
   ```bash
   tactus init my_song
   cd my_song
   # Write song.py and the piece's modules before staging them.
   git add -- song.py pyproject.toml uv.lock .gitignore
   git commit -m "Start the work"
   tactus run song.py --out runs/baseline
   ```
   Keep `runs/`, exports, caches, and audio pools out of Git. Check `tactus --project . doctor` if the environment is unclear. See [Adopt a candidate](references/adopt-a-candidate.md) and [Recover a work](references/recover-a-work.md) for branching, adoption, and detached-worktree recovery.
2. **Pin & measure external inputs before slicing:** Use [resources](../resources/SKILL.md) to find and verify samples/VSTs, pin them with `tactus material add FILE_OR_DIR`, and declare external binaries/plugins with `tool()`. **Before chopping any loop/stem or writing bass/chords around it**, measure its real tempo/downbeat (`rhythm.beats` + `timing.fit_tempo`) and pitch content (`pitch.pitch_class_fit`) via [listen](../listen/SKILL.md) — then varispeed (`process.varispeed`) or time-warp to lock to the piece's BPM instead of slicing raw off-tempo chunks.
3. **Iterate & audition:** Render each candidate into a fresh directory (`tactus run song.py --out runs/v2 --params '{"lead_db": -2.0}'`). Compare the same musical span and outputs with explicitly matched listening gain. Save the run identities, gain and feedback coordinates with the chosen candidate. For excerpts from a full run, use `tactus excerpt runs/a --range 8:16 --out runs/a_cut`; the ordinary audio/web exporters can deliver the excerpt.
4. **Check the candidate before presenting:** Before handing a candidate to a listener, run [listen](../listen/SKILL.md) for (a) **timing/groove alignment** (`rhythm.beats` + `timing.fit_tempo` and `join.onset_phase`), (b) **levels & seams** (`level.loudness`, `level.true_peak`, `join.seams`), and (c) optional model evidence for literal intended and avoided descriptions. If `tactus[models]` is not installed or audio was not actually heard by a human, state that gap explicitly.

## Custom Python/Numba DSP & sound design

Custom voices and effects are plain Python functions in `voices.py` or a local module — no base class or registration needed.

```python
import numpy as np
from tactus import plugin, process, synth

# Pure whole-clip processor contract: explicit shape, tail, units, no input mutation
def stereo_echo(audio: np.ndarray, sample_rate: int, *, delay_s: float = 0.25, tail_s: float = 1.0) -> np.ndarray:
    wet = process.delay(audio, sample_rate, delay_seconds=delay_s, feedback=0.35, tail_seconds=tail_s)
    padded = np.pad(audio, ((0, len(wet) - len(audio)), (0, 0))) if audio.ndim == 2 else np.pad(audio, (0, len(wet) - len(audio)))
    return padded + 0.35 * wet
```

- **Builtin building blocks:** [Builtin DSP](../references/dsp.md), [Synthesis](../references/synth.md) (`saw`, `envelope`, `piano`, `pluck`, `resonators`, `grains`), [Devices](../references/devices.md) (`steps`, `pads`, `sampler`, `multisample`), [Techniques](../references/techniques.md).
- **VST/Pedalboard FX:** Use `plugin.process(chain, audio, sr, tail_seconds=1.0, automation=...)`, `plugin.describe(effect)`, `plugin.set_param(effect, name, val)`, `plugin.render_instrument(...)`. See [Packages](../references/packages.md).
- **Signal checks & acceleration:** Verify custom processors on an impulse or known tone ([Signal checks](references/signal-checks.md)). Benchmark before optimizing; compile hot sample loops with `@njit(cache=True)` ([Acceleration](../references/acceleration.md)).
- **Other workflows:** [listen](../listen/SKILL.md) for audio inspection, [daw](../daw/SKILL.md) for REAPER/Live/Bitwig & `.dawproject`, [interactive](../interactive/SKILL.md) for time maps/web players/video, [plugin](../plugin/SKILL.md) for native JUCE C++ plugins, [resources](../resources/SKILL.md) for sourcing samples/VSTs.
