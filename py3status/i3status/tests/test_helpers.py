"""Tests for shared i3status-compatible helpers (py3status/i3status/helpers.py)."""

import math
from unittest.mock import Mock

import pytest

import py3status.i3status.helpers as helpers_module

format_placeholders = helpers_module.format_placeholders
translate_instance = helpers_module.translate_instance


def test_format_placeholders_prefers_longer_overlapping_name_first():
    # %percentage_used is a prefix of %percentage_used_of_avail; the more
    # specific name must be listed (and therefore matched) first
    placeholders = [
        ("%percentage_used_of_avail", "AVAIL"),
        ("%percentage_used", "USED"),
    ]
    assert (
        format_placeholders("%percentage_used_of_avail and %percentage_used", placeholders)
        == "AVAIL and USED"
    )


def test_require_config_raises_naming_every_missing_key_in_order():
    from py3status.i3status.helpers import require_config

    with pytest.raises(Exception, match="missing title, path"):
        require_config(title=None, path=None)


def test_require_config_names_only_the_missing_keys():
    from py3status.i3status.helpers import require_config

    with pytest.raises(Exception, match="^missing path$"):
        require_config(title="set", path=None)


def test_require_config_passes_when_nothing_missing():
    from py3status.i3status.helpers import require_config

    require_config(title="set", path="also set")  # no raise


def test_select_format_uses_override_only_when_set_and_requested():
    from py3status.i3status.helpers import select_format

    assert select_format("base", "override", True) == "override"
    assert select_format("base", "override", False) == "base"
    assert select_format("base", None, True) == "base"
    assert select_format("base", None, False) == "base"


def test_resolve_cache_timeout_prefers_explicit_module_setting():
    py3 = Mock()
    py3._get_config_setting = Mock(return_value=7)

    assert helpers_module.resolve_cache_timeout(py3, 3) == 3
    py3._get_config_setting.assert_not_called()


def test_resolve_cache_timeout_falls_back_to_general_interval():
    py3 = Mock()
    py3._get_config_setting = Mock(return_value=7)

    assert helpers_module.resolve_cache_timeout(py3, None) == 7
    py3._get_config_setting.assert_called_once_with("interval", 5)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("disk /home", {"path": "/home"}),
        ("disk /", {"path": "/"}),
        ("cpu_temperature 0", {"zone": 0}),
        ("cpu_temperature 2", {"zone": 2}),
        ("ethernet eth0", {"interface": "eth0"}),
        ("ethernet _first_", {"interface": "_first_"}),
        ("wireless wlan0", {"interface": "wlan0"}),
        ("wireless _first_", {"interface": "_first_"}),
        ("battery 0", {"number": "0"}),
        ("battery all", {"number": "all"}),
        ("battery ALL", {"number": "ALL"}),
        ("run_watch VPN", {"title": "VPN"}),
        ("path_exists VPN", {"title": "VPN"}),
        ("read_file UPTIME", {"title": "UPTIME"}),
    ],
)
def test_translate_instance(name, expected):
    assert translate_instance(name) == expected


def test_translate_instance_cpu_temperature_non_numeric_falls_back_to_zero():
    # matches real i3status's atoi(title): non-numeric input silently
    # becomes 0 rather than raising
    assert translate_instance("cpu_temperature abc") == {"zone": 0}


def test_translate_instance_cpu_temperature_zone_is_atoi():
    # i3status.c: .zone = atoi(title): leading digits count, junk after
    # them is ignored
    assert translate_instance("cpu_temperature 1a") == {"zone": 1}
    assert translate_instance("cpu_temperature -2") == {"zone": -2}


@pytest.mark.parametrize(
    "name",
    [
        "load",
        "cpu_usage",
        "ddate",
        "ipv6",
        "time",
        "disk",
        "battery",
        "ethernet",
        "wireless",
        "cpu_temperature",
        "run_watch",
        "path_exists",
        "read_file",
    ],
)
def test_translate_instance_no_instance_given_returns_empty(name):
    assert translate_instance(name) == {}


