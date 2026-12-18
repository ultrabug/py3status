"""Tests for the cpu_usage i3status-compatible module."""

import pytest


@pytest.fixture(autouse=True)
def one_cpu(monkeypatch):
    """The fixtures below describe a single CPU, configured and online."""
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    counts = {"conf": 1, "online": 1}
    monkeypatch.setattr(CpuUsage, "_nprocs_conf", staticmethod(lambda: counts["conf"]))
    monkeypatch.setattr(CpuUsage, "_nprocs", staticmethod(lambda: counts["online"]))
    return counts


def fake_proc_stat(cpu_lines):
    """cpu_lines: dict of cpu_index -> (user, nice, system, idle)."""
    lines = ["cpu  0 0 0 0 0 0 0 0 0 0\n"]
    for idx in sorted(cpu_lines):
        user, nice, system, idle = cpu_lines[idx]
        lines.append(f"cpu{idx} {user} {nice} {system} {idle} 0 0 0 0 0 0\n")
    return "".join(lines)


def test_cpu_usage_percent_truncates_toward_zero_like_c():
    # C's divisions truncate where // floors; they disagree once a regressing
    # idle counter (eg CPU hot-unplug) makes the numerator negative
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    prev = (0, 0, 0, 0, 0)  # idle=0, total=0
    curr = (0, 0, 0, 10, 3)  # idle=10, total=3 -> diff_idle=10, diff_total=3

    assert CpuUsage._usage_percent(prev, curr) == -232


def test_cpu_usage_first_call_is_average_since_boot(make_module, tmp_path):
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    stat_file = tmp_path / "stat"
    # total=150+850=1000, idle=850 -> 15% average usage since boot
    stat_file.write_text(fake_proc_stat({0: (150, 0, 0, 850)}))

    module = make_module(CpuUsage, path=str(stat_file), format="%usage %cpu0")
    module.post_config_hook()

    result = module.cpu_usage()

    assert result["full_text"] == "15% 15%"


def test_cpu_usage_second_call_uses_delta_since_previous_call(make_module, tmp_path):
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    stat_file = tmp_path / "stat"
    stat_file.write_text(fake_proc_stat({0: (500, 0, 350, 850)}))

    module = make_module(CpuUsage, path=str(stat_file), format="%usage")
    module.post_config_hook()
    module.cpu_usage()  # first call establishes the baseline

    # advance by total=100, idle=50 -> 50% busy over this interval
    stat_file.write_text(fake_proc_stat({0: (525, 0, 375, 900)}))
    result = module.cpu_usage()

    assert result["full_text"] == "50%"


def test_cpu_usage_above_threshold_colors_bad(make_module, tmp_path):
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    stat_file = tmp_path / "stat"
    stat_file.write_text(fake_proc_stat({0: (1000, 0, 0, 0)}))

    module = make_module(CpuUsage, path=str(stat_file), max_threshold=50)
    module.post_config_hook()

    result = module.cpu_usage()

    assert result["full_text"] == "100%"
    assert result["color"] == "#FF0000"


def test_cpu_usage_degraded_threshold_colors_degraded(make_module, tmp_path):
    # 60% usage: at/above degraded_threshold (50) but below max_threshold (95)
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    stat_file = tmp_path / "stat"
    stat_file.write_text(fake_proc_stat({0: (600, 0, 0, 400)}))

    module = make_module(CpuUsage, path=str(stat_file), degraded_threshold=50, max_threshold=95)
    module.py3.COLOR_DEGRADED = "#FFFF00"
    module.post_config_hook()

    result = module.cpu_usage()

    assert result["full_text"] == "60%"
    assert result["color"] == "#FFFF00"


def test_cpu_usage_max_threshold_wins_over_degraded_threshold(make_module, tmp_path):
    # matches the docstring's own claim: color_bad takes precedence over
    # color_degraded when both thresholds are crossed by the same usage
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    stat_file = tmp_path / "stat"
    stat_file.write_text(fake_proc_stat({0: (600, 0, 0, 400)}))

    module = make_module(CpuUsage, path=str(stat_file), degraded_threshold=10, max_threshold=50)
    module.py3.COLOR_DEGRADED = "#FFFF00"
    module.post_config_hook()

    result = module.cpu_usage()

    assert result["full_text"] == "60%"
    assert result["color"] == "#FF0000"


