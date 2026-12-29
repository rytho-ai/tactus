# Connect Tactus to REAPER, Ableton Live, or Bitwig Studio

Tactus can work with an open REAPER project, Ableton Live Set, or Bitwig Studio project through each DAW's native API. Install the bundled bridge, activate it inside the DAW, and connect your coding agent. One `tactus-mcp` connection can serve all supported DAWs together; any one can be used on its own.

REAPER and Ableton Live pass requests through local files; Bitwig Studio uses a local TCP socket advertised via a local `heartbeat.json`. MCP supplies tools to an existing agent conversation; it does not start another chat app. Tactus does not continuously mirror projects between DAWs. The agent chooses when to inspect, edit, capture, or hand off material.

## Install and connect

First [install Tactus from this repository](../README.md#install) and your chosen coding-agent CLI (Codex, Claude Code or agy). Add the optional MCP dependency to the global CLI installation and register the connection:

```bash
uv tool install --python 3.12 --force "tactus[mcp] @ git+https://github.com/rytho-ai/tactus.git@main"
# Choose the host you use; repeat for additional hosts:
tactus connect --host codex
tactus connect --host claude
tactus connect --host agy
```

Each `connect` command copies bundled bridge scripts into the detected REAPER resource directory, Live User Library and Bitwig Controller Scripts directory. It reports unavailable locations and prints the remaining steps for installed DAWs. You do not need to download scripts separately. If you use Tactus from the checkout's environment instead of a global CLI, run `uv sync --extra mcp` and `uv run tactus connect --host codex`.

Use `tactus connect` without `--host` when you only want the DAW scripts or will configure another MCP host yourself. For manual MCP configuration, run the installed `tactus-mcp` executable without a DAW argument and use the [host configuration example](../skills/daw/references/reaper.md#connect-an-existing-conversation-through-mcp). The Python bridge APIs work without the MCP extra.

## Activate the bridge in each DAW

| DAW | Activate inside the DAW | After updating Tactus |
|---|---|---|
| REAPER | Open **Actions**, choose **ReaScript: Load**, select the printed `TactusMCP.lua` path, then run that Action. Keep the Action running while Tactus works with REAPER; run it again after restarting REAPER. On macOS, while REAPER is closed, `open -a REAPER "<printed path>"` launches REAPER and runs the script in one step. | Rerun `tactus connect`, then stop and rerun the Action. |
| Ableton Live | Restart Live. In **Settings → MIDI** (or **Preferences → Link/Tempo/MIDI**), choose **TactusMCP** in an unused Control Surface slot. Input and Output can stay **None**. | Rerun `tactus connect`, then restart Live. |
| Bitwig Studio | Open **Settings → Controllers → + Add Controller**, select **Tactus → TactusMCP**, and click **Add**. | Rerun `tactus connect`, then restart Bitwig Studio. |

`tactus connect` does not launch a DAW or change a project or Control Surface selection. It backs up installed bridge files before replacing different versions. If you previously used `TactusBridge` in Live or an older Tactus Action in REAPER, follow the [Live migration notes](../skills/daw/references/ableton.md#install-once) or [REAPER migration notes](../skills/daw/references/reaper.md#connect-an-existing-conversation-through-mcp) after the new bridge is active.

## Check the connection

```bash
tactus connect --check --host codex
```

This reports the script installation, Live's active Control Surface and Bitwig's active Controller Script, and the selected host's MCP entry without changing settings. Substitute `claude` or `agy` for `codex`. A script can be installed while its DAW is still inactive. Reload MCP connections or start a new agent session after registering `tactus-mcp`, then ask the agent to call `tactus_connections`. It lists running bridge processes and their current REAPER project tabs, Live Set or Bitwig project. Use `reaper_status`, `ableton_status` or `bitwig_status` to read the intended project before editing it.

You can leave unused DAWs closed. Other connections still work, and a newly started bridge becomes available through the same MCP server. When multiple REAPER instances are open, the agent should choose the reported `connection_id` and `project_id`; these IDs describe the current session, not permanent project names.

## Custom locations and other agent hosts

If Tactus cannot find a DAW's standard folder, pass the actual locations to the installer:

```bash
tactus connect --host codex --reaper-path "/path/to/REAPER resources" --live-library "/path/to/Ableton/User Library"
```

`--bitwig-scripts` names Bitwig's **Controller Scripts** directory.
`--reaper-path` names the REAPER **resource directory**, not its `Scripts` subfolder. `--live-library` names Live's **User Library**, not `Remote Scripts/TactusMCP`. Use the same options with `--check` to inspect those locations first. For a manually configured `tactus-mcp` server, the runtime options are different: `--reaper-path` still names the REAPER resource directory, while `--live-path` names the installed `TactusMCP` directory. `--bitwig-path` names Bitwig's installed `TactusMCP` script directory.

`--host codex`, `--host claude` and `--host agy` register the same Tactus MCP command
using the current Tactus environment's Python, preserving its virtualenv path.
New entries are user-wide: Codex uses its user config, Claude uses `--scope user`,
and agy uses `~/.gemini/config/mcp_config.json`. Existing effective entries are
accepted only when they match; agy workspace entries are also checked for conflicts.
Run from your intended project so workspace-specific settings are visible.

Host results distinguish `configured`, `not_configured` (check only), `conflict`,
`unavailable` (missing CLI or MCP extra) and `error`. Existing mismatched, disabled
or detected tool-filtered entries are preserved for you to inspect. Tool policies
applied elsewhere by a host still require checking the tools available in that session.
`configured` describes registration; it does not prove a running DAW connection.
Codex's explicit empty `enabled_tools = []` hides every tool and is a conflict;
agy's empty `enabledTools` list is unrestricted. These settings are preserved.
A CLI/configuration error or timeout is reported without echoing potentially secret
configuration contents. A successful `add` is inspected again before reporting success. Registration
preserves the CLI's normal tool approval rules. Native `execute` calls still need
host approval; an unattended policy that cannot approve tools can block editing
even when registration, discovery and status reads work.

All three hosts use the same seven tools: `tactus_connections`, `reaper_status`,
`reaper_execute`, `ableton_status`, `ableton_execute`, `bitwig_status`, and
`bitwig_execute`. The configured server must have no DAW selector to expose all three.
Other coding-agent hosts need a manual MCP entry pointing to the installed
`tactus-mcp` executable or the Python environment containing `tactus[mcp]`. See the [MCP configuration example](../skills/daw/references/reaper.md#connect-an-existing-conversation-through-mcp).

## Choose a workflow

- **Use a DAW as a Tactus instrument:** write ordinary Python that calls the [REAPER bridge](../skills/daw/references/reaper.md), [Ableton bridge](../skills/daw/references/ableton.md), or [Bitwig bridge](../skills/daw/references/bitwig.md) and keep the musical decisions in the work.
- **Hand a finished work to a DAW:** render and accept the Tactus work, then use the [REAPER lifecycle example](../examples/reaper/README.md) or [Ableton handoff example](../examples/ableton/README.md) to create native project material.
- **Make music together in an open project:** let the agent inspect the current selection, make a scoped edit through the native API, and audition it in the DAW. The [DAW skill](../skills/daw/SKILL.md) routes these requests to the relevant host guide.

Native scripts run with the DAW's normal scripting access. Use bridge edits on projects you trust, keep normal project backups, and verify the current target before a write. The detailed guides explain each DAW's supported state, Undo behavior, and handoff limits.
