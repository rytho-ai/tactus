# Compose audio-model features

Use model observations as ingredients in ordinary Python. Choose the result the task
needs: vectors, fixed-label scores, a conditioned/edited query, or time-local scores.
Then choose a model and exact input regions. TP-CLAP conditions a reference query on
a property; Sparse changes a concept's strength in an existing query. Their explicit
interfaces define those operations; an arbitrary text instruction does not add them
to every encoder.

Learned models are opt-in. Create a work with `tactus init DIR --models`, or run
`uv add "tactus[models]"` in an existing work. The work owns its uv CPU index/source configuration. MuQ, MuQ-MuLan and Sparse steering need `uv add "tactus[muq]"` (models plus
the `muq` stack and pinned `steerable-retrieval` package). Models sit
behind composable capabilities, and code written against a capability accepts any of them:

| Capability | Method | Models |
|---|---|---|
| `AudioEncoder` | `embed_audio` | `Clap()`, `Clap(model_id=CLAP_MUSIC_MODEL)`, `Clap2()`, `Figma()`, `MSClap()`, `TPClap()`, `MERT()`, `MuQ()`, `MuQMuLan()`, `GLAP()` |
| `AudioTextEncoder` | `embed_audio`, `embed_text` | `Clap()`, `Clap(model_id=CLAP_MUSIC_MODEL)`, `Clap2()`, `Figma()`, `MSClap()`, `TPClap()`, `MuQMuLan()`, `GLAP()` |
| `AudioClassifier` | `classify_audio` | `AST()`, `AST(model_id=AST_16_16_MODEL)`, `AST(model_id=DISTIL_AST_MODEL)`, `EfficientAT("mn04")`, `EfficientAT("mn10")`, `PANNs()`, `BEATs()` |
| `ConditionedAudioEncoder` | `embed_audio`, `embed_conditioned` | `TPClap()` |
| `AudioLocalizer` | `localize_audio` | `FineLAP()`, `WSTAG()`; `localize` also accepts paths |

