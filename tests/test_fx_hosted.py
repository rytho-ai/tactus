"""Optional real VST3/AUv2/remote AUv3 acceptance, using the unchanged pinned fixture source."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def native_source():
    value = os.environ.get("TACTUS_PEDALBOARD_SOURCE")
    if not value:
        pytest.skip(
            "Set TACTUS_PEDALBOARD_SOURCE to the pinned fork checkout for native acceptance"
        )
    source = Path(value).resolve()
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=source, check=True, capture_output=True, text=True
    ).stdout.strip()
    assert head == "0ed536d038a8d270b61779db1242e3c0c301415c", "Use the pinned fixture revision"
    return source


@pytest.fixture(scope="session", params=["vst3", "au", "auv3"])
def native_plugin(request, native_source, tmp_path_factory):
    fmt = request.param
    if fmt != "vst3" and sys.platform != "darwin":
        pytest.skip("Audio Units require macOS")
    folder = {
        "vst3": "vst3_automation_plugin",
        "au": "au_automation_plugin",
        "auv3": "auv3_automation_plugin",
    }[fmt]
    build = tmp_path_factory.mktemp("tactus-" + fmt)
    if fmt == "auv3":
        spec = importlib.util.spec_from_file_location(
            "auv3_runtime", native_source / "tests" / folder / "runtime.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with module.registered_extension(build) as extension:
            yield fmt, extension
        return
    cmake = shutil.which("cmake")
    assert cmake, "Native acceptance requires CMake"
    for command in [
        [
            cmake,
            "-S",
            str(native_source / "tests" / folder),
            "-B",
            str(build),
            "-DCMAKE_BUILD_TYPE=Release",
        ],
        [cmake, "--build", str(build), "--config", "Release", "--parallel", "2"],
    ]:
        result = subprocess.run(command, check=False, capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stdout + result.stderr
    yield fmt, build / ("AutomationProbe.vst3" if fmt == "vst3" else "AutomationAU.component")


@pytest.mark.parametrize("rate", [44100, 48000])
@pytest.mark.parametrize("buffer", [1, 31, 8192])
def test_real_hosted_integration(native_plugin, rate, buffer, record_property):
    fmt, bundle = native_plugin
    result = subprocess.run(
        [
            sys.executable,
            "-X",
            "faulthandler",
            str(Path(__file__).with_name("pedalboard_native_checks.py")),
            fmt,
            str(bundle),
            str(rate),
            str(buffer),
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    measurement = json.loads(result.stdout.strip().splitlines()[-1])
    assert measurement["native_latency"] == 20
    record_property("measurement", json.dumps(measurement))
