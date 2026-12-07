# Tactus

![Tactus — Produce music with code. Built for agents.](design/assets/tactus-banner.png)

*Arrange, render, analyze, and refine.*

Tactus is a programmable music production runtime for people and agents. It handles
execution and records what produced each result; the author makes the musical decisions.

## Core ideas

- **Code owns the work.** Python source, pinned materials and dependency locks capture
  creative choices; Git records revisions.
- **Compose freely.** Combine builtin synthesis blocks and DSP, existing libraries, VSTs
  and your own functions.
  Choose the timing, routing and arrangement that suit the music.
- **Maintain music as code.** Use functional, modular code with clear interfaces; reveal
  implementation details as needed when reading or revising a work.
- **Listen and iterate.** Render separate candidates, use measurements as observations,
  and preserve the performances you choose.
- **Give the music an interface.** A work can give out its time (bars, sections, loops),
  take a listener's decisions as input and declare where it may switch, so pages, games,
  pictures and live sets can use it. Picture, rules and players stay outside Tactus.

## Install

### CLI and dependencies

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git first.
Tactus requires Python **3.12 or newer**; uv can install it. Git-sourced native dependencies also need
C and C++20 compilers, such as GCC or Clang. The pinned OpenMIRLab Pedalboard fork
also needs Linux audio/graphics development headers; install the
[platform prerequisites](docs/development.md#cli-and-native-build-prerequisites) before syncing.

```bash
git clone --branch main --depth 1 https://github.com/rytho-ai/tactus.git
cd tactus
uv tool install --python 3.12 .
tactus doctor
```

The checkout supplies both the CLI and the agent skills below. Pin a release tag when one is available.
`uv tool install .` builds a tool environment from that source rather than following
later checkout edits. For a work with a pinned Git dependency, see
[fixed-revision installation](skills/references/project-commands.md#install-and-select-a-work).

Use `--python 3.13` to install on Python 3.13, including when sharing a work's
environment with packages that require it. The checkout defaults to 3.12;
this is a development default, not a package compatibility limit.

### Core dependencies

The CLI installation automatically installs these runtime packages:

| Package | Role |
|---|---|
| **NumPy** | Audio arrays, synthesis, mixing and numerical operations |
| **SciPy** | Filters, resampling, FFT and analysis algorithms |
| **SoundFile** | Audio file reading and writing |
| **Numba** | Accelerated numerical kernels for DSP and analysis |
| **Pedalboard** | Audio effects and VST3 hosting |
| **pytimestretch** | Time stretching, pitch shifting and marker-based warping |
| **pyqmdsp** | QM-DSP beat tracking |
| **Mido** | MIDI messages and files |

Each work has its own locked environment. Add further dependencies there with `uv add PACKAGE`;
librosa is optional via `uv add "tactus[librosa]"`, and `tactus serve` needs
`uv add "tactus[serve]"` (FastAPI and uvicorn). External instruments, VST plugins and
sample libraries are installed separately. See [package notes](skills/references/packages.md)
for integration details; [pyproject.toml](pyproject.toml) and `uv.lock` record dependency constraints and pins.

### DAW bridges

Tactus can inspect and edit an open REAPER project, Ableton Live Set or Bitwig Studio project through each
DAW's native API. Start with the [DAW bridge setup guide](docs/daw-bridge.md): it covers
installation, activation inside each DAW, MCP registration, connection checks,
custom paths and updates. The bundled installer supplies the native scripts; one optional
`tactus-mcp` connection can serve all supported DAWs in an existing agent conversation.

The [Bitwig reference](skills/references/bitwig.md),
[REAPER reference](skills/references/reaper.md) and
[Ableton reference](skills/references/ableton.md) cover native editing, instruments,
effects, project handoff and accepted work. Musical choices remain in the agent's
Python or native code. Small interactive edits can be read back and auditioned in the
open DAW before accepting or delivering a result.

### Agent skills

The `tactus` plugin provides **[compose](skills/compose/SKILL.md)** (authoring,
custom DSP and Git versions), **[listen](skills/listen/SKILL.md)** (measurements
and optional audio models), **[daw](skills/daw/SKILL.md)** (native REAPER/Live/Bitwig
operations and handoff), **[interactive](skills/interactive/SKILL.md)** (time maps,
players and synced visuals), **[plugin](skills/plugin/SKILL.md)** (native sound-tool
authoring), and **[resources](skills/resources/SKILL.md)** (external audio and tools).
Install it from this repository root
for your agent host. Run the following commands from a clean checkout root.
For an active development checkout containing local pools or dogfood runs, use the
[tracked snapshot workflow](skills/README.md#install-from-a-development-checkout).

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

Start a new session to load the skills. All three hosts use the single shared
`skills/` directory through their native plugin entry points.
The plugin installation is separate from the Python runtime installation above. See the
[plugin guide](skills/README.md) for skill details and updates.

To use native DAW tools, install the MCP extra and register your CLI separately:

```bash
uv tool install --python 3.12 --force '.[mcp]'  # from the checkout root
# Choose your host:
tactus connect --host codex
tactus connect --host claude
tactus connect --host agy
```

Run only the command for each host you use. `tactus connect --host HOST --check`
inspects without changing settings. Registration does not activate a DAW bridge;
follow [DAW setup](docs/daw-bridge.md) to activate REAPER, Live or Bitwig.

## Your first audio

From the Tactus checkout, create a separate work. These commands work even when
`tactus` is not installed globally or on PATH:

```bash
uv run tactus init ../my-work --tactus-path .
cd ../my-work
uv run tactus doctor
```

Inside the work, prefix the `tactus` commands below with `uv run` if you have not
installed the global CLI. Run Python scripts with `uv run python script.py` so they
use the work's dependencies and interpreter, rather than an unrelated system Python.

Use the [candidate adoption workflow](skills/compose/references/adopt-a-candidate.md) to commit the work's
source and lock before rendering, then preserve and commit the revisions you choose.
`tactus init` requires Git and creates the work's own repository, including inside another
checkout. Commit source after writing it; initialization alone creates no version history.

Save this as `song.py`:

```python
import numpy as np
from tactus import dsp


def render(*, gain=0.2):
    sample_rate = 48_000
    t = np.arange(2 * sample_rate) / sample_rate
    tone = gain * np.sin(2 * np.pi * 220 * t)
    audio = dsp.fade(tone, sample_rate, in_s=0.01, out_s=0.1)
    return {"sample_rate": sample_rate, "outputs": {"mix": audio}}
```

Render it, then try a quieter candidate:

```bash
tactus run song.py --out runs/a
tactus run song.py --out runs/b --params '{"gain": 0.1}'
```

Each output directory must be new. The command returns WAV paths, levels and execution
records; `--brief` prints a short summary instead of every path. Play the WAVs with your audio tools. Parameters let you compare candidates without
editing source; adopt the values you choose in the work's code.

Each run also keeps its original arrays for lossless export and reuse; `render_bytes` in the
result reports their size, which can exceed a gigabyte for a full multi-stem song. Free
candidates you no longer need with `tactus prune runs/b`, or skip saving them for throwaway
candidates with `tactus run ... --no-checkpoint`. See [run results](skills/references/runtime.md#run-results).

## Listen to a section

Extract saved audio without rendering again:

```bash
tactus excerpt runs/a --range 0.5:1.5 --out excerpts/section
# Use an adopted grid of beat times, in seconds relative to runs/a:
tactus excerpt runs/a --beat-grid beats.json --beats 9:17 --out excerpts/phrase
```

Beat points are 1-based; `9:17` spans eight intervals. See
[excerpt contracts](skills/references/runtime.md#listening-to-part-of-a-run) for grid formats
and variable-tempo boundaries.

## Measure and inspect audio

Analyze a file, a saved run or an excerpt without rendering again:

```bash
tactus listen level rms runs/a
tactus listen spectral stft excerpts/section --out analyses --image
```

The second command saves numeric arrays, a JSON record and a labeled SVG heatmap.
Builtin results include a versioned data `schema`: shapes, axes, units, timestamp
positions and missing-value conventions. A schema points to the result's own arrays
rather than copying them, so it stays small however long the input. Time coordinates start at the analyzed
input; excerpt provenance supplies the mapping back to its source run.
Custom analyses can use the same public schema helpers. Numeric results remain
authoritative; basic images help locate regions to inspect, and annotation workflows
belong to downstream tools. See [analysis](docs/analysis.md) for the contract and examples.

Known-note pitch checks and pYIN live in `tactus.listen.analysis.pitch`. Learned models
are optional: use `tactus init DIR --models` for a new work, or follow the
[model installation and capability reference](skills/listen/references/models.md)
for an existing work. Models expose embeddings, classification or time localization;
their scores are observations rather than musical-quality verdicts. Plain Tactus does
not install model packages or download checkpoints. The legacy `analyze` command and
`tactus.analysis` imports remain available.


## Music that other code uses

A work can return its time structure beside its audio, computed by the same code. Positions
are integer frames of an output: bar lines in `grid`, author-named `lanes` (sections, lyrics,
cues) and `segments` a player can loop or leave:

```python
from tactus.timing import Clock

clock = Clock(sample_rate=48_000, tempo=120)
return {"sample_rate": 48_000, "outputs": {"mix": mix},
        "map": {"outputs": {"mix": {"grid": clock.grid(1, 4),
                                    "lanes": {"words": {"kind": "spans", "items": words}}}}}}
```

The run saves it as `map.json` beside the audio. From there:

```bash
tactus run song.py --out runs/b --param-file route=route.json   # a performance as input
tactus export web runs/b --codec flac --out delivery/web          # browser audio + bundle.json with the map
tactus export srt runs/b --output mix --lane words --out delivery/subs
tactus export curves runs/b --fps 30 --out delivery/curves        # levels and bars per video frame
tactus export web runs/b --codec flac --out delivery/web --replace --brief  # redeliver in place, short output
tactus analyze join seams runs/b --at-s '[2.0, 4.0]' --reference-s '[0.5, 1.0, 1.5]'
tactus serve song.py --static player --out runs/serve --port 4300  # the page and a local API for the work
```

A work rejects an invalid performance with `tactus.InvalidParameters`. `tactus serve` keeps the
work loaded and answers `POST /v1/render` with an ordinary receipted run per request, its files
served over HTTP and, with `deliver`, browser audio and `bundle.json`; `--static` serves the
page from the same origin, and `GET /v1/work` describes the work. The `join`
analyses measure loop wraps and switch points against ordinary bar lines; they report numbers,
and the work decides what counts as a click. See the [interactive skill](skills/interactive/SKILL.md),
[the time map](skills/references/runtime.md#the-time-map-optional),
[delivering with the map](skills/references/project-commands.md#delivering-with-the-map-web-srt-curves)
and [`tactus serve`](skills/references/serve.md).

## Pictures that follow the music

Tactus does not draw pictures; it gives out the music's time, and the picture reads it. A video
takes bars, sections and levels per frame from `export curves` and words from `export srt`; a
page that plays takes the map from `export web` and keeps time with the audio clock. For a
finished recording, make a small work that loads it as a material, fits its beats with
`tactus.timing.fit_tempo` and returns a map, so the timing still lives in one place. Timing
that arrives in seconds (draft lyrics from subtitles, editor labels, cues) becomes map
positions with `tactus.timemap.from_seconds`.
The [interactive skill](skills/interactive/SKILL.md) asks what happens in the picture and how it is filmed,
renders every frame as a function of the song's time, measures sync in the encoded file, and
suggests (does not require) five kinds of tool: Blender, three.js, a GLSL shader, anime.js
and HyperFrames. How good a film is (research, references, storyboard, review and revision)
is a film workflow outside Tactus.

## Go further

- [Creative examples](skills/examples/README.md): custom effects, library combinations, analysis-driven time warping and synthesized instruments.
- [Native audio plugins](skills/plugin/SKILL.md): independent JUCE projects, visual/interaction design, adaptable native editor examples, official API lookup, validation and fixed-release hosting in Tactus or a DAW.
- [Runtime reference](skills/references/runtime.md): materials, rendering, time maps, excerpts and saved takes.
- [Interactive works](skills/interactive/SKILL.md): maps, performances as input, rendering on request, checked joins and delivery.
- [Pictures that follow the music](skills/interactive/SKILL.md): videos, playing pages and live visuals timed from a run.
- [Reuse saved renders](skills/references/runtime.md#reuse-saved-render-outputs): load selected original arrays with one pinned ref.
- [DAW workflow](docs/daw-workflow.md): handoff, live track insertion, adoption and explicit protection of accepted DAW edits.
- [DAWproject exchange](docs/dawproject.md): export saved run audio or explicitly exchange audio, MIDI, tempo, meter and markers.
- [DAW bridge setup](docs/daw-bridge.md): install, activate and check the REAPER/Live/Bitwig connection in an existing agent conversation.
- [REAPER bridge](skills/references/reaper.md): read live state, borrow native instruments/effects, co-work, capture accepted projects for pinned rebuild/replay, and hand off native state or saved stems. Python use has no MCP dependency; an optional MCP entry serves existing agent conversations. See the [lifecycle example](examples/reaper/README.md).
- [Ableton bridge](skills/references/ableton.md): native Python and optional two-tool MCP access; real-time Max audio, saved native handoff, guarded MIDI co-work, and pinned project/media rebuild/replay. See [Ableton workflows and coverage](examples/ableton/README.md).
- [Physical synthesis](skills/references/instruments.md): `synth.piano` (grand/felt, pedals), with no external sound assets.
- [Devices](skills/references/devices.md) (sampler, multisample, pads, step sequencer), [synthesis](skills/references/synth.md), [DSP](skills/references/dsp.md), [analysis](docs/analysis.md) and [custom analysis/export](skills/references/project-commands.md).
- [Visual style, tokens and brand assets](design/README.md). Listening and review tooling is developed independently from this runtime consolidation.
- [Product principles](docs/positioning.md), [current design](docs/design.md) and [development setup](docs/development.md).
