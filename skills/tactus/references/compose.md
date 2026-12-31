# Compose with Tactus

A Tactus work is ordinary Python/NumPy defining a keyword-only `render(*, ...) -> RenderResult`. Use `tactus init` to scaffold, `tactus run` to render with receipts, and `tactus export` to deliver.

## Organize a work by musical responsibility

For a short sketch, keep [deep modules](deep-modules.md) in one file.
Here is one way to split an arrangement once the parts need independent edits.

Track musical source separately from renders. The [work layout](work-layout.md)
maps common edits to their files. Keep entry points short enough that the signal
flow and available controls are visible together.

### Illustrative layout (`song.py`; supply the piece's notes and voice implementation)

```python
from pathlib import Path

import score  # the work’s score.py supplies lead_notes(clock)
from tactus.runtime import RenderResult, stage
from tactus.daw import resolve_midi
from tactus.process import gain
from tactus.timing import Clock


@stage
def render_lead(notes: list[dict], sample_rate: int, frames: int):
    ...  # return stereo (frames, 2) float32/float64; never mutate inputs


def render(*, bpm: float = 120.0, lead_db: float = 0.0) -> RenderResult:
    sr = 48_000
    clock = Clock(sample_rate=sr, tempo=bpm, meter=4.0)
    _, frames = clock.span(1, 9)  # 8 bars (half-open: bar 1..bar 9 start)
    work_dir = Path(__file__).parent

    generated = score.lead_notes(clock)
    lead_notes = resolve_midi(work_dir, "lead", generated)["notes"]
    lead = gain(render_lead(lead_notes, sr, frames), lead_db)
    mix = lead  # add other voices and bus processing here

    time_map = {"outputs": {"mix": {"grid": clock.grid(1, 8)}}}
    return {"sample_rate": sr, "outputs": {"mix": mix, "lead": lead}, "map": time_map}
```

- **Piece contract:** `render` parameters MUST be keyword-only (`def render(*, ...)`), with JSON-valued defaults. Return `{"sample_rate": int, "outputs": {"mix": audio, ...}}` (optional `"takes"`, `"map"`). Full contract: [runtime reference](../../references/runtime.md#the-render-contract).
- **Audio layout:** 1D `(frames,)` for mono, 2D `(frames, channels)` channels-last for stereo. Never mutate input arrays.
- **Stage reuse:** Decorate expensive part renderers with `@stage` and run `tactus run song.py --out runs/b --reuse` so unchanged stems reuse cached outputs.
- **DAW overrides:** Call `resolve_midi(work_dir, key, generated)` or `resolve_audio(work_dir, key, generated, sr)` in `song.py` so human edits adopted via [daw](../../daw/SKILL.md) survive future `tactus run` executions automatically.

## Workflow: init → commit → render → audition → adopt

1. **Create the work, write its musical source, then commit before the first render:**
   ```bash
   tactus init my_song
   cd my_song
   # Write song.py and the piece's modules before staging them.
   git add -- song.py pyproject.toml uv.lock .gitignore
   # Also stage the modules you wrote, such as score.py.
   git commit -m "Start the work"
   tactus run song.py --out runs/baseline
   ```
   Keep `runs/`, exports, caches, and audio pools out of Git. Check `tactus --project . doctor` if the environment is unclear. See [Adopt a candidate](adopt-a-candidate.md) and [Recover a work](recover-a-work.md) for branching, adoption, and detached-worktree recovery.
2. **Pin & measure external inputs before slicing:** Use [resources](../../resources/SKILL.md) to find and verify samples/VSTs, pin them with `tactus material add FILE_OR_DIR`, and declare external binaries/plugins with `tool()`. **Before chopping any loop/stem or writing bass/chords around it**, measure its real tempo/downbeat (`rhythm.beats` + `timing.fit_tempo`) and pitch content (`pitch.pitch_class_fit`) via [listen](../../listen/SKILL.md) — then varispeed (`process.varispeed`) or time-warp to lock to the piece's BPM instead of slicing raw off-tempo chunks.
3. **Iterate & audition:** Render each candidate into a fresh directory (`tactus run song.py --out runs/v2 --params '{"lead_db": -2.0}'`). Compare the same musical span and outputs with explicitly matched listening gain. Save the run identities, gain and feedback coordinates with the chosen candidate. For excerpts from a full run, use `tactus excerpt runs/a --range 8:16 --out runs/a_cut`; the ordinary audio/web exporters can deliver the excerpt.
4. **Check the intended change.** Audition the relevant passage when possible and use [listen](../../listen/SKILL.md) to investigate a specific question, such as a seam or a shifted downbeat. Check the run levels for clipping. State what you could hear and measure. Save the selected revision using the [adoption guide](adopt-a-candidate.md).

## Custom Python/Numba DSP & sound design

Custom voices and effects are plain Python functions in `voices.py` or a local module — no base class or registration needed.

```python
import numpy as np
from tactus import process

# Pure whole-clip processor contract: explicit shape, tail, units, no input mutation
def stereo_echo(audio: np.ndarray, sample_rate: int, *, delay_s: float = 0.25, tail_s: float = 1.0) -> np.ndarray:
    wet = process.delay(audio, sample_rate, delay_seconds=delay_s, feedback=0.35, tail_seconds=tail_s)
    padded = np.pad(audio, ((0, len(wet) - len(audio)), (0, 0))) if audio.ndim == 2 else np.pad(audio, (0, len(wet) - len(audio)))
    return padded + 0.35 * wet
```

- **Builtin building blocks:** [Builtin DSP](dsp.md), [Synthesis](synth.md) (`saw`, `envelope`, `piano`, `pluck`, `resonators`, `grains`), [Devices](devices.md) (`steps`, `pads`, `sampler`, `multisample`), [Techniques](techniques.md).
- **VST/Pedalboard FX:** Use `plugin.process(chain, audio, sr, tail_seconds=1.0, automation=...)`, `plugin.describe(effect)`, `plugin.set_param(effect, name, val)`, `plugin.render_instrument(...)`. See [Packages](../../references/packages.md).
- **Signal checks & acceleration:** Verify custom processors on an impulse or known tone ([Signal checks](signal-checks.md)). Benchmark before optimizing; compile hot sample loops with `@njit(cache=True)` ([Acceleration](acceleration.md)).
