# Compose audio perception in Python

Tactus supplies optional CPU models behind composable capabilities: `AudioEncoder` (audio
embeddings), `AudioTextEncoder` (audio and text in one space) and `AudioClassifier`
(scores over a fixed label set). These examples compose them with NumPy and ordinary
measurements; copy and edit the recipes instead of treating them as a
fixed vocabulary of tasks. They do not generate captions or judge musical quality.

`ConditionedAudioEncoder` adds reference-plus-question queries (`TPClap`), while
`AudioLocalizer` returns phrase-conditioned time scores/events (`FineLAP`, `WSTAG`). These
are separate capabilities, not fixed-label classification or a new model registry.

From the Tactus checkout:

```bash
uv sync --extra models
uv run --extra models python examples/audio-models/run.py --help
uv run --extra models python examples/audio-models/run.py rank samples/*.wav \
  --query "a dry snare drum hit" --cache /tmp/tactus-features --out ranking.json
uv run --extra models python examples/audio-models/run.py compare candidate.wav ref-a.wav ref-b.wav \
  --cache /tmp/tactus-features --out comparison.json
uv run --extra models python examples/audio-models/run.py describe sample.wav \
  --query "a snare drum hit" --query "a closed hi hat" --query "a bass drum hit" \
  --cache /tmp/tactus-features --out description.json
uv run --extra models python examples/audio-models/run.py scan samples/*.wav \
  --cache /tmp/tactus-features --out scan.json
```

