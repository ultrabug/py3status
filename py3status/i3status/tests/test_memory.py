"""Tests for the memory i3status-compatible module."""

import pytest

FAKE_MEMINFO = """MemTotal:       61335600 kB
MemFree:        32463420 kB
MemAvailable:   54205932 kB
Buffers:            3704 kB
Cached:         21069672 kB
Shmem:            159768 kB
Other:                 0 kB
"""


def test_memory_default_format(make_module, monkeypatch):
    from py3status.i3status.modules.memory import Py3status as Memory

    module = make_module(Memory)
    monkeypatch.setattr(
        module,
        "_read_meminfo",
        lambda: {
            "total": 61335600 * 1024,
            "free": 32463420 * 1024,
            "available": 54205932 * 1024,
            "buffers": 3704 * 1024,
            "cached": 21069672 * 1024,
            "shared": 159768 * 1024,
        },
    )
    module.post_config_hook()

    result = module.memory()

    assert result["full_text"] == "7.4 GiB 31.0 GiB 51.7 GiB"
    assert "color" not in result


def test_memory_negative_used_does_not_wrap_like_c_unsigned_long(make_module, monkeypatch):
    # free+buffers+cached > total makes used negative; i3status's unsigned
    # ram_used wraps instead, which this module doesn't copy
    from py3status.i3status.modules.memory import Py3status as Memory

    module = make_module(Memory, format="%used")
    monkeypatch.setattr(
        module,
        "_read_meminfo",
        lambda: {
            "total": 1000,
            "free": 800,
            "available": 900,
            "buffers": 800,
            "cached": 800,
            "shared": 0,
        },
    )
    module.post_config_hook()

    assert module.memory()["full_text"] == "-1400.0 B"


def test_memory_threshold_critical_colors_bad_and_uses_format_degraded(make_module, monkeypatch):
    from py3status.i3status.modules.memory import Py3status as Memory

    module = make_module(Memory, threshold_critical="10%", format_degraded="LOW MEMORY")
    monkeypatch.setattr(
        module,
        "_read_meminfo",
        lambda: {
            "total": 1000 * 1024,
            "free": 100 * 1024,
            "available": 50 * 1024,
            "buffers": 0,
            "cached": 0,
            "shared": 0,
        },
    )
    module.post_config_hook()

    result = module.memory()

    assert result["full_text"] == "LOW MEMORY"
    assert result["color"] == "#FF0000"


def test_memory_threshold_degraded_alone_colors_degraded(make_module, monkeypatch):
    from py3status.i3status.modules.memory import Py3status as Memory

    module = make_module(Memory, threshold_degraded="10%")
    module.py3.COLOR_DEGRADED = "#FFFF00"
    monkeypatch.setattr(
        module,
        "_read_meminfo",
        lambda: {
            "total": 1000 * 1024,
            "free": 50 * 1024,
            "available": 50 * 1024,  # 5% available, below the 10% threshold
            "buffers": 0,
            "cached": 0,
            "shared": 0,
        },
    )
    module.post_config_hook()

    result = module.memory()

    assert result["color"] == "#FFFF00"


def test_memory_threshold_critical_wins_over_degraded(make_module, monkeypatch):
    # matches the docstring's own claim: color_bad takes precedence over
    # color_degraded when both thresholds are crossed by the same reading
    from py3status.i3status.modules.memory import Py3status as Memory

    module = make_module(Memory, threshold_degraded="20%", threshold_critical="10%")
    module.py3.COLOR_DEGRADED = "#FFFF00"
    monkeypatch.setattr(
        module,
        "_read_meminfo",
        lambda: {
            "total": 1000 * 1024,
            "free": 50 * 1024,
            "available": 50 * 1024,  # 5% available: below both thresholds
            "buffers": 0,
            "cached": 0,
            "shared": 0,
        },
    )
    module.post_config_hook()

    result = module.memory()

    assert result["color"] == "#FF0000"


def test_memory_threshold_with_byte_suffix(make_module, monkeypatch):
    # threshold_critical/degraded aren't only percentages: a bare integer
    # optionally suffixed with T/G/M/K is a byte count
    from py3status.i3status.modules.memory import Py3status as Memory

    module = make_module(Memory, threshold_critical="500M")
    monkeypatch.setattr(
        module,
        "_read_meminfo",
        lambda: {
            "total": 1000 * 1024 * 1024,
            "free": 100 * 1024 * 1024,
            "available": 100 * 1024 * 1024,  # 100 MiB, below the 500M threshold
            "buffers": 0,
            "cached": 0,
            "shared": 0,
        },
    )
    module.post_config_hook()

    result = module.memory()

    assert result["color"] == "#FF0000"


