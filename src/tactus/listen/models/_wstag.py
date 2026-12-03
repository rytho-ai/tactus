"""WSTAG localization via a pinned OpenMIRLab package, preserving its source clock.

Reads: _localization · lazy wstag_infer
"""

from __future__ import annotations

from ._localization import _PathLocalizer

WSTAG_PACKAGE_REVISION = "671593cc2f96548e192610e9c091e3ad76605cc4"
WSTAG_MODEL = "wsntxxn/cnn8rnn-w2vmean-audiocaps-grounding"
WSTAG_REVISION = "a9eb20c3e2135e0ca82d747bb99ae10ee4eaec66"


class WSTAG(_PathLocalizer):
    """Small WSTAG AudioLocalizer, CPU/FP32, nominal 40 ms source-time score bins.

    Install tactus[models]. The package verifies weights/config/vocabulary and owns
    SoundFile decoding, 32 kHz resampling, 10 s / 8 s windows and maximum overlap.
    Native windows/analyzed_until expose effective coverage, including trailing
    partial bins. Below 0.32 s it pads for inference then trims to real input.
    Text is literal English whitespace vocabulary; no implicit lowercasing or
    punctuation removal. Scores are uncalibrated; boundaries remain approximate.
    No retrieval vectors or derived feature cache. Construction is lazy/offline-safe.
    """

    _package_module, _session_class = "wstag_infer", "WSTAGSession"
    _package_revision = WSTAG_PACKAGE_REVISION
    _temp_prefix = "tactus-wstag-"

    def __init__(self, *, model_dir=None, local_files_only=False):
        super().__init__(WSTAG_MODEL, WSTAG_REVISION, None, local_files_only, model_dir)
        self._dependency_names = (*self._dependency_names, "soundfile")

    def _assets(self):
        return {"model": self._module(".checkpoints").default_checkpoint()}

    def download(self):
        """Verify all three fixed assets without constructing a model."""
        self._module(".checkpoints").resolve_snapshot(
            self._assets()["model"],
            cache_dir=self.model_dir,
            local_files_only=self.local_files_only,
        )
        return self

    @staticmethod
    def _validate(phrases, threshold):
        phrases = _PathLocalizer._validate(phrases, threshold)
        if len(set(phrases)) != len(phrases):
            raise ValueError("phrases must be unique within one call")
        return phrases

    def localize(self, path, phrases, *, threshold=None):
        """Preserve all native fields, adding window_starts from the actual window map."""
        result = super().localize(path, phrases, threshold=threshold)
        result["window_starts"] = [window["start"] for window in result["windows"]]
        return result
