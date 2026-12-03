"""AST adapter: AudioSet class scores (AudioClassifier).

Reads: _core · _labels · lazy Transformers
"""

from __future__ import annotations

import numpy as np

from ._core import _Classifier
from ._labels import mids_for_names

AST_MODEL = "MIT/ast-finetuned-audioset-10-10-0.4593"
AST_REVISION = "f826b80d28226b62986cc218e5cec390b1096902"
# Same architecture, frontend and 527-label head as the default. 16-16 uses
# non-overlapping patches (fewer tokens); the distilled model has 6 instead of 12 layers.
AST_16_16_MODEL = "MIT/ast-finetuned-audioset-16-16-0.442"
AST_16_16_REVISION = "bf4d03f36ce5904b0daf96023cef4c82b1fe3d26"
DISTIL_AST_MODEL = "bookbot/distil-ast-audioset"  # Third-party distillation, Apache-2.0.
DISTIL_AST_REVISION = "ee34abb1b013c2692980a7805eaa90750537055e"
PINNED_AST_REVISIONS = {
    AST_MODEL: AST_REVISION,
    AST_16_16_MODEL: AST_16_16_REVISION,
    DISTIL_AST_MODEL: DISTIL_AST_REVISION,
}


class AST(_Classifier):
    """Independent AudioSet class scores per window from an AST checkpoint.

    Pinned checkpoints: the default MIT 10-10 (BSD-3-Clause), ``AST_16_16_MODEL`` (MIT,
    BSD-3-Clause) and ``DISTIL_AST_MODEL`` (bookbot's distillation, Apache-2.0). Other
    compatible AST checkpoints require an explicit immutable revision. Scores from
    different checkpoints are different observations; join them only by ``label_ids``.

    Does not provide text embeddings, a similarity metric or a class verdict.
    Labels come from the selected checkpoint, not a hard-coded vocabulary; MIDs are
    matched to those names through the AudioSet table. AST observes mono resampled to
    16 kHz (no content above 8 kHz) and zero-pads in its native frontend.
    """

    sample_rate, maximum_s = 16_000, 10.0
    padding = "zero"
    _model_files = ("config.json", "model.safetensors", "preprocessor_config.json")

    def __init__(
        self,
        *,
        model_id=AST_MODEL,
        revision=None,
        cache_dir=None,
        local_files_only=False,
        model_dir=None,
    ):
        revision = revision or PINNED_AST_REVISIONS.get(model_id, "")
        super().__init__(model_id, revision, cache_dir, local_files_only, model_dir)

    def load(self):
        """Load pinned CPU weights and labels once. May download ~346 MB."""
        if self._model is None:
            torch, hf = self._imports()
            self.download()
            kw = {"revision": self.revision, "local_files_only": True, "cache_dir": self.model_dir}
            processor = hf.ASTFeatureExtractor.from_pretrained(self.model_id, **kw)
            model, info = hf.ASTForAudioClassification.from_pretrained(
                self.model_id, use_safetensors=True, output_loading_info=True, **kw
            )
            if any(
                info.get(key)
                for key in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs")
            ):
                raise ValueError(f"AST checkpoint did not load completely: {info}")
            model = model.to("cpu", dtype=torch.float32).eval()
            self._torch, self._processor, self._model = torch, processor, model
        return self

    def _encode_audio(self, arrays, padding):
        self.load()
        # AST's native frontend zero-pads to its 1024-frame context.
        arrays = [np.pad(x, (0, max(0, 400 - len(x)))) for x in arrays]
        inp = self._processor(arrays, sampling_rate=self.sample_rate, return_tensors="pt")
        with self._torch.inference_mode():
            return self._model(**inp).logits.sigmoid().float().numpy()

    def _label_columns(self):
        # The model config is also needed on an embedding-cache hit to name the classes.
        # Read only the small pinned config; do not load the weights for cached results.
        if self._model is not None:
            labels = self._model.config.id2label
        else:
            _, hf = self._imports()
            labels = hf.ASTConfig.from_pretrained(
                self.model_id,
                revision=self.revision,
                local_files_only=self.local_files_only,
                cache_dir=self.model_dir,
            ).id2label
        names = [labels[i] for i in range(len(labels))]
        return names, mids_for_names(names)