def test_memory_used_method_memavailable_changes_the_computed_used(make_module, monkeypatch):
    from py3status.i3status.modules.memory import Py3status as Memory

    meminfo = {
        "total": 1000,
        "free": 200,
        "available": 800,
        "buffers": 50,
        "cached": 50,
        "shared": 0,
    }

    classical = make_module(Memory, format="%used", memory_used_method="classical")
    monkeypatch.setattr(classical, "_read_meminfo", lambda: meminfo)
    classical.post_config_hook()
    # total - free - buffers - cached = 1000 - 200 - 50 - 50 = 700
    assert classical.memory()["full_text"] == "700.0 B"

    from_available = make_module(Memory, format="%used", memory_used_method="memavailable")
    monkeypatch.setattr(from_available, "_read_meminfo", lambda: meminfo)
    from_available.post_config_hook()
    # total - available = 1000 - 800 = 200
    assert from_available.memory()["full_text"] == "200.0 B"


def test_memory_meminfo_unreadable(make_module, monkeypatch):
    # matches i3status: /proc/meminfo missing/unreadable
    # outputs "can't read memory" with no color (src/print_mem.c)
    from py3status.i3status.modules.memory import Py3status as Memory

    def raise_oserror():
        raise OSError("no such file")

    module = make_module(Memory)
    monkeypatch.setattr(module, "_read_meminfo", raise_oserror)
    module.post_config_hook()

    result = module.memory()

    assert result["full_text"] == "can't read memory"
    assert "color" not in result


def test_memory_meminfo_missing_required_field(make_module, monkeypatch):
    # matches real i3status: a truncated/malformed /proc/meminfo (missing
    # one of the required fields) is treated the same as unreadable
    from py3status.i3status.modules.memory import Py3status as Memory

    module = make_module(Memory)
    monkeypatch.setattr(module, "_read_meminfo", lambda: {"total": 1000, "free": 500})
    module.post_config_hook()

    result = module.memory()

    assert result["full_text"] == "can't read memory"
    assert "color" not in result


def test_memory_used_method_matches_by_prefix(make_module):
    from py3status.i3status.modules.memory import Py3status as Memory

    module = make_module(Memory, memory_used_method="memavailable_whatever")
    module.post_config_hook()

    assert module._used_from_available is True


def test_memory_used_method_unknown_value_raises(make_module):
    import pytest

    from py3status.i3status.modules.memory import Py3status as Memory

    module = make_module(Memory, memory_used_method="bogus")

    with pytest.raises(Exception, match="memory_used_method = bogus"):
        module.post_config_hook()


def test_memory_negative_decimals_behave_like_c_printf():
    from py3status.i3status.modules.memory import Py3status as Memory

    assert Memory._print_bytes_human(1536, "auto", -1) == "1.500000 KiB"


def _meminfo(total_kb, free_kb):
    return lambda: {
        "total": total_kb * 1024,
        "free": free_kb * 1024,
        "available": free_kb * 1024,
        "buffers": 0,
        "cached": 0,
        "shared": 0,
    }


def test_memory_percentage_is_narrowed_to_a_c_float(make_module, monkeypatch):
    # print_percentage() takes a float: 99.85000062848898 becomes 99.849998...,
    # so C prints 99.8% where the double would round to 99.9%
    from py3status.i3status.modules.memory import Py3status as Memory

    module = make_module(Memory, format="%percentage_free")
    monkeypatch.setattr(module, "_read_meminfo", _meminfo(716003, 714929))
    module.post_config_hook()

    assert module.memory()["full_text"] == "99.8%"


def test_memory_unquoted_numeric_threshold_is_accepted(make_module, monkeypatch):
    # `threshold_degraded = 1000000000` is a string to libconfuse, but
    # py3status's config parser hands the module an int
    from py3status.i3status.modules.memory import Py3status as Memory

    module = make_module(Memory, threshold_degraded=2000 * 1024)
    module.py3.COLOR_DEGRADED = "#FFFF00"
    monkeypatch.setattr(module, "_read_meminfo", _meminfo(4000, 1000))
    module.post_config_hook()

    assert module.memory()["color"] == "#FFFF00"


@pytest.mark.parametrize(
    ("threshold", "expected"),
    [
        # memory_absolute(): strtoul() then a switch on the next non-space
        ("10%", 409),  # of a 4096-byte total
        (" 10 %", 409),  # strtoul skips leading whitespace, then isspace()
        ("2k", 2048),
        ("1 G", 1024**3),
        ("1t", 1024**4),
        ("5x", 5),  # an unknown suffix is plain bytes
        ("G", 0),  # no digits: endptr stays put, so "G" still multiplies 0
        ("-1", 2**64 - 1),  # strtoul negates as unsigned long
        ("-1%", (4096 * (2**64 - 1) % 2**64) // 100),  # and wraps from there
        ("99999999999999999999k", (2**64 - 1) * 1024 % 2**64),  # saturates, then wraps
    ],
)
def test_memory_threshold_parsing_matches_memory_absolute(threshold, expected):
    from py3status.i3status.modules.memory import Py3status as Memory

    parsed = Memory._parse_threshold(threshold)

    assert Memory._threshold_bytes(parsed, 4096) == expected
