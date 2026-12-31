# Tactus

![Tactus — Produce music with code. Built for agents.](design/assets/tactus-banner.png)

*Compose, render, listen, revise.*

Tactus is a Python music-production runtime for people and coding agents. Write a song,
beat, instrument or effect with ordinary Python and audio arrays, render candidates with
records of their inputs, and keep the versions you choose. Use the same work with a DAW,
an interactive player or visuals that follow its musical time.

The author chooses the notes, sounds, arrangement and mix. Tactus provides execution,
audio tools and traceable results; it does not require a shared Track/Bus/Session model.

**Upgrading to 0.3.0?** See the [Python migration guide](docs/migration-0.3.md) for the public modules and replacements for old imports.

## What you can do

| Work | Tools |
|---|---|
| Compose and perform | [Chord symbols, scales and spelled intervals](skills/tactus/references/theory.md), musical clocks, swing, seeded timing/velocity variation, sample-based instruments, multisamples, pads, step sequences, [additive and wavetable synthesis](skills/tactus/references/synth.md#additive-and-wavetable-synthesis) and [a modular struck plate](skills/tactus/references/instruments.md#modal-instrument) or modeled piano |
| Reuse favorites | [Personal Library](docs/library.md) for collecting samples, instruments and scripts, then copying them into a work |
| Shape sound | Builtin DSP, time stretching, pitch shifting, bit/sample-rate reduction, custom NumPy/Numba code and local audio libraries |
| Use native DSP | [Call C or C++ audio functions](skills/tactus/references/native.md) with named controls and per-instance state |
| Host plugins | VST3 effects and instruments, parameter automation, latency-aware processing, explicit audio buses, sidechains, MIDI and transport data |
| Render and revise | Parameterized runs, pinned materials, source/environment receipts, saved takes, stage reuse, selective loading and excerpts |
| Audition audio | [Listening views](docs/analysis.md#playable-listening-views) for trimming, filters, EQ, channels, playback speed, reversal and signal subtraction |
| Measure audio | Loudness, true peak, spectra, rhythm, pitch, note checks and loop/join measurements, with numeric results and optional images |
| Use audio models | Optional audio/text embeddings, classification, conditioned queries and time-local sound descriptions |
| Work with DAWs | Native REAPER, Ableton Live and Bitwig bridges; audio/MIDI `.dawproject` exchange; handoff, live push and explicitly adopted edits |
| Build interactive works | Audio with its time map, performances as inputs, local render requests, web bundles, subtitles and per-frame curves for visuals |

Builtin helpers are optional. Ordinary Python functions, NumPy and other libraries are
valid authoring tools. External plugins, instruments and sample libraries are installed
separately. See [examples](skills/examples/README.md) for combinations you can adapt.

## Install

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git first.
Tactus requires Python **3.12 or newer**; the examples use 3.12.

Native dependencies build from source. Install a C/C++20 toolchain and the
[platform prerequisites](docs/development.md#cli-and-native-build-prerequisites)
before installing, including Linux audio/graphics headers where applicable. Use a uv
version supporting isolated native-build dependencies; the workflow is verified with
uv 0.13.12. Platform-specific setup and Python 3.13 guidance live in the development guide.

```bash
uv tool install --python 3.12 "tactus @ git+https://github.com/rytho-ai/tactus.git@main"
tactus doctor
```

If your shell cannot find `tactus`, run `uv tool update-shell` and open a new shell.

This installs `tactus` and `tactus-mcp` into a separate tool environment. The Git revision
resolved during installation becomes the default pin for new works. For repeatable
installation across machines, replace `main` with a published full commit SHA; see
[fixed-revision installation](skills/references/project-commands.md#install-and-select-a-work).
When replacing an existing tool installation, use `uv tool install --force`.

The runtime installs NumPy, SciPy, SoundFile, Numba, Mido, pyqmdsp, pytimestretch and
the pinned [OpenMIRLab Pedalboard fork](https://github.com/openmirlab/pedalboard).
That fork supplies the native automation and bus/MIDI/transport interfaces; a stock
Pedalboard wheel with the same version number does not supply those APIs.

## Your first render

Create a separate work directory:

```bash
tactus init my-work
cd my-work
tactus doctor
```

`init` creates a Git repository, a `pyproject.toml` and a dependency lock. Each work
owns its environment; the launcher selects it automatically. Use `uv run python`
for your own scripts, and `uv add PACKAGE` for extra work dependencies.

Save this as `song.py`:

```python
import numpy as np
from tactus import process
from tactus.timing import Clock


def render(*, gain=0.2):
    sample_rate = 48_000
    clock = Clock(sample_rate=sample_rate, tempo=120)
    frames = clock.frame(2)  # one bar at 120 BPM
    t = np.arange(frames) / sample_rate
    tone = gain * np.sin(2 * np.pi * 220 * t)
    audio = process.fade(tone, sample_rate, in_s=0.01, out_s=0.1)
    return {
        "sample_rate": sample_rate,
        "outputs": {"mix": audio},
        "map": {"outputs": {"mix": {"grid": clock.grid(1)}}},
    }
```

Commit the source and lock, then render two candidates:

```bash
git add song.py pyproject.toml uv.lock .gitignore
git commit -m "feat(work): add the first render"
tactus run song.py --out runs/a
tactus run song.py --out runs/quiet --params '{"gain": 0.1}'
```

Each output directory must be new. A run returns WAV paths and measurements, and saves
a receipt describing source, parameters, materials, dependencies and declared tools.
To find a WAV later, read its filename from the [run manifest](skills/references/runtime.md#run-results).
To use the original arrays in another render, [pin the run and use
`tactus.sources.load_render`](skills/references/runtime.md#reuse-saved-render-outputs).

Play the WAVs with your audio tools, compare the candidates, then adopt your chosen
parameters in the source. See the [candidate adoption workflow](skills/tactus/references/adopt-a-candidate.md).

The time map is optional: free-time works can return just `sample_rate` and `outputs`.
Source and locks make decisions traceable; an arbitrary external plugin or live DAW
is not guaranteed to produce bit-identical audio on every execution.

## Revise and deliver

Extract part of a saved run, measure it, or export it without rendering again:

```bash
tactus excerpt runs/a --range 0.5:1.5 --out excerpts/section
tactus listen level rms runs/a
tactus listen spectral stft excerpts/section --out analyses --image
tactus export web runs/a --codec flac --out delivery/web
tactus export dawproject runs/a --out delivery/daw
```

The analysis command saves numeric arrays, a JSON record and a labeled SVG image.
The DAWproject export writes `delivery/daw/project.dawproject`; it selects stems when
present, or `mix` when it is the only output. It reads tempo/meter from a saved grid
or explicit flags. See [analysis](docs/analysis.md) and [DAWproject exchange](docs/dawproject.md).

Decorate expensive functions with `@stage` and render with `--reuse` to reuse unchanged
stages. Use `load_render` to bring selected saved outputs into another work. Runs keep
original arrays for lossless export and reuse; their disk use can be substantial.
`tactus prune runs/quiet` removes saved arrays while retaining WAVs and receipts;
`--no-checkpoint` skips saving those arrays for a throwaway render. See the
[runtime reference](skills/references/runtime.md) for materials, takes, excerpts and reuse.

## Listen with measurements and models

[Prepare a passage](docs/analysis.md#listening-to-a-passage) from a sound file,
a published run or a NumPy array. `listen.audition` returns PCM24 WAV bytes for
your player or audio input.

```python
from tactus import listen

clip = listen.audition("mix.wav", range=[13, 15])
```

Use `tactus.listen.views` to hear a passage from a different perspective. For example,
listen to the low end shared by the left and right channels:

```python
from tactus.listen import views

center = views.mid(stereo, sr)
low_center = views.lowpass(center, sr, cutoff_hz=150)
```

For a one-off blend, combine aligned arrays directly. For reusable mixes that
callers can discover by name, use an optional project-local
[`views.ViewRegistry`](docs/analysis.md#custom-listening-views). Inspect a recipe's
required inputs and default options before loading the audio. For content estimates
such as attack detection, start with the [optional recipes](skills/listen/examples/estimated_views.py).

`tactus.listen` provides level, spectral, rhythm, pitch, join and
[mix measurements](docs/analysis.md#mix-measurements). Use `tactus listen mix panning mix.wav`
for stereo balance and `tactus listen mix band_energy_ratio mix.wav` for energy shares.
Use `mix.band_side_share_curve` to follow side power by frequency over time.
[Compare several references](docs/analysis.md#compare-several-references) with
`listen.column_stats` or adapt the [mix recipes](skills/listen/examples/mix_measurements.py).
`pitch.pyin` estimates monophonic pitch; `pitch.note_check` measures audio against
intended notes, and `pitch.pitch_class_fit` checks evidence for pitch-class sets.
Analysis results declare shapes, axes, units and missing values in a versioned schema.
Measurements describe sound; the author decides whether it meets the musical intent.

Learned models are opt-in. Supported adapters cover CLAP/CLAP2, MERT, MuQ/MuQ-MuLan,
GLAP, FIGMA, MSClap and TPClap; AST/distilAST, EfficientAT, PANNs and BEATs;
and FineLAP/WSTAG for time localization. Capabilities differ by model. The
[model reference](skills/listen/references/models.md) explains installation, supported
methods, weight loading/unloading, feature caches, vector-space checks and Sparse query editing.
Plain Tactus neither installs model packages nor downloads checkpoints.

Add only the capabilities a work needs, from its directory:

| Need | Command |
|---|---|
| Local render service | `uv add "tactus[serve]"` |
| Audio-model adapters | `uv add "tactus[models]"` |
| MuQ/MuQ-MuLan and Sparse steering | `uv add "tactus[muq]"` |
| Optional librosa comparisons/integration | `uv add "tactus[librosa]"` |

For a new model-enabled work, `tactus init DIR --models` prepares the model dependency
configuration. Existing works retain their pinned Tactus version until you deliberately
upgrade it; see [package integration](skills/references/packages.md).

## Continue in a DAW

Use the [DAW bridge setup guide](docs/daw-bridge.md) to install and activate the native
scripts for REAPER, Ableton Live or Bitwig Studio. One optional **Tactus MCP** connection
(`tactus-mcp`) serves supported DAWs inside an existing agent conversation. Install
the `mcp` extra in the server’s environment as described in the setup guide; ordinary
Python bridge use does not require MCP.

`from tactus import daw` exposes three boundaries:

- `handoff()` prepares an audio/MIDI `.dawproject` or a REAPER `.rpp` through its bridge.
- `push()` inserts audio/MIDI into REAPER or Bitwig, or MIDI Session clips into Live.
  Live audio uses the [native project export workflow](skills/daw/references/ableton.md#audio-handoff-and-accepted-native-work).
- `adopt()` saves selected human edits; a work calls `resolve_midi()` or `resolve_audio()`
  to use those accepted edits on later renders instead of overwriting them.

Native editing keeps each DAW's own API and behavior. File exchange carries supported
audio/MIDI, constant tempo/meter and markers; it does not reconstruct arbitrary Python,
plugins or an entire native project. Live push and capture have host-specific placement,
capacity and latency limits. See the [DAW workflow](docs/daw-workflow.md),
[Bitwig](skills/daw/references/bitwig.md), [REAPER](skills/daw/references/reaper.md) and
[Ableton Live](skills/daw/references/ableton.md) references before native writes.

## Interactive music and synced visuals

Return bars, lanes and switchable/loopable segments in a work's time map alongside
its audio. Listener decisions or a recorded performance can become explicit render
parameters. Export that same musical time for another program:

```bash
tactus export curves runs/a --fps 30 --out delivery/curves
# With the serve extra installed and your own page in player/:
tactus serve song.py --static player --out runs/serve --port 4300
```

`serve` keeps the work loaded and exposes `POST /v1/render`, with a receipted run per
request and optional browser-audio delivery. `--static` serves a page from the same
origin. Web exports carry audio and `bundle.json`; curves supply bars/levels per video
frame, and `export srt` turns a declared text lane into subtitles.

Players, pictures, game rules and listening interfaces belong to the work or downstream
tools. Tactus supplies musical time, rendering and join measurements. See the
[players and visuals guide](skills/tactus/references/players.md), [time-map contract](skills/references/runtime.md#the-time-map-optional)
and [service reference](skills/serve/references/serve.md).

## Agent skills

The plugin has one automatic entry and four explicit skills. Start with
[Tactus](skills/tactus/SKILL.md) for Python authoring, sound design, reusable
parts, rendering, revision and delivery. Its guide links directly to each specialty.

| Open explicitly | Purpose |
|---|---|
| [listen](skills/listen/SKILL.md) | Audition views, compare mixes and measure audio |
| [resources](skills/resources/SKILL.md) | Choose curated sounds and sources, explore the catalog, verify and pin inputs |
| [serve](skills/serve/SKILL.md) | Design a callable musical interface and manage a local render service |
| [daw](skills/daw/SKILL.md) | Exchange projects, control a DAW and adopt edits |

See [skill migration](docs/migration-0.3.md#agent-skills) for earlier entry names.

The agent plugin is separate from the Python runtime. Clone this repository and run
the commands for your host from a clean checkout root:

```bash
git clone https://github.com/rytho-ai/tactus.git
cd tactus
```

**Codex:**

```bash
codex plugin marketplace add .
codex plugin add tactus@tactus
```

**Claude Code:**

```bash
claude plugin marketplace add "$PWD"
claude plugin install tactus@tactus
```

**Antigravity CLI (agy):**

```bash
agy plugin install "$PWD"
```

Start a new session to load the skills. All three hosts read the shared `skills/`
directory through their native plugin entry points. For a development checkout containing
local pools or experiments, use the [tracked snapshot workflow](skills/README.md#install-from-a-development-checkout).
See the [plugin guide](skills/README.md) for updates and migration.

To use native DAW tools, install the MCP extra and register your CLI separately:

```bash
uv tool install --python 3.12 --force "tactus[mcp] @ git+https://github.com/rytho-ai/tactus.git@main"
# Choose your host:
tactus connect --host codex
tactus connect --host claude
tactus connect --host agy
```

Run only the command for each host you use. `tactus connect --host HOST --check`
inspects without changing settings. Registration does not activate a DAW bridge;
follow [DAW setup](docs/daw-bridge.md) to activate REAPER, Live or Bitwig.

## Development and reference

Tactus development takes place in this public repository through feature branches
and pull requests. For an editable local runtime, native build instructions, tests
and supported verification scopes, see [development setup](docs/development.md).
Product direction and interface choices live in [positioning](docs/positioning.md)
and [design](docs/design.md); they do not turn planned behavior into shipped features.

- [Creative examples](skills/examples/README.md) and [synthesis](skills/tactus/references/synth.md)
- [Sample-based devices](skills/tactus/references/devices.md), [DSP](skills/tactus/references/dsp.md) and [physical instruments](skills/tactus/references/instruments.md)
- [Runtime](skills/references/runtime.md), [analysis](docs/analysis.md) and [custom analysis/export](skills/references/project-commands.md)
- [Native plugin authoring](docs/juce/README.md), [REAPER examples](examples/reaper/README.md) and [Ableton examples](examples/ableton/README.md)
- [Visual style and brand assets](design/README.md)
