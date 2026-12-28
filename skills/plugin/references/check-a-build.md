# Check a native build

Use the [starter sources](../assets/CMakeLists.txt) and
[processor](../assets/Processor.cpp) from the installed skill as an isolated
build and host-loading example. The starter passes input audio through.
Use its own writable project directory and the intended JUCE revision.

```sh
cmake -S . -B build -DJUCE_SOURCE_DIR=/path/to/pinned/JUCE -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release --target AudioPlugin_VST3
```

Locate the built `Audio Study.vst3` in the build output. With the selected
Tactus environment's [Pedalboard host adapter](../../references/packages.md#pedalboard-and-instrument-hosts),
load that exact path and run the pass-through check:

```sh
uv run --locked python - "/path/to/Audio Study.vst3" <<'PY'
import sys

import numpy as np
from pedalboard import load_plugin
from tactus import plugin

rate = 48_000
signal = np.zeros((4_800, 2), dtype=np.float32)
signal[:, 0] = 0.2 * np.sin(np.arange(len(signal)) * (2 * np.pi * 440 / rate))
effect = load_plugin(sys.argv[1])
result = plugin.process(effect, signal, rate, buffer_size=257)
np.testing.assert_array_equal(result, signal)
print("Stereo pass-through is sample-exact.")
PY
```

The right channel stays silent. A custom effect or instrument needs an expected
response derived from its intended behavior.

| Layer | Evidence to record |
| --- | --- |
| Build | JUCE revision, compiler, architecture, format, bundle path and build result. For macOS, the starter verifies its final local signature. |
| Signal | Host and rate, probe input, expected response, actual error/tail, and relevant parameter readback. |
| Native workflow | The target DAW loads the exact build. Exercise the task, save/reopen when relevant, and verify observed state. Use an owned test project. |
| Release | Pin the completed bundle and required data using the [fixed release workflow](../../references/plugin-authoring.md#fixed-releases-and-music-works). |

For validator commands, state compatibility, MIDI edge cases and editor checks,
follow [Verify in the actual host](../../references/plugin-authoring.md#verify-in-the-actual-host).
Report each layer you exercised. A build and offline host probe establish
different behavior from editor, automation, and project migration checks.
