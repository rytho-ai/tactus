"""Shared path/array adaptation for package-owned audio localization.

Packages own decoding, resampling, windowing and score/time meaning. This adapter
adds input identity, lazy CPU sessions and temporary mono float-WAV adaptation.

Reads: _core · _session_encoders · numpy · lazy soundfile
"""

from __future__ import annotations

import hashlib
import math
import tempfile
from pathlib import Path

import numpy as np

from ._core import _clips, _positive_int
from ._session_encoders import _PackageModel, _texts


class _PathLocalizer(_PackageModel):
    """One input clock and native result preservation, with no feature cache."""

    _temp_prefix = "tactus-localize-"

    @staticmethod
    def _validate(phrases, threshold):
        phrases = _texts(phrases)
        if threshold is not None and (
            isinstance(threshold, bool) or not math.isfinite(threshold) or not 0 <= threshold <= 1
        ):
            raise ValueError("threshold must be finite and in [0, 1], or None")
        return phrases

    def localize(self, path, phrases, *, threshold=None):
        """Return native frames/events and semantics on the original file clock.

        path is a soundfile-readable WAV/FLAC. No events are produced unless the
        caller supplies threshold. Keeps native revision, window starts, score
        meaning, half-open interval policy and nominal time-bin meaning unchanged.
        """
        import soundfile as sf

        phrases = self._validate(phrases, threshold)
        path = Path(path).expanduser().resolve()
        info = sf.info(path)
        if info.frames < 1:
            raise ValueError("audio must be nonempty")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        self.load()
        native = self._model.infer(path, phrases, threshold=threshold)
        result = native.to_dict()
        return {
            **result,
            "model": self._identity(),
            "input": {
                "path": str(path),
                "sha256": digest,
                "frames": info.frames,
                "sample_rate": info.samplerate,
            },
            "method": {
                "operation": "localize",
                "device": "cpu",
                "calibrated": False,
                "windowing": "package_owned",
                "threshold": threshold,
            },
        }

    def localize_audio(self, audio, sample_rate, phrases, *, threshold=None):
        """Localize one Tactus float array, with seconds relative to that input.

        Averages channels to mono, writes one temporary float WAV at source rate,
        and delegates all resampling/windowing to the package. Temp files are
        cleaned on success or failure. No Tactus slicing or duration padding.
        """
        import soundfile as sf

        phrases = self._validate(phrases, threshold)
        sample_rate = _positive_int(sample_rate, "sample_rate")
        if not isinstance(audio, np.ndarray):
            raise TypeError("localize_audio expects one NumPy audio array")
        clip = _clips(audio)[0]
        with tempfile.TemporaryDirectory(prefix=self._temp_prefix) as directory:
            path = Path(directory) / "input.wav"
            sf.write(path, clip, sample_rate, subtype="FLOAT")
            result = self.localize(path, phrases, threshold=threshold)
        result["input"] = {
            "frames": len(clip),
            "sample_rate": sample_rate,
            "mono_float32_sha256": hashlib.sha256(clip.astype("<f4").tobytes()).hexdigest(),
        }
        result["method"] = {
            **result["method"],
            "mono": "channel_mean",
            "input_adapter": "temporary_float_wav_at_source_rate",
        }
        return result
