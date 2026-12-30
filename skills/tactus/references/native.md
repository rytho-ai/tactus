# Native audio functions

Use `tactus.native.bind` for a trusted shared library built against the Tactus
audio ABI, the binary contract for a block of audio and its controls. Use
`tactus.plugin` for VST3 instruments and effects. An existing C++ engine needs
a small C wrapper that exports the functions below.

Loading the file executes native code in the Python process. Only use trusted,
matching builds. A wrong signature or invalid pointer can crash the process.
The interface is for offline rendering. Compilation, packaging and cache
management belong to the author.

## Try one resonator

Copy [native_ring.cpp](../../examples/native_ring.cpp) into a work. Run these
commands there with a C++17 compiler. The installed wheel includes the header.

```sh
include=$(uv run python -c 'from tactus import native; print(native.HEADER.parent)')
# macOS
c++ -std=c++17 -O2 -dynamiclib -I "$include" native_ring.cpp -o ring.dylib
# Linux
c++ -std=c++17 -O2 -shared -fPIC -I "$include" native_ring.cpp -o ring.so
```

Choose the matching library path. Keep each build under a distinct name when
comparing revisions in one Python process. Replacing a loaded file can leave
the previous code in memory.

```python
import numpy as np
from tactus import native, runtime

ring = native.bind(runtime.tool("./ring.dylib"), symbol="ring")
sr = 48000
impulse = np.zeros(2400)
impulse[0] = 0.25
attack = ring(impulse, sr, frequency_hz=330, decay_s=1.2)
tail = ring(np.zeros(sr), sr, frequency_hz=330, decay_s=1.2)
ring.reset()
```

Inside a work, call `runtime.tool` during `render` to record the library in the
run receipt. A plain path also works with `bind` but does not record a tool.
The recorded hash covers that file, not its transitive dependencies.

## Replace one instrument part

Reuse the [modal player's](instruments.md#modal-instrument) mallet, timing and
body. Its callback processes a full note at once. Reset the resonator for
each independent note so the last strike cannot bleed into the next one.

```python
from tactus import instruments

def resonate(force, note):
    ring.reset()
    return ring(force, note.sample_rate, frequency_hz=note.tuned_hz, decay_s=1.2)

audio = instruments.modal(
    [(0, 45, 0.3, 0.45), (0.15, 64.5, 0.4, 0.38)],
    sr, frames=2 * sr, seed="plate", resonator=resonate,
)
```

## Python contract

- `native.bind(path, *, symbol)` takes the base C identifier. The callable
  exposes `inputs`, `outputs` (channel counts) and `parameters` (ordered names).
  Each bind starts with its own zeroed state. Use distinct instances for
  independent streams. Successive blocks share state until `reset()`.
- Pass two positional arguments followed by every named control, once per block.
  For effects use `fx(audio, sr, mix=0.4)`. For zero-input generators use
  `osc(frames, sr, frequency_hz=440)`. Use nonnegative integer frame counts,
  a positive integer sample rate and finite real scalar controls. Reset before
  starting a new take or changing sample rate.
- Mono input and output have shape `(frames,)`. For more channels use
  `(frames, channels)`. Inputs may be read-only or strided. Conversion to
  aligned, contiguous float64 can copy. Output is a fresh float64 array with
  the same frame count. An empty block returns empty audio without advancing state.
- Missing or extra controls raise `TypeError`. Invalid metadata, shapes, samples
  and controls raise `ValueError`. A nonzero native status raises `RuntimeError`.
  Tactus discards a failed block's state changes, including on a partial output
  write or nonfinite samples. This guarantee covers the host's state buffer only.

## C ABI v1

Include `tactus_audio.h` from `native.HEADER.parent`. For a base name of
`ring`, implement these functions using the header's export macro.

```c
TACTUS_AUDIO_EXPORT const TactusAudioInfo *ring_info_v1(void);
TACTUS_AUDIO_EXPORT int32_t ring_v1(const TactusAudioBlock *block);
```

1. Return immutable metadata with static lifetime. Declare input channels
   (zero for a generator), output channels (at least one), the number of state
   doubles, the control count and a pointer to the ordered control names. Use
   unique ASCII identifiers. Derive indices and names from one list as in the
   example. The host maps keyword values in this order at each call.
2. Read interleaved input at `frame * block->inputs + channel`. Write every
   output at `frame * block->outputs + channel`. Use `block->sample_rate` in Hz.
   Treat input and parameters as read-only. Absent buffers are null. All
   pointers are borrowed for one call. Keep persistent values in
   `block->state`, never in a shared static variable.
3. Return zero on success. Return a nonzero status for invalid settings.
   Never let a C++ exception cross the boundary. Preserve the v1 field layout
   and symbol suffixes. A library providing only a different ABI version
   cannot bind to this host.

The state buffer stores a fixed count of finite doubles. Objects requiring
constructors, destructors or pointer ownership need a separate lifetime model.
