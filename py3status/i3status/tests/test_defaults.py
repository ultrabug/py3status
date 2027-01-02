"""
Every module's config defaults vs i3status 2.15's cfg_opt_t tables.

Not covered here:
- Keys that come from the section title in i3status (disk's path,
  cpu_temperature's zone, ethernet/wireless's interface); see each Notes.
- cpu_usage's path and battery's integer_battery_capacity, kept off the
  class body; their tests check the defaults by behavior.
- A bare `order += "battery 0"` with no section prints nothing in i3status;
  py3status always runs a module on its class defaults.
"""

import pytest

REAL_I3STATUS_DEFAULTS = {
    "run_watch": {"format": "%title: %status", "format_down": None, "pidfile": None},
    "path_exists": {"format": "%title: %status", "format_down": None, "path": None},
    "wireless": {
        "format_up": "W: (%quality at %essid, %bitrate) %ip",
        "format_down": "W: down",
        "format_bitrate": "%g %cb/s",
        "format_noise": "%3d%s",
        "format_quality": "%3d%s",
        "format_signal": "%3d%s",
    },
    "ethernet": {"format_up": "E: %ip (%speed)", "format_down": "E: down"},
    "ipv6": {"format_up": "%ip", "format_down": "no IPv6"},
    "battery": {
        "format": "%status %percentage %remaining",
        "format_down": "No battery",
        "format_percentage": "%.02f%s",
        "status_chr": "CHR",
        "status_bat": "BAT",
        "status_unk": "UNK",
        "status_full": "FULL",
        "status_idle": "IDLE",
        "path": "/sys/class/power_supply/BAT%d/uevent",
        "low_threshold": 30,
        "threshold_type": "time",
        "last_full_capacity": False,
        "hide_seconds": True,
    },
    "time": {"format": "%Y-%m-%d %H:%M:%S"},
    "tztime": {
        "format": "%Y-%m-%d %H:%M:%S %Z",
        "timezone": "",
        "locale": "",
        "format_time": None,
        "hide_if_equals_localtime": False,
    },
    "ddate": {"format": "%{%a, %b %d%}, %Y%N - %H"},
    "load": {"format": "%1min %5min %15min", "format_above_threshold": None, "max_threshold": 5},
    "memory": {
        "format": "%used %free %available",
        "format_degraded": None,
        "threshold_degraded": None,
        "threshold_critical": None,
        "memory_used_method": "classical",
        "unit": "auto",
        "decimals": 1,
    },
    "cpu_usage": {
        "format": "%usage",
        "format_above_threshold": None,
        "format_above_degraded_threshold": None,
        "max_threshold": 95,
        "degraded_threshold": 90,
    },
    "cpu_temperature": {
        "format": "%degrees C",
        "format_above_threshold": None,
        "max_threshold": 75,
    },
    "disk": {
        "format": "%free",
        "format_below_threshold": None,
        "prefix_type": "binary",
        "threshold_type": "percentage_avail",
        "low_threshold": 0,
    },
    "volume": {
        "format": "♪: %volume",
        "format_muted": "♪: 0%%",
        "device": "default",
        "mixer": "Master",
        "mixer_idx": 0,
    },
    "read_file": {
        "format": "%content",
        "format_bad": "%title - %errno: %error",
        "path": None,
        "max_characters": 255,
    },
}


def _module_class(module_name):
    import importlib

    module = importlib.import_module(f"py3status.i3status.modules.{module_name}")
    return module.Py3status


@pytest.mark.parametrize(
    ("module_name", "key", "expected"),
    [
        (module_name, key, expected)
        for module_name, keys in REAL_I3STATUS_DEFAULTS.items()
        for key, expected in keys.items()
    ],
)
def test_default_matches_real_i3status(module_name, key, expected):
    cls = _module_class(module_name)
    assert getattr(cls, key) == expected


def test_option_type_is_the_type_of_the_default():
    from py3status.i3status.helpers import option_type

    for module, defaults in REAL_I3STATUS_DEFAULTS.items():
        for option, default in defaults.items():
            expected = str if default is None else type(default)
            assert option_type(module, option) is expected, (module, option)


@pytest.mark.parametrize(
    "module, option, expected",
    [
        ("cpu_usage", "path", str),
        ("battery 0", "integer_battery_capacity", bool),
        ("load", "separator", bool),
        # py3status's own
        ("load", "cache_timeout", None),
        ("load", "format_module", None),
        ("load", "on_click 1", None),
        ("load", "color_bad", None),
    ],
)
def test_option_type(module, option, expected):
    from py3status.i3status.helpers import option_type

    assert option_type(module, option) is expected
