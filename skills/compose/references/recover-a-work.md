# Recover a work

Use `git log` and `git diff OLD..NEW -- PATHS` to explain changes. To audition an old revision,
use `git worktree add --detach PATH COMMIT`, `uv sync --frozen` there, restore its pinned
materials, and render to a new directory outside that temporary worktree. Compare every
output hash before claiming identical reproduction. Check user edits before cleanup and
keep all audio already handed to a listener available after removing the worktree.
When the work pins Tactus by a local path (`tactus init --tactus-path`), put the worktree beside
the work, at the same directory depth: `uv.lock` stores that path relatively, and a worktree at
another depth is refused as an out-of-date lock. A rebuild matches the old audio only while
Tactus and the other packages match the old receipt; the pinned audio is the lasting record.

## Compare the published outputs

Run this from the work after rendering into a new run directory. The comparison
checks every published output name and hash from the two manifests. Tactus
validates the files when it reads the run. A match here is a comparison of the
recorded PCM identities; source, dependencies and original arrays have their own
identities in the receipt and checkpoint.

```sh
uv run --locked python - runs/old runs/rebuilt <<'PY'
import sys
from pathlib import Path
from tactus.render_store import read_published

def identities(path):
    run = read_published(Path(path))
    return run.sample_rate, {name: ref.sha256 for name, ref in run.references.items()}

a, b = map(identities, sys.argv[1:])
if a != b:
    raise SystemExit(f"Different published outputs or sample rates:\n{a}\n{b}")
print("All published outputs and sample rates match.")
PY
```
