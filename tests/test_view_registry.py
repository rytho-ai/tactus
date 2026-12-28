"""Exercise custom listening definitions, routing, isolation and validation."""

import numpy as np
import pytest

from tactus import process as dsp
from tactus.listen import views

SR = 48000


def test_discover_then_render_stems_and_original():
    library = views.ViewRegistry()
    calls = []
    required = ["drums", "bass"]

    @library.register("rhythm", stems=required)
    def rhythm(audio, stems, sr, *, bass_db=-6):
        calls.append(sr)
        return stems["drums"] + dsp.gain(stems["bass"], bass_db)

    @library.register("air", original=True)
    def air(audio, stems, sr):
        return views.highpass(audio, sr, cutoff_hz=6000)

    required.clear()
    assert library.names() == ("rhythm", "air")
    assert library.describe("rhythm") == {
        "stems": ("drums", "bass"),
        "original": False,
        "options": {"bass_db": -6},
    }
    assert library.describe("air") == {"stems": (), "original": True, "options": {}}
    assert not calls
    stems = {"drums": np.ones((32, 2)), "bass": np.ones((32, 2))}
    master = np.eye(32, 2)
    np.testing.assert_allclose(library.render("rhythm", None, stems, SR), 1 + 10 ** (-6 / 20))
    np.testing.assert_allclose(library.render("rhythm", master, stems, SR, bass_db=0), 2)
    np.testing.assert_array_equal(library.render("air", master, stems, SR), air(master, None, SR))
    assert calls == [SR, SR]
    assert rhythm(None, stems, SR).shape == master.shape


def test_independent_projects_can_reuse_names_and_combine_sources():
    def make(key):
        project = views.ViewRegistry()

        @project.register("focus", original=True, stems=[key])
        def focus(audio, stems, sr, *, master_db=-12):
            return stems[key] + dsp.gain(audio, master_db)

        return project

    a, b = make("Room L"), make("Bass DI")
    master = np.ones(10)
    tracks = {"Room L": master * 2, "Bass DI": master * -2}
    for lib, level in [(a, 3), (b, -1), (a, 3)]:
        np.testing.assert_array_equal(lib.render("focus", master, tracks, SR, master_db=0), level)
    with pytest.raises(KeyError, match="Room L"):
        a.render("focus", master, {}, SR)
    with pytest.raises(ValueError, match="original"):
        b.render("focus", None, tracks, SR)


def test_dynamic_selection_and_independent_results():
    lib = views.ViewRegistry()

    @lib.register("solo")
    def solo(audio, stems, sr, *, track="lead"):
        return stems[track]

    x = np.arange(15.0)
    y = lib.render("solo", None, {"lead": x}, SR)
    assert y.flags.writeable and x.flags.writeable
    assert not np.shares_memory(x, y)
    np.testing.assert_array_equal(x, y)
    with pytest.raises(ValueError, match="at least one"):
        lib.render("solo", None, {}, SR)


def test_malformed_sources_and_options_never_run_callback():
    lib = views.ViewRegistry()

    @lib.register("kick", stems=["drums"])
    def kick(audio, stems, sr, *, cutoff_hz=150):
        pytest.fail("bad inputs reached the view")

    x = np.ones(16)
    with pytest.raises(KeyError, match="drums"):
        lib.render("kick", x, None, SR)
    with pytest.raises(TypeError, match="cutof_hz"):
        lib.render("kick", None, {"drums": x}, SR, cutof_hz=80)
    with pytest.raises(ValueError, match="shape"):
        lib.render("kick", x, {"drums": x[:, None]}, SR)
    with pytest.raises(ValueError, match="shape"):
        lib.render("kick", x, {"drums": x[:-1]}, SR)
    with pytest.raises(ValueError, match="finite"):
        lib.render("kick", None, {"drums": [np.nan]}, SR)
    with pytest.raises(ValueError, match="sample_rate"):
        lib.render("kick", None, {"drums": x}, 0)
    with pytest.raises(KeyError):
        lib.describe("unknown")
    with pytest.raises(KeyError):
        lib.render("unknown", x, None, SR)


def test_mutable_defaults_are_isolated():
    lib = views.ViewRegistry()

    preset = {"gain": 2}

    @lib.register("local", original=True)
    def local(audio, stems, sr, *, settings=preset):
        return audio * settings.pop("gain")

    preset.clear()
    lib.describe("local")["options"]["settings"]["gain"] = 22
    for _ in range(2):
        np.testing.assert_array_equal(lib.render("local", np.ones(3), None, SR), np.full(3, 2))


@pytest.mark.parametrize("bad", [np.ones(5), np.ones((4, 1)), [0, 0, np.inf, 0], None])
def test_bad_outputs_fail(bad):
    lib = views.ViewRegistry()

    @lib.register("bad", original=True)
    def invalid(audio, stems, sr):
        return bad

    with pytest.raises(ValueError):
        lib.render("bad", np.zeros(4), None, SR)


def test_source_writes_are_blocked():
    lib = views.ViewRegistry()

    @lib.register("oops", stems=["drums"])
    def oops(audio, stems, sr):
        stems["drums"][:] = 0
        return stems["drums"]

    x = np.ones(4)
    with pytest.raises(ValueError, match="read-only"):
        lib.render("oops", None, {"drums": x}, SR)
    np.testing.assert_array_equal(x, np.ones(4))


def test_registration_errors_leave_existing_definitions_intact():
    lib = views.ViewRegistry()

    async def invalid(audio, stems, sr):
        return audio

    with pytest.raises(TypeError, match="synchronous"):
        lib.register("x")(invalid)
    with pytest.raises(TypeError, match="keyword-only"):
        lib.register("x")(lambda audio, stems, sr, gain=1: audio)
    with pytest.raises(TypeError, match="accept"):
        lib.register("x")(lambda audio, sr: audio)
    with pytest.raises(ValueError, match="duplicate"):
        lib.register("x", stems=["bass", "bass"])
    with pytest.raises(TypeError, match="sequence"):
        lib.register("x", stems="bass")
    assert lib.names() == ()
    lib.register("x")(lambda audio, stems, sr: audio)
    with pytest.raises(ValueError, match="duplicate"):
        lib.register("x")(lambda audio, stems, sr: -audio)
    np.testing.assert_array_equal(lib.render("x", np.ones(2), None, SR), np.ones(2))
