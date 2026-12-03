"""FineLAP localization through its pinned inference package, without re-windowing.

Reads: _localization · lazy finelap_infer
"""

from __future__ import annotations

from ._localization import _PathLocalizer

FINELAP_PACKAGE_REVISION = "f3afe7f9374e6a566d64b67fb504e6efa34043e2"
FINELAP_REVISION = "b419aa22947d29907a5567f21b81bf3b39a40449"


class FineLAP(_PathLocalizer):
    """Text-conditioned time localization; not a global encoder or classifier.

    Native frames/events use nominal 0.16 s bins on the input clock, with 10 s
    windows every 8 s and max overlap aggregation. Optional caller-selected
    threshold derives approximate events; scores are uncalibrated similarities,
    endpoints are not exact acoustic onsets. No vector index or feature cache.
    CPU-only; model_dir is the verified Hub asset cache, construction is lazy.
    WAV/FLAC decoding uses the package's SoundFile frontend.
    """

    _package_module, _session_class = "finelap_infer", "FineLAPSession"
    _package_revision = FINELAP_PACKAGE_REVISION
    _temp_prefix = "tactus-finelap-"

    def __init__(self, *, model_dir=None, local_files_only=False):
        super().__init__("AndreasXi/FineLAP", FINELAP_REVISION, None, local_files_only, model_dir)
        self._dependency_names = (*self._dependency_names, "soundfile")

    def _assets(self):
        module = self._module(".checkpoints")
        return {"model": module.default_checkpoint(), "text": module.default_text_asset()}

    def download(self):
        """Resolve and verify both package-owned pinned snapshots, without a model."""
        module, assets = self._module(".checkpoints"), self._assets()
        options = {"cache_dir": self.model_dir, "local_files_only": self.local_files_only}
        module.resolve_snapshot(assets["model"], **options)
        module.resolve_text_asset(assets["text"], **options)
        return self