def test_cpu_usage_format_above_degraded_threshold_swaps_format(make_module, tmp_path):
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    stat_file = tmp_path / "stat"
    stat_file.write_text(fake_proc_stat({0: (600, 0, 0, 400)}))

    module = make_module(
        CpuUsage,
        path=str(stat_file),
        degraded_threshold=50,
        max_threshold=95,
        format_above_degraded_threshold="high: %usage",
    )
    module.post_config_hook()

    assert module.cpu_usage()["full_text"] == "high: 60%"


def test_cpu_usage_path_defaults_to_real_proc_stat_when_unset(make_module):
    # path is kept off the class body; post_config_hook() still defaults it
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    module = make_module(CpuUsage)
    module.post_config_hook()

    assert module.path == "/proc/stat"


def test_cpu_usage_path_unreadable(make_module, tmp_path):
    # matches i3status: an unreadable path outputs
    # "cant read cpu usage" with no color (src/print_cpu_usage.c)
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    module = make_module(CpuUsage, path=str(tmp_path / "missing"))
    module.post_config_hook()

    result = module.cpu_usage()

    assert result["full_text"] == "cant read cpu usage"
    assert "color" not in result


def test_cpu_usage_cpu_without_number_prints_nothing(make_module, tmp_path):
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    stat_file = tmp_path / "stat"
    stat_file.write_text(fake_proc_stat({0: (150, 0, 0, 850)}))
    module = make_module(CpuUsage, path=str(stat_file), format="[%cpu]")
    module.post_config_hook()

    assert module.cpu_usage()["full_text"] == "[]"


def test_cpu_usage_empty_stat_file(make_module, tmp_path):
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    stat_file = tmp_path / "stat"
    stat_file.write_text("")
    module = make_module(CpuUsage, path=str(stat_file))
    module.post_config_hook()

    assert module.cpu_usage()["full_text"] == "cant read cpu usage"


def test_cpu_usage_offline_cpu_adds_nothing_to_the_interval(make_module, tmp_path, one_cpu):
    # an offline CPU's /proc/stat line disappears; i3status keeps its previous
    # counters (memcpy), so it adds a zero delta
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    one_cpu.update(conf=2, online=2)
    stat_file = tmp_path / "stat"
    stat_file.write_text(fake_proc_stat({0: (100, 0, 0, 100), 1: (5000, 0, 0, 5000)}))
    module = make_module(CpuUsage, path=str(stat_file), format="%usage %cpu0 %cpu1")
    module.post_config_hook()
    module.cpu_usage()

    one_cpu["online"] = 1  # cpu1 goes offline
    stat_file.write_text(fake_proc_stat({0: (175, 0, 0, 125)}))

    assert module.cpu_usage()["full_text"] == "75% 75% 00%"

    one_cpu["online"] = 2  # and back: measured from where it left off
    stat_file.write_text(fake_proc_stat({0: (200, 0, 0, 200), 1: (5050, 0, 0, 5050)}))

    assert module.cpu_usage()["full_text"] == "38% 25% 50%"


def test_cpu_usage_cpu_beyond_configured_count_prints_nothing(make_module, tmp_path):
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    stat_file = tmp_path / "stat"
    stat_file.write_text(fake_proc_stat({0: (150, 0, 0, 850)}))
    module = make_module(CpuUsage, path=str(stat_file), format="[%cpu1|%cpu-1|%cpu 0]")
    module.post_config_hook()

    # sscanf's %d skips whitespace, so "%cpu 0" is cpu0
    assert module.cpu_usage()["full_text"] == "[||15%]"


def test_cpu_usage_missing_online_cpu_line_is_an_error(make_module, tmp_path, one_cpu):
    # i3status reads exactly get_nprocs() cpu lines; a short file is
    # "cant read cpu usage", and leaves the previous counters alone
    from py3status.i3status.modules.cpu_usage import Py3status as CpuUsage

    stat_file = tmp_path / "stat"
    stat_file.write_text(fake_proc_stat({0: (150, 0, 0, 850)}))
    module = make_module(CpuUsage, path=str(stat_file))
    module.post_config_hook()
    module.cpu_usage()

    one_cpu.update(conf=2, online=2)
    assert module.cpu_usage()["full_text"] == "cant read cpu usage"
    one_cpu.update(conf=1, online=1)
    stat_file.write_text(fake_proc_stat({0: (200, 0, 0, 900)}))
    assert module.cpu_usage()["full_text"] == "50%"
