# Semantic audio models (`tactus.listen.models`)

## Choose a model for the question

| Question | Start with | Also consider |
|---|---|---|
| Match music clips to text descriptions | `Clap(model_id=CLAP_MUSIC_MODEL)` | `Clap2()` (second space), `Clap()` (SFX), `MuQMuLan()` (`tactus[muq]`), `Figma()` |
| Non-English prompt or spoken narration | `GLAP()` (`embed_text(..., language="zho_Hant")`) | English descriptions align best |
| Find similar samples / cluster a folder | `Clap(model_id=CLAP_MUSIC_MODEL)` | `MERT()` / `MuQ()` (audio-only) |
| Coarse AudioSet sound tags | `EfficientAT("mn04")` (small CPU option) | `AST()`, `PANNs()`, `BEATs()` |
| Match a chosen property of a reference | `TPClap(profile="mtt")` (`embed_conditioned`) | Compare against plain `embed_audio` in same profile |
| Steer query toward/away from a concept | `SparseSteering` + `MuQMuLan()` (`tactus[muq]`) | Keep original & reconstruction baselines |
| Locate when a described event occurs | `FineLAP()` (0.16 s bins) | `WSTAG()` (0.04 s bins) |

## Runnable intended-vs-failure comparison

```python
from tactus.listen.models import CLAP_MUSIC_MODEL, Clap, require_same_space

model = Clap(model_id=CLAP_MUSIC_MODEL).load()  # reuse one loaded instance across calls
a_res = model.embed_audio([clip_a, clip_b], sample_rate=sr)
t_res = model.embed_text(["warm analog bass", "harsh plastic synth"])
require_same_space(a_res, t_res)

scores = a_res["embeddings"] @ t_res["embeddings"].T  # (n_clips, n_texts) cosine similarity
```

## Rules that keep model results honest

- **Never compare vectors across different checkpoints:** Call `require_same_space(a, b)` — equal dimensions do not mean comparable spaces.
- **Level-match candidates first** and score the same musical span; retain the literal intended and avoided descriptions, model identity and gains. Similarity gaps are model/input dependent; they cannot approve or reject musical quality.
- **Do not trust AudioSet tags on short one-shots:** Classifiers zero-pad to 10 s; join classifier columns by `label_ids`, not positional index.
- **Reuse instances & save provenance:** Keep `model` alive across clips and retain the returned `model` / `method` metadata. Full checkpoint list and licenses: [Model interfaces](models.md).
