# Find the live edit target

Reuse the host and connection established by the user. Start at discovery when
the bridge, project or selection is new. Each step answers a separate question.

1. **Find a ready process.** Call Tactus MCP `tactus_connections` with `{}`. Use
   the requested host's row and its `projects` entries. On REAPER, confirm which
   tab is active; on Live the project is the current Set. When several candidates
   remain, resolve the intended project before writing.
2. **Read that project.** For a ready row with `guarded: true`, pass its
   `connection_id` and the selected project's `project_id` to status. These are
   runtime IDs and can expire when a project reopens. A legacy unguarded queue
   can use no-ID status when it is the sole connection for that host. If you need
   explicit guards, follow that host's bridge update instructions.
3. **Read the edit scope.** For REAPER, use `reaper_status` for the live selection
   and the scoped helpers for target notes or FX. For Live, start with
   `ableton_status` at `scope="summary"`, then use `"notes"` for MIDI selection or
   `"device"` with the actual track and device IDs. Request `"project"` when the
   work needs a full lifecycle snapshot. Live's detail clip and selected note IDs
   do not establish an Arrangement time selection.
   For Bitwig use `bitwig_status` with `summary`, `device` or `notes` after discovery;
   use only pre-declared Controller API handles and wait for observer settlement.

For example, a guarded Live note read uses this payload with `ableton_status`.
Copy the two IDs from discovery:

```json
{"connection_id":"CONNECTION_ID","project_id":"PROJECT_ID","scope":"notes"}
```

For a guarded REAPER selection read, use `reaper_status` with just the two IDs.
Consult [REAPER selection and note edits](../../references/reaper.md#co-work-in-the-live-project),
[REAPER parameter edits](../../references/reaper.md#quick-parameter-edits) or
[Live shared reads](../../references/ableton.md#shared-reads-and-observed-changes) for
the specific edit.

## Diagnose a missing or stale target

| Observation | Next action |
| --- | --- |
| The discovery tool is absent | Check the agent host's [Tactus MCP setup](../../references/reaper.md#connect-an-existing-conversation-through-mcp). |
| Discovery returns `{"connections":[]}` or an unavailable row | Call the status tool for the intended host and read its setup reason. `tactus connect --check` reads the installation paths without changing them. If the files are installed, activate the bridge in [REAPER](../../references/reaper.md#start-the-bridge) or [Live](../../references/ableton.md#install-once), or add the [Bitwig Controller Script](../../references/bitwig.md#install-once), then discover again. |
| The tab, Set or selected notes changed | Read the current project and selection again. Rebuild the edit from the new readback if it still matches the request. |
| An edit times out or returns a native error | Inspect the actual target and any late reply. The edit can have partially applied or still be running. Retry only what the observed state shows is still needed. |

Use the host's actual values or notes as evidence after a successful edit.
Installation paths, readiness, target state and audible verification each
support a different claim.
