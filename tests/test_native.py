"""Compile real C and C++ libraries against the public Tactus audio header."""

import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from tactus import native


def compile_library(folder, name, source, *, cpp=False):
    compiler = shutil.which("c++" if cpp else "cc")
    if not compiler:
        pytest.skip("Native audio integration tests need a C or C++ compiler")
    path = folder / (name + (".cpp" if cpp else ".c"))
    path.write_text(source)
    mac = sys.platform == "darwin"
    lib = path.with_suffix(".dylib" if mac else ".so")
    subprocess.run(
        [
            compiler,
            "-std=c++17" if cpp else "-std=c11",
            "-O2",
            "-fPIC",
            "-dynamiclib" if mac else "-shared",
            "-I",
            native.HEADER.parent,
            path,
            "-o",
            lib,
        ],
        check=True,
    )
    return lib


def test_c_gain(tmp_path):
    lib = compile_library(
        tmp_path,
        "simple gain",
        """
        #include "tactus_audio.h"
        TACTUS_AUDIO_EXPORT const TactusAudioInfo *gain_info_v1(void) {
            static const char *const names[] = {"amount"};
            static const TactusAudioInfo info = {1, 1, 0, 1, names};
            return &info;
        }
        TACTUS_AUDIO_EXPORT int32_t gain_v1(const TactusAudioBlock *b) {
            for (uint64_t i = 0; i < b->frames; ++i)
                b->output[i] = b->input[i] * b->params[0];
            return 0;
        }
    """,
    )
    gain = native.bind(lib, symbol="gain")
    x = np.array([0.2, -1.0, 0.8])
    np.testing.assert_array_equal(gain(x, 44100, amount=2), 2 * x)


@pytest.fixture(scope="module")
def rings(tmp_path_factory):
    directory = tmp_path_factory.mktemp("native examples")
    source = (Path(__file__).resolve().parents[1] / "skills/examples/native_ring.cpp").read_text()
    changed = source.replace("X(frequency_hz) X(decay_s)", "X(decay_s) X(frequency_hz)")
    return (
        compile_library(directory, "ring", source, cpp=True),
        compile_library(directory, "reordered", changed, cpp=True),
    )


def test_ring_example_survives_reordered_controls_and_split_calls(rings):
    from tactus import synth

    x = np.linspace(-0.1, 0.5, 330, dtype=np.float32)[::3]
    x.flags.writeable = False
    original = x.copy()
    for sr in (32000, 48000):
        expected = synth.resonators(x, sr, freqs_hz=[277.18], decays_s=[0.34])
        for lib, names in zip(rings, [("frequency_hz", "decay_s"), ("decay_s", "frequency_hz")]):
            ring = native.bind(lib, symbol="ring")
            assert ring.parameters == names and ring.inputs == ring.outputs == 1
            blocks = [
                ring(block, sr, decay_s=0.34, frequency_hz=277.18)
                for block in np.split(x, [1, 1, 25, 100])
            ]
            np.testing.assert_allclose(np.concatenate(blocks), expected, atol=1e-10)
            ring.reset()
            np.testing.assert_allclose(
                ring(x, sr, frequency_hz=277.18, decay_s=0.34), expected, atol=1e-10
            )
    np.testing.assert_array_equal(x, original)


def test_native_resonator_plays_overlapping_modal_notes(rings):
    from tactus import instruments, synth

    ring = native.bind(rings[0], symbol="ring")

    def cpp(force, note):
        ring.reset()
        return ring(force, note.sample_rate, frequency_hz=note.tuned_hz, decay_s=1.2)

    def reference(force, note):
        return synth.resonators(force, note.sample_rate, freqs_hz=[note.tuned_hz], decays_s=[1.2])

    def play(resonator):
        return instruments.modal(
            [(0, 41.5, 0.09, 0.6), (0.03, 69, 0.11, 0.8)],
            32000,
            frames=8000,
            seed="native",
            resonator=resonator,
        )

    np.testing.assert_allclose(play(cpp), play(reference), atol=1e-9)


@pytest.fixture(scope="module")
def processors(tmp_path_factory):
    return compile_library(
        tmp_path_factory.mktemp("native"),
        "test",
        """
        #include "tactus_audio.h"
        #include <math.h>
        #include <stddef.h>

        TACTUS_AUDIO_EXPORT const TactusAudioInfo *ramp_info_v1(void) {
            static const TactusAudioInfo info = {0, 2, 1, 0, NULL};
            return &info;
        }
        TACTUS_AUDIO_EXPORT int32_t ramp_v1(const TactusAudioBlock *b) {
            if (b->input || b->params || b->inputs || b->outputs != 2) return 1;
            for (uint64_t i=0; i<b->frames; i++) {
                b->output[2*i] = b->state[0]++;
                b->output[2*i+1] = -b->state[0];
            }
            return 0;
        }

        TACTUS_AUDIO_EXPORT const TactusAudioInfo *swap_info_v1(void) {
            static const char *const names[] = {"mode"};
            static const TactusAudioInfo info = {2, 2, 1, 1, names};
            return &info;
        }
        TACTUS_AUDIO_EXPORT int32_t swap_v1(const TactusAudioBlock *b) {
            double old = b->state[0]++;
            if (b->params[0] == 1) return -7;
            if (b->params[0] == 2) return 0;  // Incomplete write
            if (b->params[0] == 3) b->state[0] = NAN;
            for (uint64_t i=0; i<b->frames; i++) {
                b->output[2*i] = b->input[2*i+1] + old;
                b->output[2*i+1] = b->input[2*i] + old;
            }
            return 0;
        }
    """,
    )


