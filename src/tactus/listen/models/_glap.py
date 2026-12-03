"""GLAP: shared audio/text vectors across speech, sound and many text languages.

The pinned Hub snapshot supplies Xiaomi's custom Transformers code, safetensors
weights and the NLLB sentencepiece tokenizer. Loading from that local snapshot keeps
the tokenizer lookup offline; loading by repo id would fetch it from the floating main
branch. Audio windows run one at a time because the native encoder ignores lengths.

Reads: _core · _music · numpy · lazy Transformers
"""

from __future__ import annotations

import re

import numpy as np

from ._core import _Encoder, _unit
from ._music import _WindowEncoder

GLAP_MODEL = "mispeech/GLAP"
GLAP_REVISION = "79b13014511e2d5628cb57c4712a90edd19cebbd"
GLAP_TOKENIZER = "sentencepiece.source.256000.model"
DEFAULT_GLAP_LANGUAGE = "eng_Latn"


class GLAP(_WindowEncoder):
    """Apache-2.0 1024-D audio/text space trained mostly on speech plus sound.

    It can match narration by what is said, in English or other languages; its
    training contains little music. ``embed_text(..., language=...)`` takes an NLLB
    code such as ``"eng_Latn"`` (default) or ``"zho_Hant"``; all languages share one
    space, though cross-language alignment of sound descriptions is weaker than
    English. Audio is 16 kHz mono; windows shorter than 1600 samples are zero-padded
    to that minimum. CPU float32; the safetensors download is about 3.4 GB.
    """

    sample_rate, maximum_s = 16_000, 10.0
    padding = "zero_to_minimum"
    minimum_samples = 1600
    _model_files = (
        "config.json",
        "configuration_glap.py",
        "modeling_glap.py",
        "model.safetensors",
        GLAP_TOKENIZER,
    )
    _dependency_names = (*_Encoder._dependency_names, "einops", "sentencepiece")

    def __init__(
        self,
        *,
        model_id=GLAP_MODEL,
        revision=GLAP_REVISION,
        cache_dir=None,
        local_files_only=False,
        model_dir=None,
    ):
        super().__init__(model_id, revision, cache_dir, local_files_only, model_dir)

    @property
    def space(self):
        return f"{self.model_id}@{self.revision}:serial:l2:min_samples={self.minimum_samples}"

    def _audio_method(self):
        return {**super()._audio_method(), "minimum_samples": self.minimum_samples}

    def load(self):
        """Load pinned code, weights and tokenizer from the local snapshot once."""
        if self._model is None:
            torch, hf = self._imports()
            try:
                import einops  # noqa: F401  (imported by the pinned model code)
                import sentencepiece  # noqa: F401
            except ImportError as e:
                raise ImportError('Install model dependencies with uv add "tactus[models]"') from e
            from huggingface_hub import snapshot_download

            self.download()
            snapshot = snapshot_download(
                self.model_id,
                revision=self.revision,
                cache_dir=self.model_dir,
                local_files_only=True,
                allow_patterns=list(self._model_files),
            )
            model, info = hf.AutoModel.from_pretrained(
                snapshot,
                trust_remote_code=True,
                use_safetensors=True,
                output_loading_info=True,
                dtype=torch.float32,
            )
            if any(
                info.get(k)
                for k in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs")
            ):
                raise ValueError(f"GLAP checkpoint did not load completely: {info}")
            if model.config.sample_rate != self.sample_rate:
                raise ValueError("GLAP config must use 16000 Hz")
            model._get_tokenizer()  # Resolve now, from the snapshot, never lazily online.
            self._torch, self._model = torch, model.to("cpu", dtype=torch.float32).eval()
        return self

    def _encode_audio(self, arrays, padding):
        self.load()
        rows = []
        with self._torch.inference_mode():
            for array in arrays:
                array = np.pad(array, (0, max(0, self.minimum_samples - len(array))))
                tensor = self._torch.from_numpy(np.ascontiguousarray(array)[None])
                rows.append(self._model.encode_audio(tensor).float().numpy()[0])
        return _unit(rows)

    def _encode_text(self, texts, language):
        self.load()
        rows = []
        with self._torch.inference_mode():
            for text in texts:
                value = self._model.encode_text([text], source_lang=language)
                rows.append(value.float().numpy()[0])
        return _unit(rows)

    def embed_text(self, texts, *, language=DEFAULT_GLAP_LANGUAGE, batch_size=32) -> dict:
        """Return literal texts and unit embeddings in the audio-compatible space.

        language is an NLLB code (``eng_Latn``, ``zho_Hant``, ...). It is recorded in
        the method and the cache key. Strings beyond the model's 514-token context are
        truncated; there are no prompt templates.
        """
        texts = [texts] if isinstance(texts, str) else list(texts)
        if not texts or not all(isinstance(t, str) and t.strip() for t in texts):
            raise ValueError("provide at least one nonempty text string")
        if not isinstance(language, str) or not re.fullmatch(r"[a-z]{3}_[A-Z][a-z]{3}", language):
            raise ValueError("language must be an NLLB code such as 'eng_Latn' or 'zho_Hant'")
        method = {
            "operation": "text",
            "normalization": "l2",
            "truncation": True,
            "max_tokens": 514,
            "inference": "serial",
            "language": language,
        }
        values, identity = self._cached(
            texts, method, lambda batch: self._encode_text(batch, language), batch_size
        )
        return {
            "embeddings": values,
            "texts": texts,
            "space": self.space,
            "model": identity,
            "method": method,
        }
