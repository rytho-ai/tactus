---
name: daw
description: Exchange DAW projects, adopt edits or operate REAPER, Ableton Live and Bitwig Studio from Tactus. Use for file handoff, live bridges and Tactus MCP.
disable-model-invocation: true
---

# Work with a DAW

Use `tactus.daw` and `tactus.export` for the unified cross-DAW workflow (**handoff**, **push**, **adopt**, and **auto-overrides**), and use each host's native bridge for deeper host-specific edits (devices, routing, VSTs, Max for Live).

Choose a mode before connecting. A file handoff can stay offline. Using a DAW
as an instrument requires its running bridge. For live collaboration, inspect
the current project and selection, make the requested edit and read back the
result. Use the [first-read guide](references/first-read.md) before a live write.

## Choose the operation

- **Offline delivery.** Use `tactus export dawproject runs/a --out exports/song`
  or the [project exchange examples](references/exchange.md). Verify the
  exported tracks and timing before delivery.
- **Connect a host.** Check `tactus connect --check` first. When setup is
  requested, `tactus connect` installs bridges and `tactus connect --host codex`
  also registers Tactus MCP. Choose the actual host and enable its DAW bridge.
- **Live transfer or revision.** See [push, adopt and overrides](references/exchange.md)
  for moving material between code and a running project. Preserve any accepted
  override explicitly before sharing a work.

## Host-specific native operations

When you need native device/parameter/routing edits beyond `handoff`/`push`/`adopt`, read the host reference:

- **REAPER** ([reaper.md](references/reaper.md)): Host Python sends Lua to `reaper.*`; `resource_path` is REAPER's resource directory. FX helper values are normalized `0..1`.
- **Ableton Live** ([ableton.md](references/ableton.md)): Host Python sends Python to Live's embedded interpreter (`bridge_path` = `TactusMCP`). Device values use native parameter scales; supports Max for Live and VSTs.
- **Bitwig Studio** ([bitwig.md](references/bitwig.md)): Host Python sends JavaScript (Controller API v25) over localhost TCP to `TactusMCP.control.js`. All `host.create*` handles are pre-declared in `init()`; mutations settle asynchronously (~100–400 ms) with per-step Undo only; real-time audio capture uses `bitwig_support.audio.capture_master`.
- **Unfamiliar host APIs:** Read [Read native DAW API documentation](references/daw-api.md) and verify installed availability through the bridge's `execute` entry.

## Safety & delivery boundaries

- Compute music/data in host Python and pass explicit arguments into short native calls; keep the person's open project and unsaved work intact.
- Deliver final audio only from a `tactus run` directory with its receipt ([Tactus](../tactus/SKILL.md)). Native replies and saved DAW projects are not render receipts. Report native readback separately from what you actually listened to.
