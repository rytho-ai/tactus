# Packages and integration notes

Use this map when choosing tools or connecting their outputs. The work's `uv.lock`, installed
signatures and package documentation own exact versions and APIs. Tactus's builtin source is
also available to inspect, adapt and learn from; choose tools for the work's intended sound.

## Available tools

Installed with the current Tactus runtime:

| Tool | Useful for | Read before connecting it |
|---|---|---|
| `tactus.sources` | Read materials, takes and rendered audio | [Load original arrays with `sources.load_render`](runtime.md#reuse-saved-render-outputs) |
| `tactus.runtime` | Run a work, reuse stages and track external tools | [Runtime](runtime.md) |
| `tactus.process` | Gain, fades, pan, filters, ducking, delays, saturation and band splitting | [DSP contracts](../tactus/references/dsp.md): whole-clip reset versus explicit biquad state; output shape and tails. |
| `tactus.native` | Bind a trusted C or C++ processor for offline blocks | [Native audio functions](../tactus/references/native.md) |
| `tactus.plugin` | Plugin parameters, native curves, explicit audio/MIDI buses, instrument rendering and legacy block automation | [Helpers](runtime.md#helpers-from-tactus-import-plugin) and the MIDI/plugin notes below. |
| `tactus.theory` | Written notes, chord symbols, scales and interval formulas | [Music theory](../tactus/references/theory.md) |
| `tactus.timing` | Clocks, placement, envelopes, groove and step sequencing with `timing.steps`; `Clock.grid` for a map, `fit_tempo`, `warp_markers` and `fold` to fit a recording to a grid | [Musical time](runtime.md#musical-time-optional): 0-based quarter-note beats, bar numbering and rounding. |
| `tactus.listen` | Defined level/spectral observations, beat/onset estimates and curves, and `join` measurements at seams and loop wraps | [listen](../listen/SKILL.md); installed `tactus listen ... --help` supplies definitions. |
| `tactus.synth`, `tactus.instruments` | Synthesis blocks and a physical piano model; a sampler, multisample zones and pads | [Synthesis](../tactus/references/synth.md) and [Devices](../tactus/references/devices.md). |
| `tactus.daw.reaper` | Native Lua plus shared selected-note guards, private rendering, project capture/rebuild and saved-audio handoff | [REAPER bridge](../daw/references/reaper.md): setup, explicit live state, completion and handoff. |
| `tactus.daw.ableton` | Native Python and shared scoped reads in Live; shared selected-note/device/playback/recording/project mechanics and optional Max/visual/similarity support | [Ableton bridge](../daw/references/ableton.md): setup, explicit data, completion and native API limits. |
| `tactus.daw.bitwig` | Native JavaScript Controller API access, scoped MIDI/device operations and real-time capture | [Bitwig bridge](../daw/references/bitwig.md): connection setup, native units, asynchronous completion and capacity limits. |
| `tactus.daw` | Shared handoff/push/adopt boundaries and explicit retained-edit overrides | [DAW workflow](../daw/SKILL.md): host-specific limits and opting into override resolution in the work. |
| `tactus.export` | [Save excerpts](runtime.md#listening-to-part-of-a-run) and exchange audio/MIDI files with constant tempo/meter and markers | [DAWproject exchange](../daw/references/exchange.md): supported data, embedded audio and conversion limits. |
| `tactus.timing.timemap` | Checking and converting a render's time map | [The time map](runtime.md#the-time-map-optional): frames of an output, validated at `run`. |
| NumPy | Audio arrays, synthesis, slicing, mixing, modulation and event data | Views can alias their source; preserve caller arrays. Align a per-frame curve with stereo as `curve[:, None]`. |
| SciPy | Filters, resampling, FFT/STFT, interpolation and numerical algorithms | Set the time axis explicitly for frames-first audio. Carry filter state for continuity; zero-phase filtering has different timing from a causal filter. |
| SoundFile (`soundfile`) | Read/write audio files | `sf.read` returns audio and rate, normally mono 1-D or frames-first multichannel; `always_2d=True` makes mono a column. Choose dtype/subtype deliberately; changing metadata alone does not resample. |
| Pedalboard (`pedalboard`) | Native effects and VST3 / macOS Audio Unit instrument/effect hosting | Channel layout, reset behavior, tails, plugin availability and parameter scales below. |
| pytimestretch | Pitch-preserving stretch, pitch shift, marker warps and spectral textures | Duration ratio, marker units, engine availability and extreme-stretch behavior below. |
| Mido (`mido`) | MIDI messages and files | MIDI track delta ticks versus absolute render seconds below. It does not synthesize sound. |
| pyqmdsp | QM-DSP beat analysis | Tactus exposes beat tracking through `listen.rhythm.beats`. Beat estimates are not downbeats or exact transient boundaries. |
| Numba | Compile sequential numerical loops | [DSP acceleration](../tactus/references/compose.md#custom-pythonnumba-dsp--sound-design): compilation/cache cost, supported types and measured benefit. |

Learned audio-model adapters are optional. Use the [model reference](../listen/references/models.md)
for capability-specific extras, work-owned CPU sources, weight lifecycle and vector-space
checks; installing plain Tactus does not install their dependency stacks or download weights.

Other libraries are welcome. Add them with `uv add PACKAGE` in the work so its lock records
them. Librosa is optional via `uv add "tactus[librosa]"`; builtin Tactus analyses do not require
or call it. `uv add "tactus[serve]"` adds FastAPI and uvicorn for [`tactus serve`](../serve/references/serve.md). Pyloudnorm is not installed by Tactus; `uv add pyloudnorm` if your work needs it.
Librosa commonly uses the last axis for time, so inspect its callable before passing
frames-first stereo. Installed Python packages do not imply installed VSTs, SFZ instruments,
sample libraries or external executables: declare those with `material()` or `tool()` as
appropriate. Python package versions are recorded automatically.

Use `tactus doctor` to identify the selected environment. A package in the global CLI's
environment is not necessarily in the work's locked environment. Inspect a callable from
that work with `uv run python`, `help(...)`, `inspect.signature(...)` or `inspect.getsource(...)`.
Private Tactus kernels are references, not stable imports for a portable work.
Native extension callables may lack an inspectable signature: try their installed
`__doc__` or `help()` and a small validated call rather than treating introspection
failure as an unavailable processor. See [production notes](../tactus/references/production.md#a-valid-entry-and-processing-notes).

## Writing audio files yourself

`tactus run` and `tactus export` write the work's audio. When your own code writes a float
WAV, `soundfile` (libsndfile) adds a PEAK chunk holding the time of writing, so identical
audio gives different file bytes and hashes on every run. Compare decoded samples, or
write with `scipy.io.wavfile.write(path, rate, array)`, which stores no timestamp.
PCM files from `soundfile` are stable.

## Pedalboard and instrument hosts

Tactus pins OpenMIRLab Pedalboard commit `0ed536d038a8d270b61779db1242e3c0c301415c`
in dependency metadata. New works inherit it; existing work locks do not upgrade
themselves. Source builds require the native prerequisites described in
[project commands](project-commands.md#native-dependency-health-and-recovery).

- **Layout:** Pedalboard audio effects accept frames-first arrays as used by Tactus, and can
  infer channels-first layout. Pass Tactus audio as it is; transposing it is unnecessary.
  For a whole clip through a built-in effect (Reverb, Chorus, Delay, Compressor) use
  `plugin.process(chain, audio, rate, tail_seconds=...)`, which keeps the layout, resets the
  plugin and keeps the tail. Check the returned shape with very short blocks. A direct MIDI instrument call returns channels-first;
  `plugin.render_instrument` returns frames-first. Avoid applying one blanket transpose rule to both.
- **State and tails:** create/reset instances for independent candidates. For continuous
  processing, reset explicitly before the stream and use `reset=False` on every audio block;
  `reset=True` makes Pedalboard flush that call as a complete input. Feed silence for the
  tail you want. `plugin.process(..., automation=...)` sends full NumPy curves to the native
  scheduler and holds their last values through an explicit tail. The older
  [plugin.process_automated](runtime.md#helpers-from-tactus-import-plugin) callback loop remains
  available for code that mutates settings at block boundaries.
- **Parameters:** use `plugin.describe`/`format_table` before setting a plugin parameter and
  `plugin.set_param` for units and supported values. A plugin's 0–100 range is not 0–1. Record
  the value actually set. VST hosting still depends on the particular installed plugin.
- **Performance timing:** read [Helpers](runtime.md#helpers-from-tactus-import-plugin) for
  `render_instrument` warmup and its small block size; pitch bend/CC can take effect at
  block boundaries. `compensate_latency=True` aligns a fixed reported instrument delay;
  it does not remove a musical attack. Check the actual instrument when timing matters.
- **Buses and clock:** `plugin.process_buses` converts each frames-first port explicitly,
  retains raw latency and forwards MIDI/curves/per-call project transport. Inspect native
  bus metadata first; choose routing, path compensation and looped source content yourself.
- **Persistence:** use `pedalboard.configuration` directly for static save/load and explicit
  sound verification. This does not clone in-flight DSP memory or preserve all private assets.
- **Reproducibility:** some instruments change across renders despite identical MIDI and
  settings. [Saved takes](runtime.md#saved-takes) preserve a selected performance. Temporary
  `@stage` reuse is not a durable performance archive.
- **Clipping:** a limiter or local `np.clip` can flatten peaks before the runner sees them.
  `clipped_samples` counts only returned values outside ±1; zero does not prove the earlier
  signal chain never clipped. Read the processor's behavior and inspect/listen as appropriate.

### Native effect curves

Use the pinned fork's array API when a work already knows its targets. Keep the legacy
`plugin.process_automated` callback for incremental block decisions, rather than reducing its
block size to one sample to send a known curve. Existing works may still have the registry
package: upgrade the work's Tactus dependency and lock deliberately, then run
`tactus doctor` in that work ([environment selection](project-commands.md#selecting-a-works-environment)).
The package version alone does not distinguish the fork.

This two-node example uses a short stereo diagnostic signal; replace `dry` with the
work's audio and author the curves for its intended sound:

```python
import numpy as np
from pedalboard import Gain, LowpassFilter, Pedalboard
from tactus import plugin

rate = 48000
t = np.arange(rate) / rate
dry = np.column_stack([0.1 * np.sin(2 * np.pi * 220 * t)] * 2).astype(np.float32)
gain = Gain()
lowpass = LowpassFilter()
chain = Pedalboard([gain, lowpass])
curves = {
    gain: {"gain_db": np.linspace(-12.0, 0.0, len(dry))},
    lowpass: {"cutoff_frequency_hz": np.geomspace(300.0, 6000.0, len(dry))},
}
wet = plugin.process(chain, dry, rate, automation=curves, tail_seconds=0.25)
```

Each lane is a one-dimensional NumPy array with exactly one target per source frame,
shared by the channels. Keys identify actual effect instances, not positions in the chain.
A single effect uses `automation={"gain_db": curve}` without the outer node map.
`tail_seconds` appends silence and holds the final targets; it does not continue a curve
past the source. Build longer source audio/lanes explicitly if the tail must keep changing.

For VST3/AU effects, inspect `plugin.describe(effect)` and the plugin's parameter descriptions
before building lanes. Use numeric native display units (dB, Hz, etc.), or supported discrete
labels; do not assume a normalized 0–1 scale or put unit strings into numeric arrays.
Plugin smoothing remains active, so a target at sample N need not produce an immediate
acoustic change at N. The default precise delivery handles plugin block-reading behavior;
opt-in VST3 native events are for individually verified plugins, not a general faster preset.
Dense arrays cost memory and can require small native spans. Keep rates, source/output time
and interpolation explicit when controls come from analysis or stretched audio.

### Explicit plugin routing and instrument timing

Load the actual installed plugin with `pedalboard.load_plugin(str(tool(plugin_path)))`
inside a work, declaring the bundle as a tool. Inspect `plugin.audio_buses` and
`plugin.describe(effect)` before choosing ports and controls. Port numbers below are an example
for a plugin with stereo main input/output bus 0 and stereo sidechain input bus 1; they are
not universal. Do not concatenate the key onto the main channels and expect bus routing.

```python
from tactus import plugin


def keyed_effect(plugin, main, key, rate, *, messages=()):
    return plugin.process_buses(
        plugin,
        {0: main, 1: key},
        rate,
        output_buses={0: 2},
        midi_messages=messages,
        transport={"bpm": 112.0, "sample_position": 0,
                   "ppq_position": 0.0, "playing": True},
        buffer_size=64,
    )[0]
```

Inputs are finite float arrays, frames-first, of matching length at the host rate;
outputs are frames-first 2-D. Supply only the MIDI/clock information the plugin needs;
`messages` use absolute seconds from this call, and automation lanes have this call's frame
count. Transport is project metadata, not a command to generate or loop audio/MIDI. For
continuous calls, set `reset=False` after the initial reset and advance project anchors;
keep layout/rate/API fixed. The helper does not add tails, mix outputs or compensate raw
bus latency. Align branches explicitly. See the [complete helper contract](runtime.md#helpers-from-tactus-import-plugin)
for curves, MIDI output and input-free instruments.

For a standalone instrument that should line up with its MIDI positions, use its fixed
reported-latency compensation rather than manually reading a delay and cropping audio:

```python
from tactus import plugin


def render_notes(plugin, messages, *, duration, rate):
    return plugin.render_instrument(
        plugin, messages, duration=duration, sample_rate=rate,
        compensate_latency=True,
    )
```

This retains warmup and recovers the requested end. Raw timing remains the default when
the option is omitted. It cannot remove a musical attack or compensate unknown/dynamic
delay. Include the intended note release in `duration`; do not trim a real attack to make
a waveform appear aligned.

### Save and verify settings

Use the dependency directly, without a separate Tactus state format. With `chain`, `dry`
and `rate` from the curve example above, save the setup and explicitly compare a cold
restoration using representative input:

```python
from pedalboard import configuration

configuration.save(chain, "chain.json", sample_rate=rate, num_channels=2)
restored = configuration.load("chain.json")
# This dependency API takes channel-first audio, unlike Tactus plugin helpers.
check = configuration.verify(chain, restored, dry.T, sample_rate=rate)
print(check.exact, check.max_abs_error, check.rms_error)
```

`verify` resets and renders both objects; use disposable instances when running history
matters. Save/load checks settings, while verification checks sound for that input and
format. Persist curves, MIDI and material/tool declarations in the work source too.

A settings file stores supported graph settings and plugin-owned opaque state, not running
delay lines, reverb tails, envelopes or held voices. For a contextual local audition,
replay the preceding input and crop the finished output, or reuse an existing full render.
Do not treat settings load as warm-state cloning. Convolution IR capture and generic
IIRFilter are unsupported in this configuration format. External plugins require an idle
graph on the main thread and the same runtime/unchanged plugin bundle at its recorded path;
private samples/assets are not embedded. Read the
[pinned persistence contract](https://github.com/openmirlab/pedalboard/blob/0ed536d038a8d270b61779db1242e3c0c301415c/docs/source/configuration.rst)
for verification tolerances and supported processors.

## Time and pitch engines

`pytimestretch` accepts mono `(frames,)` or frames-first `(frames, channels)` audio. For
`time_stretch`, `duration_ratio = output_duration / input_duration`; 2 makes it twice as long.
Specify the backend and its supported options deliberately. Use `available_backends()` and
the installed docstring to check availability and capability rather than guessing a fallback.

`time_warp` uses strictly increasing integer `(source_frame, output_frame)` markers with
explicit endpoints. Its last source coordinate is `len(audio)`, the exclusive end, not the
last sample's index. Observations in seconds must be converted to frames at the correct rate.
Read [Creative connections](../tactus/references/connections.md#analysis-can-become-a-control-signal) when a
source-time envelope must travel through the warp. For tape-like coupled speed/pitch motion,
consider `process.varispeed` or a local resampler instead of pitch-preserving stretching.

`extreme_stretch` creates a spectral texture: output length is approximate and phase is
randomized. The installed implementation requires at least 81,920 input frames and emits
whole FFT chunks. Do not infer its exact duration from the requested ratio. Earlier local
probes observed repeatability across fresh processes only with unchanged call order; use a
saved take when the exact waveform matters, rather than depending on that implementation detail.

## MIDI time

Mido message `time` has a context-dependent meaning. In a MIDI track it is a delta in ticks;
converting a file requires its tempo events and `ticks_per_beat`. Iterating a `MidiFile`
produces delta seconds, which still need accumulation for absolute event positions.
`plugin.render_instrument` expects messages or `(bytes, seconds)` tuples at **absolute seconds**
from this render's start. Choose note ends, pedal release and render duration to include the
performance and release you intend; the helper returns the requested length. Use `mido` to
serialize events for an external SFZ renderer when that is the chosen instrument path.