@pytest.mark.parametrize(
    "name",
    [
        "tztime local",
        "volume master",
    ],
)
def test_translate_instance_title_not_derived_for_these_modules(name):
    # i3status uses these two titles only as i3bar instance metadata (INSTANCE());
    # timezone/device/mixer are separate config keys
    assert translate_instance(name) == {}


def test_translate_instance_unknown_module_returns_empty():
    assert translate_instance("some_third_party_module instance") == {}


def test_c_strtol_saturates_like_strtol():
    from py3status.i3status.helpers import c_strtol

    assert c_strtol("99999999999999999999") == 2**63 - 1
    assert c_strtol("-99999999999999999999") == -(2**63)


def test_c_int_wraps_like_a_c_int_assignment():
    from py3status.i3status.helpers import c_atoi, c_int

    assert c_int(4294967297) == 1
    assert c_int(2**31) == -(2**31)
    assert c_int(-1) == -1
    assert c_atoi("4294967297") == 1


def test_c_idiv_truncates_toward_zero_unlike_floor_division():
    from py3status.i3status.helpers import c_idiv

    # negative numerator, positive denominator: C truncates toward zero,
    # Python's // floors toward negative infinity; they disagree here
    assert c_idiv(-6950, 100) == -69
    assert (-6950) // 100 == -70  # floor division

    # exact and same-sign divisions agree with plain floor division
    assert c_idiv(-6900, 100) == -69
    assert c_idiv(6950, 100) == 69
    assert c_idiv(0, 100) == 0


def test_strftime_refresh_interval_detects_seconds():
    from py3status.i3status.helpers import strftime_refresh_interval

    for shown in ("%H:%M:%S", "%T", "%s", "%c", "%X", "%r", "%-S", "%OS", "%_S", "%f", "%H:%M %S"):
        assert strftime_refresh_interval(shown) == 1, shown


def test_strftime_refresh_interval_is_a_minute_without_seconds():
    from py3status.i3status.helpers import strftime_refresh_interval

    for shown in ("%H:%M", "%Y-%m-%d", "%a %b %d", "%I:%M %p", "%%S", "%%T at %H:%M", ""):
        assert strftime_refresh_interval(shown) == 60, shown


def test_strftime_refresh_interval_literal_percent_does_not_hide_a_directive():
    from py3status.i3status.helpers import strftime_refresh_interval

    assert strftime_refresh_interval("100%% at %S") == 1
    assert strftime_refresh_interval("%%%S") == 1


def test_escape_markup_matches_i3status():
    from py3status.i3status.helpers import escape_markup

    assert escape_markup("Tom & \"Jerry's\" <b>") == "Tom &amp; &quot;Jerry&apos;s&quot; &lt;b&gt;"
    # control characters become &#xN;, but tab, newline and carriage return stay
    assert escape_markup("a\x01b\x1fc") == "a&#x1;b&#x1f;c"
    assert escape_markup("\t\n\r") == "\t\n\r"
    assert escape_markup("plain café") == "plain café"


def test_markup_is_pango_only_for_pango():
    from unittest.mock import Mock

    from py3status.i3status.helpers import markup_is_pango

    for value, expected in (("pango", True), ("PANGO", True), ("none", False), (None, False)):
        py3 = Mock()
        py3._get_config_setting.return_value = value
        assert markup_is_pango(py3) is expected, value


def test_resolve_cache_timeout_precedence():
    from types import SimpleNamespace

    from py3status.i3status.helpers import resolve_cache_timeout

    configured = SimpleNamespace(_get_config_setting=lambda name, default=None: 9)
    unset = SimpleNamespace(_get_config_setting=lambda name, default=None: default)

    assert resolve_cache_timeout(configured, 3) == 3  # the module's own wins
    assert resolve_cache_timeout(configured, None) == 9  # then the configured interval
    assert resolve_cache_timeout(unset, None) == 5  # then py3status' own default