Use your own files. The first inference downloads the chosen checkpoint's pinned
weights (about 1.1 GB for the default CLAP and AST) to the Hugging Face cache; nothing is uploaded. Later use `--offline` to
forbid downloads. `--out` must be new. Results include arrays, model/method metadata,
the source file hashes and observations; they are example JSON, not render receipts.
The CLI decodes/resamples files to 48 kHz and sets four Torch threads by default.
The library does not change process-wide thread settings. For a separate work,
install with `uv add "tactus[models]"` and copy the recipes there (`tactus[muq]`
when a recipe uses MuQ, MuQ-MuLan or Sparse steering).
The checkout selects PyTorch's CPU wheel index on Linux/Windows. uv source settings
are project-local: a separate Linux work should also configure its Torch source
using the official [uv PyTorch guide](https://docs.astral.sh/uv/guides/integration/pytorch/)
to avoid downloading unused CUDA dependencies. Model inference has been exercised
on macOS arm64 and Linux x64; other platforms still need real model validation.

## Run through tactus listen

The same editable functions can run through Tactus's existing project-analysis
mechanism. From the repository root:

```bash
cd examples/audio-models
uv sync --locked --python 3.12
uv run tactus listen models vectors --help
uv run tactus listen models vectors /absolute/path/sample.wav --offline --out measurements/vectors
uv run tactus listen models rank /absolute/path/sample.wav \
  --descriptions '["a dry snare drum", "warm piano chords"]' --out measurements/ranking
uv run tactus listen models describe /absolute/path/sample.wav \
  --descriptions '["a dry snare drum", "warm piano chords"]' --out measurements/description
```

Download the selected pinned models first for `--offline`, or omit that flag to
allow their first download. The example registration belongs to this project's
[pyproject.toml](pyproject.toml); it does not add builtin commands to every work.
[vectors, compare, rank and describe](model_analyses.py) are ordinary functions you
can edit, backed by the existing [recipes](recipes.py). Copy both Python files and
the desired `[tool.tactus.analysis]` entries into another Tactus work; install
`tactus[models]` there, or `tactus[muq]` to offer the MuQ/MuQ-MuLan encoder choices
as this example does. `models.rank` ranks the supplied descriptions separately for each analyzed input.
Folder-wide candidate ranking remains available through `run.py rank` or the
`rank_samples` recipe; listen's existing one-report-per-input behavior is unchanged.
The model names accepted by these wrappers are editable example choices, not a
runtime-wide registry. Encoder names are `clap`, `clap-music`, `clap2` (M), `clap2-xxs`, `clap2-xs`, `clap2-s`,
`clap2-m`, `clap2-l`, `mert`, `mert-330m`, `muq`, `muq-mulan`, `glap`, `msclap`, `tpclap-mtt` and `tpclap-nsynth`; classifier names are `ast`, `ast-16-16` and `distil-ast`.
Text ranking/description needs `clap`, `clap-music`, a `clap2` choice, `muq-mulan`, `glap`, `msclap` or a `tpclap` choice, because MERT/MuQ
provide audio-only features. Instances are reused within one process; vector caching is opt-in via `--cache-dir`, weights via `--model-dir`.

Comparisons use an immutable reference material so listen records that extra input:

```bash
uv run tactus material add /absolute/path/reference.wav
# Use the returned sha256 ref below.
uv run tactus listen models compare /absolute/path/candidate.wav \
  --reference sha256:YOUR_RETURNED_DIGEST --out measurements/comparison
```

Each output destination must be new. `listen` decodes the primary file or run,
records effective parameters, input/source/config/lock identities and declared
materials, and saves nested numerical arrays in NPZ attachments beside `result.json`.
The functions return model revision/method, reference ref and literal descriptions;
analysis execution does not infer undeclared inputs or turn scores into confidence.
No custom result schema is fabricated: add declarations if your edited result needs
machine-readable coordinate semantics.

## Encoding, similarity and search

`listen.models` owns encoding/classification and model lifecycle. Similarity is
math over the returned vectors; retrieval ranks a candidate collection. These
editable recipes use NumPy for the latter operations. A vector index/database adds
persistence, updates, filtering or search acceleration and is a separate concern;
this example does not install one. `semantic search` describes a meaning-oriented
use, while vector search describes a numeric retrieval mechanism. Neither name
replaces the model's actual feature definition or validates retrieval quality.

## Direct building blocks

```python
from tactus.listen.models import AST, Clap

encoder = Clap(cache_dir=".features")  # Construction does not load a model.
audio = encoder.embed_audio(clips, sample_rate, batch_size=4)
text = encoder.embed_text(["a dry snare drum hit", "a closed hi hat"])
scores = audio["embeddings"] @ text["embeddings"].T

classifier = AST(cache_dir=".features")
tags = classifier.classify_audio(clips, sample_rate, batch_size=8)
```

| Model | Capabilities | Native rate | Weights |
|---|---|---|---|
| `Clap()` (LAION general) | AudioEncoder, AudioTextEncoder | 48 kHz | ~776 MB, Apache-2.0 |
| `Clap(model_id=CLAP_MUSIC_MODEL)` (LAION music, corrected conversion) | AudioEncoder, AudioTextEncoder | 48 kHz | ~776 MB, Apache-2.0 |
| `Clap2()` (M; XXS/XS/S/L also available) | AudioEncoder, AudioTextEncoder | 32 kHz | 109 MB–1.36 GB, Apache-2.0 |
| `Figma()` (FIGMA) | AudioEncoder, AudioTextEncoder | 24 kHz | ~3.84 GB, CC-BY-NC-4.0 checkpoint; MIT package |
| `MSClap()` (Microsoft 2023) | AudioEncoder, AudioTextEncoder | 44.1 kHz | MS-PL checkpoint; MIT package |
| `TPClap(profile="mtt" / "nsynth")` | AudioEncoder, AudioTextEncoder, ConditionedAudioEncoder | 16 kHz | Apache-2.0 checkpoint/package; separate assets |
| `FineLAP()` | AudioLocalizer | Native frontend | MIT-tagged HF assets; see package provenance |
| `WSTAG()` | AudioLocalizer | 32 kHz | Small w2vmean checkpoint; Apache-2.0 |
| `AST()` (MIT 10-10) | AudioClassifier | 16 kHz | ~346 MB, BSD-3-Clause |
| `AST(model_id=AST_16_16_MODEL)` (MIT 16-16) | AudioClassifier | 16 kHz | ~344 MB, BSD-3-Clause |
| `AST(model_id=DISTIL_AST_MODEL)` (bookbot, 6 layers) | AudioClassifier | 16 kHz | ~176 MB, Apache-2.0 |
| `EfficientAT("mn04")` / `EfficientAT("mn10")` | AudioClassifier | 32 kHz | ~4 / 20 MB, author release, license not stated |
| `PANNs()` (Cnn14) | AudioClassifier | 32 kHz | ~327 MB, official Zenodo, CC BY 4.0 |
| `BEATs()` (AS2M cpt2) | AudioClassifier | 16 kHz | ~363 MB, third-party mirror, license unspecified |
| `MERT()` (95M) | AudioEncoder | 24 kHz | ~378 MB, CC-BY-NC-4.0 |
| `MERT(model_id=MERT_330M_MODEL)` | AudioEncoder | 24 kHz | ~1.26 GB, CC-BY-NC-4.0 |
| `MuQ()` | AudioEncoder | 24 kHz | ~1.33 GB, CC-BY-NC-4.0 |
| `MuQMuLan()` | AudioEncoder, AudioTextEncoder | 24 kHz | ~2.65 GB, CC-BY-NC-4.0 |
| `GLAP()` (Xiaomi) | AudioEncoder, AudioTextEncoder | 16 kHz | ~3.42 GB, Apache-2.0 |

All listed checkpoints use pinned revisions; the constants come from `tactus.listen.models`. Each CLAP
checkpoint is its own `space`, and AST checkpoints give different observations even
for the same label. `CLAP_MUSIC_MODEL` selects `openmirlab/larger_clap_music`, a corrected conversion of
LAION's original training checkpoint. Tactus rejects `laion/larger_clap_music` because
that Hub copy has untrained projection heads; use the exported constant and its pinned
revision rather than substituting the similarly named checkpoint. The
distilled AST is a third-party model. `torchaudio` in the extra gives AST its native
Kaldi filterbank; without it Transformers falls back to a slower numpy approximation.
EfficientAT, PANNs and BEATs run through the public openmirlab inference packages
(`efficientat-infer`, `panns-infer`, `beats-audioset-infer`), pinned to Git commits in
the `models` extra; each package downloads and SHA-256-verifies its own checkpoint
into `model_dir`. Tactus zero-pads every window to 10 s (native short inputs saturate
mn10) and checks the label order each package returns; BEATs' columns follow its
checkpoint, not the AudioSet CSV. BEATs weights come from a third-party mirror that
cannot be verified against Microsoft's file.
GLAP is trained mostly on speech plus sound: it can match narration by what is said,
and `embed_text(texts, language="zho_Hant")` accepts NLLB language codes (English
`eng_Latn` by default), but it saw little music and its cross-language alignment for
sound descriptions is weaker than English. The example's `glap` choice uses English.

Capabilities are structural: any object with `classify_audio` returning the same keys
works in the classifier recipes, and likewise for the encoders.

`clips` is a list of floating-point arrays at the same sample rate; each array uses
`(frames,)` or `(frames, channels)`. A single array is accepted too. Channels are
averaged to mono, without gain normalization or clipping. `embed_audio` returns one
unit float32 vector per input, shape `(inputs, dimensions)`, in input order. A single
array always returns one row. Long audio is internally sliced into complete native
windows (including the tail), averaged by actual duration, then normalized; callers
can use the vectors directly. The policy is recorded in `method`. A zero pooled
direction raises an error rather than fabricating a vector.

Advanced `embed_windows(clips, sample_rate, window_s=10, hop_s=5)` returns the former
window-level view: vectors plus each window's input index and actual source span.
Use it for custom pooling or temporal matching. CLAP's window method accepts
`padding="repeatpad"` or `"pad"`; AST classification keeps its window-level scores.

CLAP's normalized vectors share one checkpoint's audio/text coordinate space. Do
not mix model IDs/revisions or assume matching dimensions imply matching spaces.
A classifier returns `scores` (windows, labels), `labels`, `label_ids` (AudioSet
MIDs), `windows`, `input_count`, `inputs`, `model` and `method` (`score:
"independent_sigmoid"`, `calibrated: False`, `padding`, ...). Columns follow the
checkpoint's native order; when combining classifiers, join by `label_ids`, never by
column index. Scores need not sum to
one, are not calibrated probabilities, and are not comparable as confidences between
models even for the same label. A score cannot establish recording provenance, sound
quality or a precise event boundary.

## CLAP2 alongside CLAP

CLAP2 uses the same public calls as CLAP, with separate pinned spaces:

```python
from tactus.listen.models import Clap2, CLAP2_XXS_MODEL, require_same_space

encoder = Clap2(cache_dir=".features")  # Medium, 640-D.
fast = Clap2(model_id=CLAP2_XXS_MODEL)    # XXS, 224-D.
audio = encoder.embed_audio(clips, sample_rate)
text = encoder.embed_text(["A dusty piano loop.", "A drum loop plays a rhythm."])
require_same_space(audio, text)
scores = audio["embeddings"] @ text["embeddings"].T
```

The `CLAP2_XS_MODEL`, `CLAP2_SMALL_MODEL`, `CLAP2_MODEL` and `CLAP2_LARGE_MODEL`
constants select XS/S/M/L (320/512/640/960-D). Each size has its own immutable
revision in `PINNED_CLAP2_REVISIONS`. Keep separate indexes for CLAP and each CLAP2
checkpoint; their vectors cannot be mixed. Original CLAP defaults are unchanged.

CLAP2 uses the official OpenCLIP loader (`open_clip_torch>=4.2.1`, in `tactus[models]`),
with config, safetensors and tiktoken files resolved from a pinned local snapshot.
Inference runs on CPU/float32. Audio is downmixed/resampled to 32 kHz, then native
128-bin mel patches. Short input retains its duration: only clips below 1024 samples
are zero-padded to that minimum and the last mel patch is completed. Long input is
fully covered by <=30 s windows and duration-weighted pooling; `embed_windows` defaults
to 30 s and accepts smaller windows/hops. Each window/text runs alone to preserve
batch independence; `batch_size` groups cache work. Literal text is primarily English
and truncates at 256 tokens. There is no fixed AudioSet output, hidden prompt ensemble,
score centering, or calibrated probability. Retrieval quality depends on your material.

From this example directory, use the existing project CLI:

```bash
uv run tactus listen models rank /absolute/path/loop.wav --encoder clap2 \
  --descriptions '["A dusty piano loop.", "A drum loop plays a rhythm."]' \
  --out measurements/clap2-rank
```

Omit `--offline` for the first download; later add it with the same weights cache.
`vectors`, `compare` and `describe` accept the same encoder choices. The standalone
`run.py` demonstration keeps its original CLAP defaults.
See the [official CLAP2 quickstart](https://github.com/LAION-AI/clap2#quickstart).

## MS-CLAP, TP-CLAP and FineLAP

These are pinned Git dependencies in `tactus[models]`. FineLAP reads WAV/FLAC
through the package's SoundFile frontend; no TorchCodec or system FFmpeg is needed
for these inputs. `tactus[finelap]` remains a compatibility alias for `models`.
No model implementation is
copied into Tactus. The packages own verified asset revisions/hashes, native math,
and offline loading. Tactus uses CPU/float32 and retains package commit plus all
asset identities in `model`. Construction stays lazy. Existing CLAP defaults stay
unchanged; each encoder/profile needs its own index/space.

```python
from tactus.listen.models import MSClap, TPClap, FineLAP, require_same_space

ms = MSClap(model_dir=".models", cache_dir=".features")
audio = ms.embed_audio(clips, sample_rate)
text = ms.embed_text(["A warm lo-fi piano loop."])
require_same_space(audio, text)
cosine = audio["embeddings"] @ text["embeddings"].T

tp = TPClap(profile="mtt", model_dir=".models", cache_dir=".features")
query = tp.embed_conditioned(reference_audio, sample_rate, "What instrument is playing?")
candidates = tp.embed_audio(clips, sample_rate)  # PLAIN, not conditioned candidates.
require_same_space(query, candidates)
conditioned_cosine = query["embeddings"] @ candidates["embeddings"].T

locator = FineLAP(model_dir=".models")
track = locator.localize("recording.wav", ["A siren sounds."])  # Frames only.
events = locator.localize_audio(audio_array, sample_rate, ["A siren sounds."], threshold=0.5)
```

`MSClap` and both `TPClap` profiles return 1024-D unit vectors. MS-CLAP uses
44.1 kHz/7 s, TP-CLAP uses 16 kHz/10 s (`mtt`, default) or 4 s (`nsynth`).
Audio is channel-averaged and resampled; every short/tail window repeats to its
native context, with original spans and duration weighting preserved. No random
crops, peak normalization or clipping. `embed_windows` exposes native window rows.
Each audio/text forward runs independently; batch_size groups cache work. MS-CLAP
rejects prompts over its 77-token GPT-2 context (including native end marker).
TP-CLAP preserves native BERT tokenization (512-token model context); no automatic
truncation is added. Scores from Tactus dot products are cosine, not the MS package's
learned-scale logits. Neither is a calibrated probability.

`TPClap.embed_conditioned` accepts one string to broadcast or exactly one literal
prompt per input. It pools complete windows like `embed_audio`; advanced
`embed_conditioned_windows` retains spans. Questions participate in cache keys and
are returned as `prompts`. Compare conditioned queries with ordinary candidate
vectors from the same profile. Neither profile is the default Tactus encoder, and
conditioned retrieval usefulness on production loops remains unvalidated.
`recipes.rank_conditioned` is editable ordinary Python for collection ranking.

FineLAP is an `AudioLocalizer`, not an encoder or fixed-label classifier. `localize`
accepts WAV/FLAC paths; `localize_audio` adapts one Tactus array through a temporary
mono float WAV at the source rate. The package alone resamples and handles long
files: 10 s windows every 8 s, nominal 0.16 s bins, max score across overlapping bins.
Native `frames`, `events`, `window_starts`, checkpoint revision, half-open intervals,
score meaning and nominal time meaning are preserved. Times refer to the analyzed
input (including when it is an excerpt). No events are produced without an explicit
threshold; thresholded endpoints are approximate bin boundaries, not precise onsets.
FineLAP has no global embedding/index or derived feature cache; only `model_dir`
and shared download/load/unload/is_loaded lifecycle. Sessions are serialized by callers.

From this example project, save ordinary analyses with input/source attribution:

```bash
uv run tactus listen models rank loop.wav --encoder msclap \
  --descriptions '["A warm lo-fi piano loop."]' --out measurements/msclap
# Import the reference first and use its returned sha256 ref:
uv run tactus material add reference.wav
uv run tactus listen models conditioned candidate.wav --encoder tpclap-mtt \
  --reference sha256:YOUR_RETURNED_DIGEST --prompt "What instrument is playing?" \
  --out measurements/conditioned
uv run tactus listen models localize recording.wav --phrases '["A siren sounds."]' \
  --out measurements/localization
# Add --threshold 0.5 only when you want threshold-derived events.
```

For first use allow downloads; add `--offline` after prefetching the same model_dir.
`download()` delegates to package hash-verifying resolvers without loading weights.
The three direct Git dependencies carry immutable commits in wheel metadata, so
new works inherit them without manually adding uv source overrides.

Package documentation and provenance: [msclap-infer](https://github.com/openmirlab/msclap-infer),
[tpclap-infer](https://github.com/openmirlab/tpclap-infer),
[finelap-infer](https://github.com/openmirlab/finelap-infer).
MS-CLAP's downloaded checkpoint is marked MS-PL; do not infer its license from the
MIT package source. Refer to each package manifest for auxiliary asset terms.

## What the recipes choose

[`recipes.py`](recipes.py) is the editable example API: ordinary Python functions
whose model arguments are typed by capability. Copy the file into your work and
change the functions, arguments and returned fields there. `compare_references` and
`describe_sample` are starting implementations, not runtime commands or a fixed task
vocabulary. You own reference selection, descriptions, comparison formulas, ranking
and interpretation; the encoder owns its native feature extraction. Any conforming
encoder can be passed in:


- `rank_samples`: audio-to-text cosine matrix and per-query ranking.
- `compare_references`: candidate-to-reference cosine and independent differences
  in RMS, spectral brightness and envelope decay extent.
- `describe_sample`: caller-supplied descriptions ranked by cosine, AST labels and
  measurements side by side. No free-form caption generation or confidence verdict.
- `scan_samples`: one batched classifier call over many clips, top labels per clip.
- `pool_scores` / `select_labels`: classifier max-over-windows pooling and MID-based column
  selection for comparing classifiers.

The recipes directly consume the encoder's per-input vectors; window aggregation and
normalization belong to the encoder. Description uses max AST score over windows,
an explicit example policy. Brightness and decay observations do not explain why
the neural model gave a particular score. The envelope's `decay_40db_s` is the extent
from the loudest 10 ms RMS block through the last block within 40 dB, not RT60 or a
validated audible-tail estimate.

An extra composition needs no new framework: rank a folder, measure the candidates'
envelopes, retain those under an explicitly chosen duration, and compare them with a
reference. Use batched model calls, rather than re-creating a model inside `map()`.
For a saved Tactus CLI analysis, wrap a recipe in an ordinary
`fn(audio, sample_rate, *, ...) -> dict` and use the existing
[project command registration](../../docs/project-commands.md).

## Loading, caching and extension

All adapters share the same lifecycle and constructor options:

```python
from tactus.listen.models import MuQMuLan

model = MuQMuLan(model_dir=".models", cache_dir=".features")
assert not model.is_loaded           # No network or model imports on construction.
model.download()                     # Pinned required files only; no model in memory.
model.load()                         # CPU/FP32, idempotent; downloads missing files.
audio = model.embed_audio(clips, sample_rate)  # Loads lazily if needed.
text = model.embed_text(["soft piano", "柔和的鋼琴"])
model.unload()                       # Drops owned references; keeps both disk caches.
model.load()                         # Reload from the same pinned files.
```

`download()`, `load()` and `unload()` return the instance. `is_loaded` describes
memory state, not whether files exist on disk. `download()` reuses existing files;
`local_files_only=True` makes both download and load fail if required local files
are missing. A feature-cache hit can return without loading weights. `unload()`
does not remove files or reset Torch's process allocator; external references may
still hold memory. Callers must serialize lifecycle/inference on a shared instance.

`model_dir` is a Hugging Face **Hub cache root** (with `models--...` subfolders),
not an exported model directory. Omit it to follow `HF_HUB_CACHE` / `HF_HOME` and
Hugging Face defaults. `cache_dir` is separate and contains derived `.npy` features.
For offline use, first call `download()` on an online instance, then construct the
same model with the same `model_dir` and `local_files_only=True`.

CLAP/CLAP2/AST use safetensors. MERT uses the author's pinned custom Hub code and PyTorch
weights (Torch weights-only loading); MuQ uses its published package and safetensors.
MuLan builds its upstream towers from pinned configs and strictly loads its complete
composite PyTorch checkpoint; it downloads only the pinned text tokenizer/config,
not redundant base-model weights. All adapters reject incomplete model loads.

### Music encoder representation

```python
from tactus.listen.models import MERT, MERT_330M_MODEL, MuQ

mert = MERT()  # Default final layer: 12.
large = MERT(model_id=MERT_330M_MODEL)  # Default final layer: 24.
muq = MuQ()  # Default final layer: 12.
features = mert.embed_audio(clips, sample_rate)
```

MERT/MuQ use a fixed default final layer; an advanced `layer=...` override remains
available (0 frontend, 1..12 or 1..24 for MERT-330M). Each internal window becomes
that layer's time mean,
then an L2-normalized row. This representation is not a trained retrieval head and
no layer is claimed best. The default is a reproducible representation, not a
retrieval-quality verdict. Layer, pooling and minimum-input padding are in `method`
and `space`, preventing comparisons/cache reuse across different representations.
MERT pads only inputs shorter than 400 samples; MuQ pads below 2048, after resampling.
MuLan uses its trained 512-D shared space and repeats short windows to exactly 10 s,
including very short inputs; times still describe only the original input.

These adapters process windows independently. MuLan also processes each text alone
and truncates at 512 tokens. Its upstream text head averages padded positions, so
mixing text lengths in one forward would change results. `batch_size` groups cache
work, while individual model forwards preserve results regardless of other inputs,
cache hits or call grouping. CLAP/AST retain native batched inference.

With `cache_dir`, each mono float32 window or literal text is cached by content,
model/revision, method revision, precision, dependency versions and preprocessing.
Changed sample rate or padding cannot reuse incompatible audio features. Source
times and file grouping are rebuilt for each call. Files replace atomically;
invalid cache entries are recomputed. No eviction, cross-process inference lock or
disk-space management is supplied. The cache is disposable and is not provenance
storage; save the returned model/method, inputs and arrays with your analysis.

The capabilities are structural protocols: nothing registers, and no decorator, task
registry or hidden calibration vocabulary is involved. Add one only when real
compositions reveal a repeated execution need.
For semantics and upstream definitions, see the official
[CLAP documentation](https://huggingface.co/docs/transformers/model_doc/clap) and
[AST documentation](https://huggingface.co/docs/transformers/model_doc/audio-spectrogram-transformer).

Official music-model sources: [MERT](https://huggingface.co/m-a-p/MERT-v1-95M), [MuQ / MuQ-MuLan](https://github.com/tencent-ailab/MuQ).

## Import and install compatibility

New code uses `tactus.listen.models` and `tactus[models]` (`tactus[muq]` for MuQ). The former public
`tactus.embeddings` import re-exports the same classes, and `tactus[embeddings]`
remains an installation alias. Private old submodule paths are not preserved.

The direct-use API returns one vector per input. Callers of the former
window-returning `embed_audio(..., window_s=..., hop_s=...)` use `embed_windows`
for that detailed view; the compatibility import does not restore the old result
shape or private submodule layout.


## Sparse Steerable Retrieval

Install `uv add "tactus[muq]"`. This extra includes the author core
[`steerable-retrieval`](https://github.com/Pliploop/sparse-steer-retrieval/tree/25a6c8c307764bd96a90af1ec6a1239b103db856)
package by immutable Git commit, plus OmegaConf solely to read its checkpoint metadata.
No Hydra, Lightning or training extra is required. Tactus supplies a thin strict loader;
the SAE modules, concept inversion and Slider algorithm remain the author's implementation.

`SparseSteering` is a query-vector operation under `tactus.listen.models`, not a
new audio encoder or localizer. TP-CLAP selects a comparison property; Sparse instead
amplifies/suppresses a concept in a reference query. It does not edit audio. Candidate
vectors are **plain pinned MuQ-MuLan vectors**, so an existing index in that exact space
can be reused. Other models' indexes are incompatible even if dimensions match.

```python
from tactus.listen.models import MuQMuLan, SparseSteering, require_same_space

encoder = MuQMuLan(model_dir=".models", cache_dir=".features")
steering = SparseSteering(encoder=encoder, model_dir=".models")
reference = encoder.embed_audio(reference_audio, sample_rate)
query = steering.steer(reference, "distorted guitar", amount=-1.0)
candidates = encoder.embed_audio(candidate_clips, sample_rate)
require_same_space(query, candidates)
scores = candidates["embeddings"] @ query["embeddings"][0]
# Exclude the original reference from the candidate list when finding neighbours.
steering.unload()  # Keeps a supplied/shared encoder loaded.
encoder.unload()
```

`amount > 0` amplifies, `< 0` suppresses, with the native signed-strength scale.
**Amount zero is SAE reconstruction, not the original reference.** Returned
`source`, `reconstruction_embeddings` and edited `embeddings` distinguish the two
baselines from the edit. `support` lists active concept feature indices; inversion
cosine/distance are solver diagnostics, not calibrated confidence. No monotonic
ranking change or preservation of other audible traits is guaranteed.

`recipes.rank_steered(reference_audio, candidate_clips, sample_rate, concept, amount,
encoder=encoder, steering=steering)` returns source/reconstruction/edited cosine
scores and rankings, plus query and candidate evidence. The editable project CLI
compares one candidate against a pinned reference material:

```bash
uv run tactus listen models steer candidate.wav \
  --reference sha256:YOUR_RETURNED_DIGEST --concept "piano" --amount 1.0 \
  --model-dir .models --cache-dir .features --out measurements/steered
```

Register the reference with the existing material/pool workflow first, as for
`models.compare`; a path is not a declared reference. The command saves JSON/NPZ,
reference attribution and pinned model/method information. Add `--offline` after
prefetching. This example registration is not a new builtin command or vector database.

The initial adapter supports only the released **L0-10** SAE, 512-D MuQ-MuLan space,
CPU/FP32, fixed packaged Music4All manifold prior and native FISTA (250 steps, seed 0).
Advanced construction accepts `method="adam"`, `steps`, `seed`, and a bounded
`concept_cache_size` (default 16); these choices appear in method metadata. Concept
sliders remain resident until eviction or `unload()`, making repeated strength changes
reuse inversion. There is no persistent slider cache; `cache_dir` belongs to the base
MuQ-MuLan features. Instances are called serially and never change Torch thread counts.

`download()` verifies pinned SAE config/weight SHA-256 and the packaged prior, then
prefetches the encoder assets without constructing models. `load()` loads only the SAE;
text/audio loads MuQ-MuLan lazily. `model_dir`/`local_files_only` constrain SAE Hub files;
a supplied encoder retains its own cache/offline settings. Without a supplied encoder,
those settings also configure the owned MuQ-MuLan instance. Offline misses fail.
Checkpoint loading restores every encoder/decoder key including the trained running
threshold. The immutable checkpoint contains OmegaConf training metadata: only after
verifying its exact SHA-256 does Tactus deserialize it with `weights_only=False`.
Arbitrary local checkpoints are not accepted.

Author code and SAE weights are MIT; the underlying
[MuQ-MuLan weights](https://huggingface.co/OpenMuQ/MuQ-MuLan-large) remain
**CC-BY-NC-4.0**. This opt-in integration does not establish commercial rights or
validate concept editing/preservation on a production sample library. CPU latency
depends on the base audio encoder and whether concept inversion is already cached;
previous external benchmark timings are not Tactus performance guarantees.


Compatibility: `tactus.analysis.models` and `tactus.embeddings` forward to the same
model classes. `tactus analyze` remains a CLI alias for `tactus listen`; keep existing
`[tool.tactus.analysis]` registrations. The new namespace changes no model spaces,
weights, feature-cache identities or saved numerical/schema formats.


## WSTAG localization

`tactus[models]` includes the pinned Git `wstag-infer[model]` package. Construct
`WSTAG` once and reuse it; the package owns the author model, verified config,
weights/vocabulary, SoundFile decoding and long-file inference. Tactus copies no
model implementation and adds no TorchCodec or shared FFmpeg dependency.

```python
from tactus.listen.models import WSTAG

locator = WSTAG(model_dir=".models", local_files_only=False)
locator.download()  # Prefetch and SHA-256 verify config, weights and vocabulary.
result = locator.localize("recording.wav", ["a dog is barking"])
# Or: locator.localize_audio(audio, sample_rate, ["a dog is barking"])
print(result["frames"], result["windows"], result["analyzed_until"])
locator.unload()
```

The editable project command keeps FineLAP as its default. Select WSTAG explicitly:

```bash
uv run tactus listen models localize recording.wav \
  --localizer wstag --phrases '["a dog is barking"]' \
  --model-dir .models --offline --out measurements/wstag
```

Prefetch into that same model directory before using `--offline`. The command
retains input attribution, model/package/asset revisions and native timing/score
semantics in saved JSON. `tactus analyze` remains an alias. There is no new builtin
command or vector index. An invalid localizer name fails rather than falling back.

This initial adapter supports only `cnn8rnn-w2vmean-audiocaps-grounding` at revision
`a9eb20c3e2135e0ca82d747bb99ae10ee4eaec66`, CPU/float32; it does not include the
larger LAION-CLAP WSTAG checkpoint. `load()` and first inference reuse one session;
`unload()` closes it and a later call creates a fresh session. `model_dir` selects
the Hub asset cache, `local_files_only` prohibits downloads, and `download()` never
constructs a model. No derived localization cache. Use instances serially.

Native results preserve `frames`, `events`, `windows`, `analyzed_until`, `duration`,
phrases, threshold, checkpoint revision and `semantics`. `window_starts` is a
convenience list copied from the actual window map. The package uses 10-second
windows every 8 seconds, maximum score for overlap, 32 kHz mono, and pads only
below 0.32 seconds. Any unscored tail stays unscored; no synthetic bins are added.
Array inputs are averaged to mono and written as a temporary float WAV at their
source rate; all resampling/windowing remains package-owned.

The nominal 40 ms bins are not 40 ms acoustic onset accuracy. Scores are the
author's uncalibrated sigmoid matches and cannot be directly compared with
FineLAP scores. No events are produced unless you provide `threshold=` (or
`--threshold`); thresholds require checking on your own sounds. Text uses a fixed
English whitespace vocabulary; use short lowercase descriptions and be aware
unknown words become `<unk>`. Tactus keeps the literal phrases, without silently
changing case or punctuation; duplicate phrases are rejected.

Package/model source is Apache-2.0 tagged; the separate research repository uses
MIT. See the [package provenance](https://github.com/openmirlab/wstag-infer/blob/671593cc2f96548e192610e9c091e3ad76605cc4/docs/source-provenance.md)
and [Traditional Chinese guide](https://github.com/openmirlab/wstag-infer/blob/671593cc2f96548e192610e9c091e3ad76605cc4/docs/usage.zh-TW.md).
Execution parity does not establish localization accuracy on a production library.


## FIGMA music/text search

`Figma()` is another shared audio/text space, available in `tactus[models]` without
installing `muq`. The pinned `figma-infer` package owns inference and verified assets;
Tactus converts frames-first audio to mono/24 kHz and repeats short windows/tails to
an exact 10 s context. Full-clip embeddings pool all source windows by real duration;
`embed_windows` retains source spans. Text follows the native 128-token truncation.
Outputs are 512-D unit vectors, separate from every CLAP or MuQ-MuLan space. This
is retrieval, not event localization or an exact tempo/key/chord estimator.

From this initialized example project, after syncing its lock:

```sh
uv run tactus listen models rank /absolute/path/loop.wav --encoder figma \
  --descriptions '["A muted guitar plays a syncopated rhythm.", "A sustained piano chord."]' \
  --cache-dir .features --model-dir .models --out measurements/figma-rank
```

Keep `.models` for later `--offline` use. `vectors`, `compare` and `describe` also
accept `--encoder figma`; their defaults remain unchanged. Reuse an instance for
Python calls rather than loading per clip. Model/asset identity, padding and text
policy travel with results. See [the maintained model contract](../../skills/listen/references/models.md#figma-musictext-retrieval).
Checkpoint ~3.84 GB, CC-BY-NC-4.0; package MIT. Torch >=2.14 / Transformers <5 and
Python <3.14 follow the optional package's tested bounds. Adapter parity and an
example ranking do not establish music-retrieval accuracy.