def test_generator_and_independent_state(processors):
    ramp = native.bind(processors, symbol="ramp")
    other = native.bind(processors, symbol="ramp")
    first = ramp(2, 48000)
    assert first.dtype == np.float64 and first.flags.c_contiguous
    assert ramp(0, 48000).shape == (0, 2)
    np.testing.assert_array_equal(ramp(1, 48000), [[2, -3]])
    np.testing.assert_array_equal(other(1, 48000), [[0, -1]])
    ramp.reset()
    np.testing.assert_array_equal(ramp(1, 48000), [[0, -1]])
    np.testing.assert_array_equal(other(1, 48000), [[1, -2]])
    np.testing.assert_array_equal(first, [[0, -1], [1, -2]])
    for bad in (True, 1.5, -1):
        with pytest.raises(ValueError, match="frames"):
            ramp(bad, 48000)


def test_stereo_interleaving_and_failed_blocks_preserve_state(processors):
    swap = native.bind(processors, symbol="swap")
    x = np.arange(40, dtype=np.float32).reshape(10, 4)[::-1, 1::2]
    x.flags.writeable = False
    expected = x[:, ::-1].copy()
    result = swap(x, 44100, mode=0)
    np.testing.assert_array_equal(result, expected)
    assert not np.shares_memory(result, x)
    with pytest.raises(RuntimeError, match="-7"):
        swap(x, 44100, mode=1)
    for mode in (2, 3):
        with pytest.raises(ValueError, match="nonfinite"):
            swap(x, 44100, mode=mode)
    np.testing.assert_array_equal(swap(x, 44100, mode=0), expected + 1)
    np.testing.assert_array_equal(result, expected)
    np.testing.assert_array_equal(x, expected[:, ::-1])


def test_invalid_arguments(processors):
    swap = native.bind(processors, symbol="swap")
    x = np.zeros((3, 2))
    for controls in ({}, {"mode": 0, "other": 1}):
        with pytest.raises(TypeError, match="missing|unexpected"):
            swap(x, 44100, **controls)
    for invalid in (True, np.nan, [1, 2], np.inf):
        with pytest.raises(ValueError, match="mode"):
            swap(x, 44100, mode=invalid)
    for audio in (x[:, 0], x[:, :1], np.ones((3, 3)), x + np.inf, x.astype(complex)):
        with pytest.raises(ValueError):
            swap(audio, 44100, mode=0)
    with pytest.raises(ValueError, match="sample_rate"):
        swap(x, 0, mode=0)
    np.testing.assert_array_equal(swap(x, 44100, mode=0), x)


@pytest.mark.parametrize("symbol", ["", "bad-symbol", "name\x00v1"])
def test_invalid_symbol(symbol):
    with pytest.raises(ValueError, match="symbol"):
        native.bind("missing", symbol=symbol)


@pytest.fixture(scope="module")
def invalid_library(tmp_path_factory):
    return compile_library(
        tmp_path_factory.mktemp("broken"),
        "invalid",
        r"""
        #include "tactus_audio.h"
        #include <stddef.h>
        #define PROCESS(name) \
            TACTUS_AUDIO_EXPORT int32_t name##_v1(const TactusAudioBlock *b) { return -1; }
        #define INFO(name, outs, count, labels) \
            PROCESS(name) \
            TACTUS_AUDIO_EXPORT const TactusAudioInfo *name##_info_v1(void) { \
                static const TactusAudioInfo info = {1, outs, 0, count, labels}; \
                return &info; \
            }
        static const char *const duplicate[] = {"mix", "mix"};
        static const char *const invalid[] = {"mix level"};
        static const char *const absent[] = {NULL};
        INFO(badName, 1, 1, invalid)
        INFO(duplicateName, 1, 2, duplicate)
        INFO(noOutput, 0, 0, NULL)
        INFO(noNames, 1, 1, NULL)
        INFO(nullName, 1, 1, absent)
        PROCESS(noInfo)
        PROCESS(nullInfo)
        TACTUS_AUDIO_EXPORT const TactusAudioInfo *nullInfo_info_v1(void) { return NULL; }
        TACTUS_AUDIO_EXPORT const TactusAudioInfo *noProcess_info_v1(void) { return NULL; }
        TACTUS_AUDIO_EXPORT const TactusAudioInfo *future_info_v2(void) { return NULL; }
        TACTUS_AUDIO_EXPORT int32_t future_v2(const TactusAudioBlock *b) { return 0; }
    """,
    )


@pytest.mark.parametrize(
    "symbol, reason",
    [
        ("badName", "invalid native parameter"),
        ("nullName", "invalid native parameter"),
        ("duplicateName", "duplicate"),
        ("noOutput", "output channel"),
        ("noNames", "missing native parameter"),
        ("nullInfo", "null audio metadata"),
        ("noInfo", "v1 exports"),
        ("noProcess", "v1 exports"),
        ("future", "v1 exports"),
    ],
)
def test_reject_incompatible_libraries_before_processing(invalid_library, symbol, reason):
    with pytest.raises(ValueError, match=reason):
        native.bind(invalid_library, symbol=symbol)
