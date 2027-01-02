"""Tests for the cpu_temperature i3status-compatible module."""


def test_cpu_temperature_default_format(make_module, tmp_path):
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    temp_file = tmp_path / "temp"
    temp_file.write_text("58000\n")
    module = make_module(CpuTemp, path=str(temp_file))
    module.post_config_hook()

    result = module.cpu_temperature()

    assert result["full_text"] == "58 C"
    assert "color" not in result


def test_cpu_temperature_above_threshold_colors_bad(make_module, tmp_path):
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    temp_file = tmp_path / "temp"
    temp_file.write_text("90000\n")
    module = make_module(CpuTemp, path=str(temp_file), max_threshold=75)
    module.post_config_hook()

    result = module.cpu_temperature()

    assert result["full_text"] == "90 C"
    assert result["color"] == "#FF0000"


def test_cpu_temperature_format_above_threshold_swaps_format(make_module, tmp_path):
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    temp_file = tmp_path / "temp"
    temp_file.write_text("90000\n")
    module = make_module(
        CpuTemp, path=str(temp_file), max_threshold=75, format_above_threshold="hot: %degrees"
    )
    module.post_config_hook()

    result = module.cpu_temperature()

    assert result["full_text"] == "hot: 90"
    assert result["color"] == "#FF0000"


def test_cpu_temperature_invalid_shows_question_mark(make_module, tmp_path):
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    temp_file = tmp_path / "temp"
    temp_file.write_text("-1\n")
    module = make_module(CpuTemp, path=str(temp_file))
    module.post_config_hook()

    result = module.cpu_temperature()

    assert result["full_text"] == "? C"


def test_cpu_temperature_sub_one_degree_shows_zero_not_question_mark(make_module, tmp_path):
    # "?" is decided on the raw millidegrees (temp <= 0): 500 truncates to 0 degrees
    # but is still a valid reading
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    temp_file = tmp_path / "temp"
    temp_file.write_text("500\n")
    module = make_module(CpuTemp, path=str(temp_file))
    module.post_config_hook()

    result = module.cpu_temperature()

    assert result["full_text"] == "0 C"


def test_cpu_temperature_unreadable_path(make_module):
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    module = make_module(CpuTemp, path="/nonexistent-xyz")
    module.post_config_hook()

    result = module.cpu_temperature()

    assert result["full_text"] == "can't read temp"


def test_cpu_temperature_garbage_content_shows_question_mark(make_module, tmp_path):
    # strtol() yields 0 for unparsable content, which is shown as "?"; only
    # an unreadable file is an error
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    temp_file = tmp_path / "temp"
    temp_file.write_text("n/a\n")
    module = make_module(CpuTemp, path=str(temp_file))
    module.post_config_hook()

    assert module.cpu_temperature()["full_text"] == "? C"


def test_cpu_temperature_path_expands_tilde(make_module, tmp_path, monkeypatch):
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    (tmp_path / "temp").write_text("61000\n")
    monkeypatch.setenv("HOME", str(tmp_path))
    module = make_module(CpuTemp, path="~/t*")
    module.post_config_hook()

    assert module.cpu_temperature()["full_text"] == "61 C"


def test_cpu_temperature_percent_d_in_custom_path_is_not_substituted(make_module, tmp_path):
    # real i3status (GLOB_NOCHECK) opens the pattern as written, so "%d" is only
    # replaced for the default path
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    (tmp_path / "t0").write_text("61000\n")
    module = make_module(CpuTemp, path=str(tmp_path / "t%d"), zone=0)
    module.post_config_hook()

    assert module.cpu_temperature()["full_text"] == "can't read temp"


def test_cpu_temperature_default_path_uses_zone():
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    assert CpuTemp._resolve_path(None, 3) == "/sys/class/thermal/thermal_zone3/temp"


def test_cpu_temperature_non_utf8_content_is_not_a_crash(make_module, tmp_path):
    # slurp() reads raw bytes; strtol() stops at the first non-digit
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    temp = tmp_path / "temp"
    temp.write_bytes(b"42000\xff\xfe")
    module = make_module(CpuTemp, path=str(temp))
    module.post_config_hook()

    assert module.cpu_temperature()["full_text"] == "42 C"


def test_cpu_temperature_huge_reading_uses_exact_division(make_module, tmp_path):
    # long division in C; a float division would round 999999999999999
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    temp = tmp_path / "temp"
    temp.write_bytes(b"999999999999999")
    module = make_module(CpuTemp, path=str(temp), format="%degrees")
    module.post_config_hook()

    assert module.cpu_temperature()["full_text"] == "999999999999"


def test_cpu_temperature_empty_path_is_not_the_default():
    # only a NULL path means the thermal_zone%d default; "" is a path
    from py3status.i3status.modules.cpu_temperature import Py3status as CpuTemp

    assert CpuTemp._resolve_path("", 3) == ""
