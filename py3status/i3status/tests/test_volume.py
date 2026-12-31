"""Tests for the volume i3status-compatible module."""

import pytest


@pytest.fixture(autouse=True)
def no_pulse_watcher(request, monkeypatch):
    """Don't start real PulseAudio event watchers from the tests that
    don't ask for one (they'd connect to whatever server is around)."""
    if "real_pulse_watcher" in request.fixturenames:
        return
    import py3status.i3status.modules.volume as volume_module

    monkeypatch.setattr(volume_module.Py3status, "_start_pulse_watcher", lambda self: None)


@pytest.fixture
def real_pulse_watcher():
    """Marker: this test starts real watchers."""


def test_volume_reads_real_master_mixer():
    # real hardware, unmocked; skipped without an ALSA "Master" control
    import py3status.i3status.modules.volume as volume_module

    module = volume_module.Py3status()
    module._lib = None

    result = module._read_volume("default", "Master", 0)
    if result is None:
        pytest.skip("no real ALSA 'Master' mixer available in this environment")

    volume, muted, devicename = result
    assert 0 <= volume <= 100
    assert isinstance(muted, bool)
    assert devicename == "Master"


def test_volume_reads_real_pulse_default_sink(make_module):
    # real hardware, unmocked; skipped without a reachable PulseAudio server
    import py3status.i3status.modules.volume as volume_module

    module = make_module(volume_module.Py3status)
    module._force_pulse = False
    module._pulse_unavailable = False
    module._pulse_lib = None

    result = module._read_pulse_sink(None, None)
    if result is None:
        pytest.skip("no real PulseAudio/PipeWire default sink available in this environment")

    volume, muted, description = result
    assert volume >= 0
    assert isinstance(muted, bool)
    assert isinstance(description, str)


@pytest.mark.parametrize(
    ("device", "expected"),
    [
        ("default", (False, None, None)),
        ("hw:0", (False, None, None)),
        ("pulse", (True, None, None)),
        ("Pulse", (True, None, None)),
        ("pulse:2", (True, 2, None)),
        ("pulse:myname", (True, None, "myname")),
        # atoi(): a leading digit run is enough, trailing garbage is tolerated
        ("pulse:0abc", (True, 0, None)),
        ("pulse:12xyz", (True, 12, None)),
    ],
)
def test_parse_pulse_device(device, expected):
    import py3status.i3status.modules.volume as volume_module

    _parse_pulse_device = volume_module.Py3status._parse_pulse_device

    assert _parse_pulse_device(device) == expected


def test_volume_unmuted(make_module, monkeypatch):
    import py3status.i3status.modules.volume as volume_module

    Volume = volume_module.Py3status

    module = make_module(Volume)
    monkeypatch.setattr(module, "_read_pulse_sink", lambda *a, **k: None)
    monkeypatch.setattr(module, "_read_volume", lambda device, mixer, idx: (72, False, "Master"))
    module.post_config_hook()

    result = module.volume()

    assert result["full_text"] == "♪: 72%"
    assert "color" not in result


def test_volume_muted_uses_format_muted(make_module, monkeypatch):
    import py3status.i3status.modules.volume as volume_module

    Volume = volume_module.Py3status

    module = make_module(Volume)
    monkeypatch.setattr(module, "_read_pulse_sink", lambda *a, **k: None)
    monkeypatch.setattr(module, "_read_volume", lambda device, mixer, idx: (72, True, "Master"))
    module.py3.COLOR_DEGRADED = "#FFFF00"
    module.post_config_hook()

    result = module.volume()

    # the raw default format_muted is "0%%"; %% is itself a placeholder
    # (matching i3status) that renders to a single literal '%'
    assert result["full_text"] == "♪: 0%"
    assert result["color"] == "#FFFF00"


def test_volume_custom_format_with_devicename(make_module, monkeypatch):
    import py3status.i3status.modules.volume as volume_module

    Volume = volume_module.Py3status

    module = make_module(Volume, format="V: %volume (%devicename)")
    monkeypatch.setattr(module, "_read_pulse_sink", lambda *a, **k: None)
    monkeypatch.setattr(module, "_read_volume", lambda device, mixer, idx: (100, False, "Master"))
    module.post_config_hook()

    result = module.volume()

    assert result["full_text"] == "V: 100% (Master)"