@pytest.mark.parametrize(
    ("name", "module", "single"),
    [
        ("load", True, True),
        ("time", True, True),
        ("memory", True, True),
        ("disk /", True, False),
        ("tztime local", True, False),
        ("battery 0", True, False),
        ("static_string", False, False),
        ("some_module instance", False, False),
        ("general", False, False),
    ],
)
def test_i3status_name_classification(name, module, single):
    assert helpers_module.is_i3status_module_name(name) is module
    assert helpers_module.is_i3status_single_name(name) is single


def test_i3status_module_names_do_not_overlap_between_single_and_instance():
    from py3status.i3status.constants import (
        I3S_INSTANCE_MODULES,
        I3S_MODULE_NAMES,
        I3S_SINGLE_NAMES,
    )

    assert not set(I3S_SINGLE_NAMES) & set(I3S_INSTANCE_MODULES)
    assert set(I3S_MODULE_NAMES) == set(I3S_SINGLE_NAMES) | set(I3S_INSTANCE_MODULES)


@pytest.mark.parametrize(
    ("fmt", "args", "expected"),
    [
        ("%g %cb/s", (1.5, "M"), "1.5 Mb/s"),
        # C's snprintf() ignores unused trailing arguments
        ("%.1f", (1.25, "M"), "1.2"),
        ("plain", (1.0, "M"), "plain"),
        ("100%%", (1.0,), "100%"),
    ],
)
def test_c_printf_tolerates_unused_arguments(fmt, args, expected):
    from py3status.i3status.helpers import c_printf

    assert c_printf(fmt, *args) == expected


@pytest.mark.parametrize(
    ("value", "fmt", "expected"),
    [
        # as glibc prints them: inf, -inf, and the
        # sign-bit-set NaN that x86 float 0/0 yields
        (math.inf, "%.02f%s", "inf%"),
        (-math.inf, "%.02f%s", "-inf%"),
        (-math.nan, "%.02f%s", "-nan%"),
        (math.nan, "%.02f%s", "nan%"),
        (-math.nan, "%F%s", "-NAN%"),
        (42.5, "%.00f%s", "42%"),
    ],
)
def test_format_pct_prints_non_finite_values_like_glibc(value, fmt, expected):
    from py3status.i3status.helpers import format_pct

    assert format_pct(fmt, value) == expected


@pytest.mark.parametrize("value", [math.nan, -math.nan, math.inf, -math.inf])
def test_format_pct_integer_conversion_of_non_finite_value_does_not_crash(value):
    # undefined behavior in C (a double read as %d), so no output to match
    from py3status.i3status.helpers import format_pct

    assert format_pct("%3d%s", value) == "  0%"


@pytest.mark.parametrize(
    "module, option, value, expected",
    [
        ("battery 0", "hide_seconds", "no", False),
        ("battery 0", "hide_seconds", "Off", False),
        ("battery 0", "hide_seconds", "false", False),
        ("load", "separator", "yes", True),
        ("load", "separator", "ON", True),
        ("load", "separator", "True", True),
        ("load", "separator", False, False),
        ("load", "max_threshold", "5", 5),
        ("load", "max_threshold", "0.5", 0.5),
        ("load", "max_threshold", "-1", -1),
        ("read_file x", "max_characters", "0x10", 16),
        ("read_file x", "max_characters", 3, 3),
        # min_width can be a text to measure
        ("load", "min_width", "100", 100),
        ("load", "min_width", "CPU: 100%", "CPU: 100%"),
        ("load", "align", "Right", "right"),
        # can't be converted
        ("battery 0", "hide_seconds", "maybe", "maybe"),
        ("load", "max_threshold", "", ""),
        ("load", "max_threshold", None, None),
        # text options keep their text
        ("load", "format", "no", "no"),
        ("load", "format", "5", "5"),
        ("memory", "threshold_degraded", "10", "10"),
    ],
)
def test_convert_option(module, option, value, expected):
    from py3status.i3status.helpers import convert_option

    result = convert_option(module, option, value)
    assert result == expected
    assert type(result) is type(expected)
