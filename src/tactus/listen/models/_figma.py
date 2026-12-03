"""FIGMA music/text retrieval through the pinned OpenMIRLab inference package.

The package owns weights, integrity checks and model math. Tactus owns source
windows, mono/resampling, repeat-to-context padding, pooling and feature cache.
Reads: _session_encoders · _core; figma_infer is imported only on use.
"""

from __future__ import annotations

from ._core import _unit
from ._session_encoders import _SessionEncoder, _texts

FIGMA_MODEL = "nishitanand/FIGMA"
FIGMA_REVISION = "ed03b15ada20dc77f7b75d338176bec8b0f42b0a"
FIGMA_PACKAGE_REVISION = "87329f41369308e1bbf664ca620bac54a7af4f9c"


class Figma(_SessionEncoder):
    """512-D music/text vectors; CPU float32, CC-BY-NC-4.0 checkpoint.

    Native audio is exactly 10 s at 24 kHz. Short windows and tails repeat to
    context; returned spans and pooling weights cover only real source duration.
    English descriptions follow native 128-token truncation, without templates.
    model_dir selects verified assets; cache_dir holds derived vectors separately.
    Construction is lazy; inference reuses one loaded native session.
    """

    sample_rate, maximum_s = 24_000, 10.0
    _package_module, _session_class = "figma_infer", "FigmaSession"
    _package_revision = FIGMA_PACKAGE_REVISION

    def __init__(self, *, cache_dir=None, local_files_only=False, model_dir=None):
        super().__init__(FIGMA_MODEL, FIGMA_REVISION, cache_dir, local_files_only, model_dir)

    def _checkpoints(self):
        return self._module(".assets").Checkpoints.default()

    def _assets(self):
        return self._checkpoints().assets

    def download(self):
        """Resolve and SHA-256 verify package-owned assets without loading a model."""
        checkpoints = self._checkpoints()
        for name in checkpoints.assets:
            checkpoints.resolve(
                name, cache_dir=self.model_dir, local_files_only=self.local_files_only
            )
        return self

    def _encode_audio(self, arrays, padding):
        self.load()
        return _unit(
            [
                self._model.embed_audio(self._context(x), sample_rate=self.sample_rate)[0]
                for x in arrays
            ]
        )

    def embed_text(self, texts, *, batch_size=32):
        """Literal English descriptions in the audio space; native 128-token truncation."""
        texts = _texts(texts)
        method = {
            "operation": "text",
            "normalization": "l2",
            "inference": "serial",
            "truncation": True,
            "max_tokens": 128,
        }
        values, identity = self._cached(texts, method, self._encode_text, batch_size)
        return {
            "embeddings": values,
            "texts": texts,
            "space": self.space,
            "model": identity,
            "method": method,
        }
