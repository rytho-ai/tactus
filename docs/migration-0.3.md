# Upgrading Python works to Tactus 0.3.0

Keep a copy of the work and its lockfile. Update imports and the pinned Tactus
version together, regenerate the lockfile, then render to a fresh directory.
Compare the output names, shapes and audio with a known run. Update any local
scripts, saved recipes and Python strings that generate modules.

## Choose a public module

| In 0.2 | In 0.3 | Purpose |
|---|---|---|
| Root `material`, `load_audio`, `load_take`, `load_render` | `sources` | Resolve and load audio |
| `timing`, `devices.steps`, `timemap` | `timing`, `timing.steps`, `timing.timemap` | Schedule events and interpret maps |
| New | [`theory`](../skills/tactus/references/theory.md) | Spell pitches, read chord symbols and derive MIDI keys |
| `synth` except piano | `synth` | Generate signals |
| `devices.sampler`, `devices.multisample`, `devices.pads`, `synth.piano` | `instruments` | Play notes and samples |
| `dsp`, `fx.fit_rms`, `fx.varispeed` | `process` | Transform arrays |
| New | [`native`](../skills/tactus/references/native.md) | Bind trusted shared libraries implementing the Tactus audio ABI |
| Other `fx` functions | `plugin` | Host external effects and instruments |
| `analysis`, `listen.analysis`, `embeddings` | `listen`, with models in `listen.models` | Measure, audition and compare |
| Root `run`, `stage`, `tool` | `runtime` | Execute works and track dependencies |
| Root `excerpt` | `export.excerpt` | Save a verified slice of a completed run. The CLI remains `tactus excerpt`. |
| `export`, `dawproject` | `export` | Write files and read or write DAWproject archives |
| `daw` and direct bridge access | `daw` with `reaper`, `ableton`, `bitwig` | Exchange edits and call native operations |

Import `AudioRef`, `LoadedRender` and `MaterialError` from `tactus.sources`.
Import `InvalidParameters`, `RenderResult`, `RunError` and `ToolError` from
`tactus.runtime`. The entries in `tactus.__all__` are the supported
starting points. Internal modules and bridge support packages can change.

## Migrate a work

A work that used root-level `load_audio`, `dsp.gain` and
`listen.analysis.level.sample_peak` can now use these modules.

```python
from tactus import listen, process, sources

def check(path):
    rate = 48_000
    audio = sources.load_audio(path, rate)
    quieter = process.gain(audio, db=-3)
    return listen.level.sample_peak(quieter, rate)
```

Use `from tactus.timing import steps` for step patterns and
`from tactus.daw import reaper` for native operations. Plugin processing keeps
its chain-first signature, for example `plugin.process(chain, audio, rate)`.
Monitoring filters live under `listen.views`. Use `process` to change a mix.

## CLI and saved data

Keep existing CLI commands, including `tactus listen` and its alias
`tactus analyze`. Keep the `[tool.tactus.analysis]` registration table.
Change Python module paths inside custom registrations if they refer to moved
functions. Built-in callable identities now use the shorter module paths.
Previously saved receipts keep their original paths. Audio layout, excerpt
manifest identifiers, model cache keys and measurement schemas are unchanged
by the namespace move. New renders may recompute source-dependent caches.

## Agent skills

Update the agent plugin separately from the Python package, restart the host
and replace old explicit invocations. Only [tactus](../skills/tactus/SKILL.md)
is eligible for automatic selection. It links to all four explicit specialists.

| Earlier entry | Where to go in 0.3 |
|---|---|
| `compose` | [tactus](../skills/tactus/SKILL.md) for authoring, revision and reusable modules |
| `interactive` | [serve](../skills/serve/SKILL.md) for callable works or [players and visuals](../skills/tactus/references/players.md) for offline export and synchronization |
| `plugin` | [Standalone JUCE guide](juce/README.md) for native authoring. The Python `tactus.plugin` module still hosts built plugins. |
| `listen`, `resources`, `daw` | Same names, now explicitly invoked. The core guide also links to their references. |

For example, in Claude Code use `/tactus:serve` to design an app-facing interface.
Keep the [whole plugin](../skills/README.md) together when installing it.