def test_volume_mixer_not_found_outputs_empty_string(make_module, monkeypatch):
    # matches i3status: a mixer-open/find failure gives an empty
    # full_text, bypassing the user's format entirely, not "0%"
    import py3status.i3status.modules.volume as volume_module

    Volume = volume_module.Py3status

    module = make_module(Volume, format="SHOULD NOT APPEAR")
    monkeypatch.setattr(module, "_read_pulse_sink", lambda *a, **k: None)
    monkeypatch.setattr(module, "_read_volume", lambda device, mixer, idx: None)
    module.post_config_hook()

    result = module.volume()

    assert result["full_text"] == ""


def test_volume_default_device_prefers_pulse_over_alsa(make_module, monkeypatch):
    import py3status.i3status.modules.volume as volume_module

    Volume = volume_module.Py3status

    module = make_module(Volume, format="P: %volume (%devicename)")
    monkeypatch.setattr(module, "_read_pulse_sink", lambda *a, **k: (55, False, "Speaker"))

    def unexpected_alsa_call(*args, **kwargs):
        raise AssertionError("ALSA should not be tried when PulseAudio succeeds")

    monkeypatch.setattr(module, "_read_volume", unexpected_alsa_call)
    module.post_config_hook()

    result = module.volume()

    assert result["full_text"] == "P: 55% (Speaker)"


def test_volume_default_device_falls_back_to_alsa_when_pulse_unavailable(make_module, monkeypatch):
    import py3status.i3status.modules.volume as volume_module

    Volume = volume_module.Py3status

    module = make_module(Volume)
    monkeypatch.setattr(module, "_read_pulse_sink", lambda *a, **k: None)
    monkeypatch.setattr(module, "_read_volume", lambda device, mixer, idx: (40, False, "Master"))
    module.post_config_hook()

    result = module.volume()

    assert result["full_text"] == "♪: 40%"


def test_volume_pulse_device_never_falls_back_to_alsa(make_module, monkeypatch):
    import py3status.i3status.modules.volume as volume_module

    Volume = volume_module.Py3status

    module = make_module(Volume, device="pulse")
    monkeypatch.setattr(module, "_read_pulse_sink", lambda *a, **k: None)

    def unexpected_alsa_call(*args, **kwargs):
        raise AssertionError("a forced pulse device should never fall back to ALSA")

    monkeypatch.setattr(module, "_read_volume", unexpected_alsa_call)
    module.post_config_hook()

    result = module.volume()

    # like i3status, an unreachable forced "pulse..." device renders 0%, unmuted,
    # through the normal format, not the ALSA failures' empty string
    assert result["full_text"] == "♪: 0%"
    assert "color" not in result


def test_volume_pulse_device_by_index(make_module, monkeypatch):
    import py3status.i3status.modules.volume as volume_module

    Volume = volume_module.Py3status

    seen = {}

    def fake_read_pulse_sink(sink_index, sink_name):
        seen["sink_index"] = sink_index
        seen["sink_name"] = sink_name
        return 30, True, "HDMI"

    module = make_module(Volume, device="pulse:2")
    monkeypatch.setattr(module, "_read_pulse_sink", fake_read_pulse_sink)
    module.py3.COLOR_DEGRADED = "#FFFF00"
    module.post_config_hook()

    result = module.volume()

    assert seen == {"sink_index": 2, "sink_name": None}
    assert result["full_text"] == "♪: 0%"
    assert result["color"] == "#FFFF00"


def test_volume_pulse_device_by_name(make_module, monkeypatch):
    import py3status.i3status.modules.volume as volume_module

    Volume = volume_module.Py3status

    seen = {}

    def fake_read_pulse_sink(sink_index, sink_name):
        seen["sink_index"] = sink_index
        seen["sink_name"] = sink_name
        return 60, False, "Headphones"

    module = make_module(Volume, device="pulse:analog-output-headphones")
    monkeypatch.setattr(module, "_read_pulse_sink", fake_read_pulse_sink)
    module.post_config_hook()

    result = module.volume()

    assert seen == {"sink_index": None, "sink_name": "analog-output-headphones"}
    assert result["full_text"] == "♪: 60%"