`ConditionedAudioEncoder` extends `AudioEncoder` with `embed_conditioned`; `TPClap`
implements it alongside `AudioTextEncoder`. `AudioLocalizer` exposes `localize_audio`;
`FineLAP` and `WSTAG` implement it and also accept paths through `localize`. Localizers
return time-local scores/events rather than global embeddings or fixed labels.
These capabilities are structural protocols, not registries. `SparseSteering` is a
separate vector operation; see [Sparse query editing](#sparse-query-editing).

All listed checkpoints have pinned revisions (constants in `tactus.listen.models`). The
music CLAP is LAION's music checkpoint, served from `openmirlab/larger_clap_music`: the
weights published at `laion/larger_clap_music` have untrained projection heads (every
input maps to nearly one vector), so Tactus refuses that ID and uses a conversion of
LAION's original training checkpoint with the same configuration. The AST variants trade some AudioSet accuracy
for fewer tokens (16-16) or fewer layers (distilled, third-party). None has a
validated advantage on music material; check on representative audio.

Capabilities are structural: another model object with the same method and result keys
works in the same composition code.

Construct one instance per model and reuse it. Construction makes no model/network
call; `load()` or the first inference downloads pinned weights unless cached or
explicitly offline (`local_files_only=True`). The default CLAP and AST checkpoints together use about
1.1 GB of weights; other models have separate downloads. Audio never goes to a hosted service.

```python
import numpy as np
from tactus.listen.models import Clap

encoder = Clap(cache_dir=".features")
audio = encoder.embed_audio(clips, sample_rate, batch_size=4)
text = encoder.embed_text(descriptions)
scores = audio["embeddings"] @ text["embeddings"].T
order = np.argsort(-scores, axis=0)
```

`clips` is a list of nonempty floating-point `(frames,)` or `(frames, channels)`
arrays at one sample rate. Inputs are averaged to mono and resampled; there is no
silent gain normalization. `embed_audio` returns one unit float32 vector per input,
in input order, even for long audio; a single array returns shape `(1, dimensions)`.
Native slicing, tail coverage, duration-weighted window averaging and final
normalization happen inside the encoder. Short tails count for their actual duration.
The returned `method` records the policy; no window bookkeeping is required to use
`embeddings` with NumPy. Classifier results remain window-level observations.

For temporal inspection or a custom pooling policy, use the advanced
`embed_windows(clips, sample_rate, window_s=10, hop_s=5)` on a concrete encoder.
It returns every window with `input_index`, `start_s`, `end_s` and per-window vectors.
CLAP's window method also accepts `padding="repeatpad"` or `"pad"`. Whole-input and
window vectors retain the same audio/text coordinate space.

CLAP vectors are L2-normalized; dot product is cosine. Use audio and text from the
same model ID/revision and compatible preprocessing. Equal dimensions alone do not
establish a shared space. Literal descriptions have no automatic prompt templates,
vocabulary calibration or confidence thresholds. Text context handling is model-specific:
CLAP, CLAP2, FIGMA, MuQ-MuLan and GLAP truncate to their contexts. MS-CLAP rejects overlong
text; TP-CLAP passes untruncated tokens to native BERT, so keep queries within its
context. Check the returned method and the model's section before shortening a query.
WSTAG has a separate fixed-vocabulary policy. A high cosine does not establish
musical quality or a probability.

Results from different checkpoints live in different spaces even when dimensions
match: call `require_same_space(a, b)` before comparing embedding results.

`classify_audio(clips, sample_rate)` returns `scores` (windows, labels), `labels`,
`label_ids` (AudioSet MIDs), windows, model and method. Column order is the
checkpoint's own, so select or join columns across classifiers by `label_ids`. The independent sigmoid scores need not sum to
one; `method["calibrated"]` is `False`. They are not probabilities, confidences
comparable across models, similarity embeddings, or accurate event boundaries.
No model directly generates free-form captions.

Compose with NumPy, builtin measurements or other packages. Example tasks include
ranking literal descriptions, comparing audio with selected references, or combining
candidate descriptions, class scores and envelope measurements. The repository's
`examples/audio-models/` contains runnable recipes; the snippet above is independent
of that checkout. These are editable example APIs: copy ordinary functions such as
`compare_references` or `describe_sample` into the work, then change their arguments,
formulas, vocabulary, ranking and returned fields. They are not fixed Tactus runtime
operations. Templates are starting points, not required task definitions.

Keep instances alive across calls. Encoders/classifiers accept lists of inputs;
`batch_size` controls supported batching or cache work, and model forwards may still
run serially. A Python `map()` alone does not batch inference. Localizers accept one
path or audio array per call. Sparse operates on existing vector results. The library
leaves process-wide Torch thread settings untouched.

Encoders/classifiers optionally use `cache_dir` for content-addressed features;
model revision, precision, method and dependency versions participate in identity.
That cache has no eviction policy and supplies no execution receipt. FineLAP/WSTAG
have no derived feature cache. Sparse keeps a bounded resident concept cache and
can share a MuQ-MuLan encoder's feature cache; edited queries are not persisted there.
Save returned input/model/method/result evidence beside the analysis. Cache hits do
not establish the interpretation's accuracy.

Default CLAP weights are Apache-2.0 and default AST weights BSD-3-Clause. Alternative
compatible checkpoints require a full immutable revision and independent checks of
architecture, preprocessing, license and task usefulness. Model validity, batch
equivalence and useful retrieval are different checks. Validate on representative
material with human-reviewed expected results before claiming perceptual accuracy.

For work-owned CLI analyses, use the existing
[project command registration](../../references/project-commands.md#listen). A normal
function body performs the composition; no new decorator or workflow graph is needed.

## Shared model lifecycle

Encoders, classifiers and localizers accept `model_dir` (Hub asset cache root) and
`local_files_only`. Encoders/classifiers also accept `cache_dir` for derived features;
FineLAP/WSTAG constructors do not. Construction is lazy. `download()` fetches only
required pinned files without constructing a model; `load()` downloads missing files
then loads once on CPU; `is_loaded` reports memory state; `unload()` drops owned
model/processor references while retaining disk caches. All three methods return the
instance. Inference loads lazily; an encoder/classifier feature-cache hit needs no
resident model. Sparse's owned/shared encoder and resident concept cache follow the
[query-editing rules](#sparse-query-editing). Offline mode
checks every required file and fails if absent, including MuLan's pinned subfiles.
`unload()` does not promise to return Torch allocator memory to the OS. Serialize
calls on a shared instance.

```python
from tactus.listen.models import MuQMuLan

model = MuQMuLan(model_dir=".models", cache_dir=".features")
model.download()  # Prefetch fixed files; no model in memory yet.
model.load()      # Idempotent; inference can also load lazily.
features = model.embed_audio(clips, sample_rate)
model.unload()    # Keep disk caches; a later call can reload.
```

MERT-95M/330M and MuQ work without a `layer` argument: defaults are 12/24/12,
the final transformer layers. An advanced override selects 0 (frontend) or
1..12 (1..24 for MERT-330M).
Internally each <=10 s window is time-averaged at that layer, then L2-normalized. Layer/pooling
are part of `space` and cache identity. This is an explicit representation, not an
accuracy claim. They provide no text vectors; MuQ-MuLan supplies a trained shared
512-D audio/text space. All operate at 24 kHz. MERT pads below 400 samples, MuQ below
2048; MuLan repeats short windows to its 10 s context. Windows retain actual spans.
MERT/MuQ windows and MuLan windows/texts run independently to prevent batch padding
from changing results. `batch_size` groups cache work for these models. MuLan truncates
text at 512 tokens. The four checkpoints have CC-BY-NC-4.0 weights; MERT's pinned
custom Hub code and MuQ's published package (`tactus[muq]`) implement their architectures. MuLan
loads its full checkpoint strictly from pinned configs with no floating downloads.

For fast scans of many samples, `EfficientAT("mn04")` is the lightest classifier
(about 4 MB of weights); `"mn10"`, `PANNs()` and `BEATs()` are alternatives. They come
from installed openmirlab packages, download their own verified checkpoints into
`model_dir`, and zero-pad every window to 10 s. Join their columns with AST's by
`label_ids`: BEATs uses its checkpoint's label order. On recorded sound-effect and
instrument sets the AudioSet classifiers did not differ significantly in accuracy; none
is reliable for instrument identity. BEATs weights are a third-party mirror with
unspecified licensing.

`GLAP()` (Xiaomi, Apache-2.0, ~3.4 GB) shares a 1024-D audio/text space trained mostly
on speech plus sound. Prefer it for narration, voice-over or spoken content: it can
match a recording by what is said. `embed_text(texts, language="zho_Hant")` takes an
NLLB language code (default `eng_Latn`); the language is part of method/cache identity,
all languages share one space, and sound descriptions align less well across languages
than in English. It saw little music, so prefer the music CLAP or MuQ-MuLan for music
material. Audio is 16 kHz; each window runs alone and windows below 1600 samples are
zero-padded to that minimum.

`Clap2()` adds a separate CLAP2-M audio/text space while retaining original CLAP.
Use `model_id=CLAP2_XXS_MODEL`, `CLAP2_XS_MODEL`, `CLAP2_SMALL_MODEL` or
`CLAP2_LARGE_MODEL` for XXS/XS/S/L; the default `CLAP2_MODEL` is M. Dimensions
are 224/320/512/640/960, with Apache-2.0 weights of about 109 MB–1.36 GB. All five
use pinned revisions and the official OpenCLIP package in `tactus[models]`.
Audio uses 32 kHz mono and native 128-bin mel patches, with no fixed-duration repeat
padding; sub-1024-sample clips are zero-padded to that minimum and the final mel
patch is completed. Whole inputs use complete <=30 s windows with duration-weighted
pooling. `embed_windows` defaults to 30 s; text truncates at 256 tokens and is primarily
English. Windows and texts run independently. Config, weights and tokenizer load from
a pinned local snapshot even online; `local_files_only` forbids missing-file downloads.
Each CLAP2 size and original CLAP require separate indexes/spaces. Text cosine is
relative similarity, without fixed labels, prompt templates or automatic calibration.
The example wrappers accept `clap2` (M), `clap2-xxs`, `clap2-xs`, `clap2-s`, `clap2-m`
and `clap2-l`; original defaults stay unchanged. Evaluate on representative material.

## Package-backed retrieval and localization

`MSClap()` adds Microsoft CLAP 2023 as a separate 1024-D audio/text space: 44.1 kHz,
7 s windows, deterministic repeat padding for short/tail input, full coverage and
actual-duration pooling. English text preserves the native 77-token GPT-2 limit
(including the end marker); overlong text is rejected, not silently truncated.
Weights are MS-PL per the author model card; package code is MIT.

`TPClap(profile="mtt")` uses 16 kHz/10 s; `profile="nsynth"` uses 4 s. Both provide
1024-D plain audio/text vectors and `embed_conditioned(arrays, sample_rate, prompts)`.
A literal string broadcasts or supply one question per input. Complete windows and
pooling match plain audio; `embed_conditioned_windows` exposes the detailed spans.
Compare these queries against PLAIN candidates via `embed_audio`, using the same
profile. Each profile's index is separate; questions are part of cache keys and
returned metadata. Native BERT context is 512 tokens, without adapter truncation.
This is an optional search mode whose loop relevance remains unvalidated.

FineLAP WAV/FLAC decoding uses the package's SoundFile frontend, with TorchAudio
only for resampling and Kaldi fbank. `tactus[models]` includes it; TorchCodec and
shared FFmpeg are not required for these inputs. `tactus[finelap]` remains an install
compatibility alias for `models`.

`FineLAP().localize(path, phrases, threshold=None)` returns package-owned frames,
events and time/score semantics on that file's clock. `localize_audio` accepts one
Tactus array and uses a temporary mono float WAV at source rate; no Tactus slicing
or resampling is added. The package handles 10 s windows every 8 s, max-overlap
scores and nominal 0.16 s bins. No events without an explicit threshold. Event
endpoints are thresholded bin bounds, not precise acoustic boundaries, and sigmoid
similarities are not calibrated probabilities. Preserve native checkpoint revision,
window map, score/time meaning and half-open intervals. This capability has no global
embedding/index and no derived feature cache, only the verified model_dir asset cache.

All three use installed OpenMIRLab inference packages pinned by Git commit, with
no copied model implementation in Tactus. Package resolvers pin and SHA-256 verify
all model/config/tokenizer assets. Constructors are lazy; shared download/load/unload/
is_loaded work on CPU. Encoder forwards are serial to isolate batch peers, and optional
cache_dir stores derived vectors. No default encoder or automatic calibration changes.

The editable example adds `msclap`, `tpclap-mtt`, `tpclap-nsynth` to vectors/compare/rank/
describe. `models.conditioned` takes a pinned reference material and literal prompt;
`models.localize` takes phrases and optional threshold, saving ordinary analysis
provenance. `recipes.rank_conditioned` ranks a collection of plain candidates.
For detailed direct/CLI recipes see the checkout's `examples/audio-models/README.md`.

## Use the existing analysis execution path

`listen.models` supplies vectors, class scores, query edits and temporal observations.
Editable compare/rank/describe/conditioned/steer/localize functions combine those
results with NumPy and other measurements as needed.
For saved work analyses, register those ordinary functions under
`[tool.tactus.analysis]`; `tactus listen` handles the primary audio/run, parameters,
source/input attribution and JSON/NPZ publication. The function retains model/method,
literal descriptions and reference identities in its result. Load additional audio
through pinned `material()` / `load_audio()` refs so attribution records it.
Do not treat the feature cache as a saved analysis record.

The checkout's audio-model example includes editable `model_analyses.py` wrappers
and project-local registration for vectors, compare, rank, describe, conditioned,
steer and localize. Copy the
functions and registrations into a work and modify them; these are not builtin
commands or a runtime task registry. Encoding produces vectors, similarity compares
them, and retrieval ranks a collection. Persistent vector indexes/databases are
separate and are not required by these examples.


## Sparse query editing

`SparseSteering` is a vector operation, outside the encoder/localizer protocols.
It uses the author L0-10 SAE and native Slider on exactly the pinned 512-D
`MuQMuLan` space. Pass `encoder=existing_muq_mulan` to share the base model, then
`steer(reference_result, "piano", amount=1.0)` and compare the returned vectors with
plain MuQ-MuLan candidates. Negative amounts suppress. Zero reconstructs through
SAE; retain `source` and `reconstruction_embeddings` as separate baselines.

All assets/prior/package revisions are fixed; CPU float32, deterministic seeded
FISTA by default, optional Adam. The concept cache is bounded and resident only;
shared encoders survive `unload()`. The result retains inversion diagnostics and
method/source metadata. This is not an audio generator, and preservation of other
traits is unvalidated. The base weights remain CC-BY-NC-4.0. In the source checkout,
`examples/audio-models` contains the editable `rank_steered` recipe and the registered
`models.steer` CLI with pinned reference attribution and saved JSON/NPZ baselines.


## Small WSTAG localizer

`WSTAG(model_dir=..., local_files_only=...)` is an `AudioLocalizer` in `tactus[models]`
via pinned `wstag-infer[model]`. `localize(path, phrases, threshold=None)` and
`localize_audio(audio, sample_rate, phrases, threshold=None)` preserve native
source-clock frames/events, `windows`, `analyzed_until` and semantics. The shared
path/array adapter retains input identity; the package owns all inference math,
SoundFile decoding, 32 kHz resampling and 10 s / 8 s overlapping windows. No
TorchCodec or shared FFmpeg, no vectors or derived feature cache.

Forty milliseconds is the nominal bin spacing, not onset precision. A tail may
remain unscored; keep coverage metadata and never stretch bins to fill the file.
Text uses the small checkpoint's fixed English vocabulary (literal phrases,
unknown words become `<unk>`); prefer short lowercase descriptions. Thresholds
are caller choices and scores are not calibrated or comparable to FineLAP's.
The editable project command uses `--localizer wstag`; FineLAP stays the default.
The adapter reuses lazy CPU/float32 sessions and verified assets, with the same
load/unload/download/is_loaded lifecycle. Package/HF model source is Apache-2.0
tagged; research-tree MIT is a separate source license.


## FIGMA music/text retrieval

`Figma()` supplies `AudioEncoder` and `AudioTextEncoder` via the pinned `figma-infer`
package in `tactus[models]`; the package owns model math, asset revisions and SHA-256
verification. No MuQ package is required for FIGMA. The adapter keeps CPU/float32,
lazy construction, `download/load/unload/is_loaded`, and separate `model_dir` (Hub
assets) and `cache_dir` (derived features). Use `local_files_only=True` for offline
work after downloading the exact assets.

Native input is exactly 240,000 mono samples at 24 kHz. Tactus averages input channels,
resamples, cuts complete windows of at most 10 s, and repeats short windows/tails to
10 s. Genuine silence remains data; no trimming or peak normalization is added.
`embed_windows` retains actual source-relative spans; `embed_audio` weights windows by
real source duration and L2-normalizes their mean. This caller padding/pooling policy
is recorded in `method`; it is not a native arbitrary-length model input.

`embed_text` accepts literal English descriptions, with the package's 128-token
truncation and no prompt template. Original descriptions remain in `texts`; long text
may not be fully represented. Both modalities return normalized 512-D rows in one
checkpoint-specific `space`; `require_same_space` guards comparisons. Equal dimensions
with another model do not imply compatibility. Cosine similarity is relative ranking
evidence, not calibrated probability or exact BPM/key/chord recognition. Training's
local alignment does not make this public global-embedding path an event localizer.

```python
from tactus.listen.models import Figma, require_same_space

model = Figma(cache_dir=".features", model_dir=".models")
audio = model.embed_audio(clip, rate)  # frames-first float audio at its source rate
text = model.embed_text(["A muted guitar plays a syncopated rhythm."])
require_same_space(audio, text)
cosine = audio["embeddings"] @ text["embeddings"].T
model.unload()
```

The ~3.84 GB checkpoint is CC-BY-NC-4.0; package source is MIT. Model loading also
resolves pinned MuQ/E5 configs and E5 tokenizer files, not separate base-model weights.
`figma-infer` requires Torch >=2.14, Transformers 4.57..<5 and Python <3.14; the base
Tactus runtime keeps its broader Python requirement. Installed optional dependencies
still determine which Python versions can resolve. Model quality is not established
by adapter parity. Package source: <https://github.com/openmirlab/figma-infer>.
