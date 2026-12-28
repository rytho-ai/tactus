---
name: plugin
description: Create, compile, validate, and adopt standalone native JUCE/C++ audio effects or MIDI instruments (VST3, AU, Standalone). Use for authoring native plugins, parameters, editors, state migration, CMake builds, pluginval checks, and adopting pinned builds in Tactus works.
---

# Author a Native Audio Plugin (JUCE / C++)

Build native plugins as independent JUCE/C++ projects — never coupled to one song's files or Python runtime. Music works consume an immutable built release via `tactus material add` + `tool()`.

## 1. Scaffold & build with CMake

Copy the minimal transparent starter from [CMakeLists.txt](assets/CMakeLists.txt) and [Processor.cpp](assets/Processor.cpp) into a new project directory, update its plugin ID/name/buses/parameters, pin a JUCE checkout, and build:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DJUCE_SOURCE_DIR=/path/to/JUCE
cmake --build build --config Release --parallel
```

- Built artifacts appear under `build/<Target>_artefacts/Release/{VST3,AU,Standalone}/`.
- Never rebuild a bundle while a DAW host currently has it loaded.
- Full JUCE API lookup and host/signing details: [Authoring and hosting](../references/plugin-authoring.md).

## 2. Host contract & editor discipline

- **Parameters & state:** Assign stable parameter IDs, units, ranges, and defaults. Preserve existing IDs/order; append new parameters with explicit old-state migration.
- **Realtime safety:** Keep audio/MIDI processing independent of editor lifetime. Allocate memory in `prepareToPlay`, handle variable/empty blocks, and keep file I/O, locks, and GUI work off the audio thread.
- **Custom editor:** Design controls around the audible task first ([Plugin design](../references/plugin-design.md)), then follow [JUCE editors](../references/plugin-ui.md) for implementation and live-host screenshot/interaction checks.

## 3. Verify offline and in a real host

```bash
# Offline host validation (adjust strictness 1..10 as appropriate)
pluginval --strictness-level 5 --validate build/MyPlugin_artefacts/Release/VST3/MyPlugin.vst3
```

1. **Offline signal/MIDI check:** Run the starter build + impulse/tone check in [Check a native build](references/check-a-build.md) (or test via Pedalboard in an isolated Python subprocess).
2. **Real host check:** Load the built binary in REAPER, Ableton Live, or Bitwig via [daw](../daw/SKILL.md); test parameter changes, save/reopen, and editor UI. On macOS, verify codesigning after bundle generation.

## 4. Freeze & adopt in a Tactus music work

Copy the verified release bundle into an immutable release folder (with its source commit & build info), pin it as a tree material, and load it through `tool()` + `tactus.plugin`:

```bash
tactus material add releases/MyPlugin-0.1.0/
# returns e.g. tree:sha256:<hex>
```

```python
from pedalboard import load_plugin
from tactus import plugin
from tactus.sources import material
from tactus.runtime import tool

bundle = material("tree:sha256:<hex>") / "MyPlugin.vst3"
effect = load_plugin(str(tool(str(bundle))))
plugin.set_param(effect, "gain_db", -3.0)
wet = plugin.process(effect, audio, sample_rate=48_000, tail_seconds=0.5)
```

Keep native build deliverables separate from the music work's audio/receipts ([compose](../compose/SKILL.md)).