def test_volume_non_pulse_device_never_calls_pulse(make_module, monkeypatch):
    import py3status.i3status.modules.volume as volume_module

    Volume = volume_module.Py3status

    def unexpected_pulse_call(*args, **kwargs):
        raise AssertionError("an explicit ALSA device should never try PulseAudio")

    module = make_module(Volume, device="hw:0")
    monkeypatch.setattr(module, "_read_pulse_sink", unexpected_pulse_call)
    monkeypatch.setattr(module, "_read_volume", lambda device, mixer, idx: (10, False, "Master"))
    module.post_config_hook()

    result = module.volume()

    assert result["full_text"] == "♪: 10%"


@pytest.mark.parametrize(
    ("min_v", "max_v", "cur_v", "expected"),
    [
        # values from compiling i3status's own maths: single precision, so
        # these round differently to double precision
        (0, 40, 21, 52),
        (0, 40, 23, 58),
        (0, 80, 42, 52),
        (0, 120, 69, 58),
    ],
)
def test_volume_mixer_percent_linear_uses_single_precision(min_v, max_v, cur_v, expected):
    from py3status.i3status.modules.volume import Py3status as Volume

    assert Volume._mixer_percent(min_v, max_v, cur_v, force_linear=True) == expected


def test_volume_mixer_percent_db_scale_is_the_human_ear_mapping():
    from py3status.i3status.modules.volume import Py3status as Volume

    # range wider than 24 dB: not linear. Full volume is 100, and the mute
    # sentinel as minimum skips the min_norm rescaling
    assert Volume._mixer_percent(-6000, 0, 0, force_linear=False) == 100
    assert Volume._mixer_percent(-9999999, 0, 0, force_linear=False) == 100
    assert Volume._mixer_percent(-6000, 0, -6000, force_linear=False) == 0


def test_volume_pulse_volume_percent_rounds_exact_ties_away_from_zero():
    # i3status uses roundf() (ties away from zero); Python's round() is
    # double-precision, round-half-to-even, and would give 12 here instead
    from py3status.i3status.modules.volume import Py3status as Volume

    # avg=8192 -> exactly 12.5% (8192 * 100 / 65536)
    assert Volume._pulse_volume_percent(8192) == 13


def test_volume_pulse_description_truncated_to_127_bytes():
    # matches i3status's fixed MAX_SINK_DESCRIPTION_LEN=128 buffer
    # (strncpy(..., sizeof(buf)-1) + explicit nul)
    from py3status.i3status.modules.volume import Py3status as Volume

    description = ("x" * 200).encode()

    result = Volume._pulse_description(description)

    assert len(result) == 127
    assert result == "x" * 127


def test_volume_pulse_description_empty_when_none():
    from py3status.i3status.modules.volume import Py3status as Volume

    assert Volume._pulse_description(None) == ""
    assert Volume._pulse_description(b"") == ""


def _pulse_module():
    import ctypes.util

    import py3status.i3status.modules.volume as volume_module

    if ctypes.util.find_library("pulse") is None:
        pytest.skip("libpulse is not installed")
    module = volume_module.Py3status()
    module._pulse_unavailable = False
    module._pulse_lib = None
    return module


def _read_pulse_sink_in_thread(module, timeout):
    # a broken deadline blocks forever, so never wait on it unbounded
    import threading
    from time import monotonic

    result = {}

    def run():
        start = monotonic()
        result["value"] = module._read_pulse_sink(None, None, timeout=timeout)
        result["elapsed"] = monotonic() - start

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout + 5)
    assert not thread.is_alive(), "_read_pulse_sink() blocked past its deadline"
    return result["value"], result["elapsed"]


