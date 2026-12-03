"""CLAP adapter: shared audio/text embeddings (AudioEncoder + AudioTextEncoder).

Reads: numpy · _core · lazy Torch/Transformers
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from ._core import _InputEncoder, _unit

CLAP_MODEL = "laion/larger_clap_general"
CLAP_REVISION = "16c8cc3159a3c8a31e8ff5ef1f66b0d9ab3667db"
# The author's main branch ships only pytorch_model.bin. This commit is the Hub's
# safetensors-conversion PR #1 in the same repository: all 555 tensors equal the author's
# main-branch weights exactly and every other file is identical (checked 2026-11-11).
# LAION's music checkpoint, reconverted from the original training checkpoint
# (lukewys/laion_clap music_audioset_epoch_15_esc_90.14.pt). The weights published at
# laion/larger_clap_music do not match it: their projection heads are untrained, so every
# input maps to nearly the same vector. Configuration, preprocessor and tokenizer files
# are copied unchanged from laion/larger_clap_music@52455da (checked 2026-11-12).
CLAP_MUSIC_MODEL = "openmirlab/larger_clap_music"
CLAP_MUSIC_REVISION = "8c4da9f9534fd039b70c4064b9e38da6f0580a46"
_BROKEN_CLAP_MODELS = {"laion/larger_clap_music": CLAP_MUSIC_MODEL}
PINNED_CLAP_REVISIONS = {CLAP_MODEL: CLAP_REVISION, CLAP_MUSIC_MODEL: CLAP_MUSIC_REVISION}


class Clap(_InputEncoder):
    """Shared audio/text embeddings, unit-normalized float32 rows.

    Defaults to LAION general (Apache-2.0); ``model_id=CLAP_MUSIC_MODEL`` selects LAION's
    music checkpoint (Apache-2.0, same architecture), served from a corrected conversion
    because laion/larger_clap_music on the Hub is broken and is refused. Both have pinned revisions. Other
    compatible CLAP Hub checkpoints require an explicit immutable revision. Each
    checkpoint is its own ``space``: vectors from different checkpoints must not be mixed. Optional cache_dir stores derived vectors, not execution receipts.
    local_files_only forbids Hub downloads, including on the first call.
    """

    sample_rate, maximum_s = 48_000, 10.0
    _model_files = (
        "config.json",
        "model.safetensors",
        "preprocessor_config.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "special_tokens_map.json",
        "merges.txt",
        "vocab.json",
    )

    def __init__(
        self,
        *,
        model_id=CLAP_MODEL,
        revision=None,
        cache_dir=None,
        local_files_only=False,
        model_dir=None,
    ):
        if model_id in _BROKEN_CLAP_MODELS:
            raise ValueError(
                f"{model_id} has untrained projection weights on the Hub; "
                f"use model_id={_BROKEN_CLAP_MODELS[model_id]!r} (CLAP_MUSIC_MODEL)"
            )
        revision = revision or PINNED_CLAP_REVISIONS.get(model_id, "")
        super().__init__(model_id, revision, cache_dir, local_files_only, model_dir)

    @property
    def space(self) -> str:
        """Audio and text rows are comparable only within this checkpoint space."""
        return f"{self.model_id}@{self.revision}"

    def load(self):
        """Load pinned weights on CPU once; return this instance. May download ~776 MB."""
        if self._model is None:
            torch, hf = self._imports()
            self.download()
            kw = {"revision": self.revision, "local_files_only": True, "cache_dir": self.model_dir}
            processor = hf.ClapProcessor.from_pretrained(self.model_id, **kw)
            model, info = hf.ClapModel.from_pretrained(
                self.model_id, use_safetensors=True, output_loading_info=True, **kw
            )
            if any(
                info.get(key)
                for key in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs")
            ):
                raise ValueError(f"CLAP checkpoint did not load completely: {info}")
            model = model.to("cpu", dtype=torch.float32).eval()
            self._torch, self._processor, self._model = torch, processor, model
        return self

    def _encode_audio(self, arrays, padding):
        self.load()
        # Every segment is <= the model's context; Transformers never randomly crops it.
        inp = self._processor(
            audio=arrays, sampling_rate=self.sample_rate, padding=padding, return_tensors="pt"
        )
        with self._torch.inference_mode():
            values = self._model.get_audio_features(**inp)
        return _unit(getattr(values, "pooler_output", values).float().numpy())

    def _encode_text(self, texts):
        self.load()
        inp = self._processor(text=texts, padding=True, truncation=True, return_tensors="pt")
        with self._torch.inference_mode():
            values = self._model.get_text_features(**inp)
        return _unit(getattr(values, "pooler_output", values).float().numpy())

    def embed_windows(
        self,
        arrays: np.ndarray | Sequence[np.ndarray],
        sample_rate: int,
        *,
        window_s: float = 10.0,
        hop_s: float | None = None,
        padding: str = "repeatpad",
        batch_size: int = 4,
    ) -> dict:
        """Return embeddings (windows, dimensions), windows, model and method metadata.

        arrays is one array or a nonempty iterable of arrays at sample_rate (Hz).
        window_s/hop_s are seconds; 0 < hop <= window <= 10. Short/tail windows
        repeat-pad to 10 seconds, or use padding='pad' for trailing silence. No
        windows are pooled or skipped. Times refer to the original input, not padding.
        """
        if padding not in ("repeatpad", "pad"):
            raise ValueError("padding must be 'repeatpad' or 'pad' (zero padding)")
        result = self._audio(arrays, sample_rate, window_s, hop_s, batch_size, padding, "clap")
        result["space"] = self.space
        return result

    def embed_text(self, texts: str | Sequence[str], *, batch_size: int = 32) -> dict:
        """Return `{"embeddings": ndarray, "texts": list[str], "space": str, ...}` for literal strings (no hidden prompt templates).

        Tokenization truncates at the checkpoint's text context limit. The literal
        input strings are returned; callers choose wording and any prompt ensemble.
        """
        texts = [texts] if isinstance(texts, str) else list(texts)
        if not texts or not all(isinstance(t, str) and t.strip() for t in texts):
            raise ValueError("provide at least one nonempty text string")
        method = {"operation": "text", "normalization": "l2", "truncation": True}
        values, identity = self._cached(texts, method, self._encode_text, batch_size)
        return {
            "embeddings": values,
            "texts": texts,
            "space": self.space,
            "model": identity,
            "method": method,
        }