def test_volume_pulse_without_a_server_fails_fast(monkeypatch, tmp_path):
    # libpulse but no server: fail fast so "default" falls back to ALSA; with
    # PA_CONTEXT_NOFAIL the default server lookup would sit in CONNECTING forever
    for name in ("PULSE_SERVER", "PULSE_RUNTIME_PATH", "DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    module = _pulse_module()

    value, elapsed = _read_pulse_sink_in_thread(module, timeout=10)

    assert value is None
    assert elapsed < 5


def test_volume_pulse_server_that_never_answers_times_out(monkeypatch, tmp_path):
    # the socket accepts connections (the kernel does, via the backlog) but
    # nothing ever replies; each mainloop poll must respect the deadline
    import socket

    path = tmp_path / "silent-pulse"
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    server.listen(1)
    try:
        monkeypatch.setenv("PULSE_SERVER", f"unix:{path}")
        module = _pulse_module()

        value, elapsed = _read_pulse_sink_in_thread(module, timeout=0.5)
    finally:
        server.close()

    assert value is None
    assert elapsed < 3


@pytest.mark.parametrize(
    ("event", "expected"),
    [
        (0x0010 | 0x0000, True),  # CHANGE, sink: volume/mute/port
        (0x0010 | 0x0007, True),  # CHANGE, server: default sink
        (0x0000 | 0x0000, False),  # NEW sink (pulse.c only handles CHANGE)
        (0x0020 | 0x0000, False),  # REMOVE sink
        (0x0010 | 0x0001, False),  # CHANGE, source
    ],
)
def test_volume_watcher_refreshes_only_on_sink_or_server_changes(event, expected):
    import py3status.i3status.modules.volume as volume_module

    changes = []
    watcher = volume_module._PulseWatcher(object(), lambda: changes.append(1))

    watcher._event(None, event, 0, None)

    assert bool(changes) is expected


@pytest.mark.parametrize("device", ["hw:0", "plughw:1"])
def test_volume_alsa_only_device_starts_no_watcher(make_module, real_pulse_watcher, device):
    import py3status.i3status.modules.volume as volume_module

    module = make_module(volume_module.Py3status, device=device)
    module.post_config_hook()

    assert module._watcher is None


def test_volume_watcher_stops_promptly_while_waiting_for_a_server(
    make_module, monkeypatch, tmp_path, real_pulse_watcher
):
    # with no server the watcher's NOFAIL context waits or retries; kill() must
    # still stop it within a couple of poll intervals
    import threading
    from time import monotonic

    import py3status.i3status.modules.volume as volume_module

    for name in ("PULSE_SERVER", "PULSE_RUNTIME_PATH", "DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    _pulse_module()  # skips without libpulse
    module = make_module(volume_module.Py3status, device="default")
    module.post_config_hook()
    watcher = module._watcher
    assert isinstance(watcher, threading.Thread) and watcher.is_alive()

    start = monotonic()
    module.kill()

    assert not watcher.is_alive()
    assert monotonic() - start < volume_module.WATCH_POLL_SECONDS * 4


@pytest.mark.parametrize("device", ["default", "pulse", "pulse:1"])
def test_volume_explicit_cache_timeout_starts_no_watcher(make_module, real_pulse_watcher, device):
    # cache_timeout is a py3status extra: setting it means refreshing on
    # that schedule only, without the PulseAudio event thread
    import py3status.i3status.modules.volume as volume_module

    started = []
    module = make_module(volume_module.Py3status, device=device, cache_timeout=10)
    module._start_pulse_watcher = lambda: started.append(1)
    module.post_config_hook()

    assert started == []
    assert module._watcher is None
    assert module.cache_timeout == 10


@pytest.mark.parametrize("device", ["default", "pulse", "pulse:1"])
def test_volume_without_cache_timeout_starts_the_watcher(make_module, real_pulse_watcher, device):
    import py3status.i3status.modules.volume as volume_module

    started = []
    module = make_module(volume_module.Py3status, device=device)
    module.py3._get_config_setting = lambda name, default=None: 5
    module._start_pulse_watcher = lambda: started.append(1)
    module.post_config_hook()

    assert started == [1]
