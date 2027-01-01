"""
i3status's own test cases, run from config text to output.

The configs, files and expected outputs come from
https://github.com/i3/i3status/tree/master/testcases
(BSD license, Copyright 2009 Michael Stapelberg and contributors).

Not included:
- 020-percentliteral-path_exists: it sets no path. i3status prints the format,
  we report the missing path.
- 020-percentliteral-tztime: i3status reads the unknown "%haz literal%" as
  plain text only because of a bug with %time.
- 020-percentliteral-volume: needs a sound card.
"""

import os
from pathlib import Path

import pytest

import py3status.i3status.modules as i3status_modules
from py3status.module import Module
from py3status.module_test import MockPy3statusWrapper
from py3status.parse_config import process_config

LITERAL = "I can %haz literal% % ?"

BATTERY = """\
POWER_SUPPLY_STATUS=Discharging
POWER_SUPPLY_CURRENT_NOW=1107000
POWER_SUPPLY_CHARGE_FULL_DESIGN=7800000
POWER_SUPPLY_CHARGE_NOW=2390000
"""

TOUCHPAD = """\
battery 1 {
    format = "Touchpad: %percentage %status %remaining"
    format_down = "No touchpad"
    path = "/sys/class/power_supply/hid-ff:ff:ff:ff:ff:ff-battery/uevent"
    path = "DIR/uevent"
    low_threshold = 10
}
"""

CPU_USAGE = """\
cpu_usage {
    format = "all: %usage CPU_0: %cpu0 CPU_1: %cpu1"
    path = "DIR/stat"
    max_threshold = 90
    degraded_threshold = 75
}
"""

# name: (order, config, files, expected output), DIR is the folder of the files
CASES = {
    "001-battery": (
        ["battery all"],
        'battery all { format = "%status %percentage %remaining"\n path = "DIR/BAT%d_uevent" }',
        {"BAT0_uevent": BATTERY},
        "BAT 30.64% 02:09",
    ),
    "002-cpu-temp": (
        ["cpu_temperature 0"],
        'cpu_temperature 0 { format = "T: %degrees °C"\n path = "DIR/temp1_input" }',
        {"temp1_input": "42000\n"},
        "T: 42 °C",
    ),
    "003-path-exists": (
        ["path_exists EXISTING", "path_exists NONEXISTANT"],
        'path_exists EXISTING { path = "DIR" }\n'
        'path_exists NONEXISTANT { path = "DIR/nonexistant" }',
        {},
        "EXISTING: yes | NONEXISTANT: no",
    ),
    "004-run-watch": (
        ["run_watch EXISTING", "run_watch NONEXISTANT"],
        'run_watch EXISTING { pidfile = "DIR/pidfile" }\n'
        'run_watch NONEXISTANT { pidfile = "DIR/notexistant" }',
        {"pidfile": "1\n"},
        "EXISTING: yes | NONEXISTANT: no",
    ),
    "005-cpu-temp-max-threshold-format": (
        ["cpu_temperature 0"],
        'cpu_temperature 0 { format_above_threshold = "ABOVE_THRESHOLD: %degrees °C"\n'
        'max_threshold = 45\n path = "DIR/temp1_input" }',
        {"temp1_input": "50000\n"},
        "ABOVE_THRESHOLD: 50 °C",
    ),
    # 007-cpu-usage-degraded-threshold-format has the same config
    "006-cpu-usage-max-threshold-format": (
        ["cpu_usage"],
        'cpu_usage { format_above_threshold = "ABOVE_THRESHOLD"\n max_threshold = -1 }',
        {},
        "ABOVE_THRESHOLD",
    ),
    "008-load-max-threshold-format": (
        ["load"],
        'load { format_above_threshold = "ABOVE_THRESHOLD"\n max_threshold = -1 }',
        {},
        "ABOVE_THRESHOLD",
    ),
    "009-disk-low-threshold-format": (
        ["disk /"],
        'disk "/" { format = "%used"\n format_below_threshold = "BELOW_THRESHOLD"\n'
        'low_threshold = 100\n threshold_type = "percentage_free" }',
        {},
        "BELOW_THRESHOLD",
    ),
    "012-cpu-usage-error": (
        ["cpu_usage"],
        CPU_USAGE,
        {"stat": "cpu  0 0 0 0 0 0 0 0 0 0\n"},
        "cant read cpu usage",
    ),
    "013-cpu-usage-error": (
        ["cpu_usage"],
        CPU_USAGE,
        {"stat": "cpu0 100 0 0 0 0 0 0 0 0 0\ncpu1 50 0 0 50 0 0 0 0 0 0\n"},
        "cant read cpu usage",
    ),
    "014-battery-capacity": (
        ["battery 1"],
        TOUCHPAD,
        {"uevent": "POWER_SUPPLY_CAPACITY=100\nPOWER_SUPPLY_STATUS=Discharging\n"},
        "Touchpad: 100.00% BAT",
    ),
    "015-battery-capacity": (
        ["battery 1"],
        TOUCHPAD,
        {"uevent": "POWER_SUPPLY_CAPACITY=100\n" + BATTERY},
        "Touchpad: 30.64% BAT 02:09",
    ),
    "016-ethernet-down": (
        ["ethernet nonsense"],
        'ethernet nonsense { format_up = "E: %ip (%speed)"\n format_down = "E: down" }',
        {},
        "E: down",
    ),
    "017-wireless-down": (
        ["wireless nonsense"],
        'wireless nonsense { format_up = "W: (%quality at %essid) %ip"\n format_down = "W: down" }',
        {},
        "W: down",
    ),
    "018-battery-capacity": (
        ["battery all"],
        'battery all { format = "%percentage"\n path = "DIR/%d/uevent" }',
        {"1/uevent": "POWER_SUPPLY_CHARGE_FULL=100\nPOWER_SUPPLY_CHARGE_NOW=50\n"},
        "50.00%",
    ),
    "019-battery-capacity": (
        ["battery all"],
        'battery all { format = "%percentage"\n path = "DIR/%d/uevent"\n'
        "last_full_capacity = true }",
        {"1/uevent": "POWER_SUPPLY_CHARGE_FULL_DESIGN=100\nPOWER_SUPPLY_CHARGE_NOW=50\n"},
        "50.00%",
    ),
    "020-percentliteral-battery": (
        ["battery all"],
        f'battery all {{ format = "{LITERAL}"\n path = "DIR/BAT%d_uevent" }}',
        {"BAT0_uevent": BATTERY},
        LITERAL,
    ),
    "020-percentliteral-cpu_temperature": (
        ["cpu_temperature 0"],
        f'cpu_temperature 0 {{ format = "{LITERAL}"\n path = "DIR/temp1_input" }}',
        {"temp1_input": "37000"},
        LITERAL,
    ),
    "020-percentliteral-cpu_usage": (
        ["cpu_usage"],
        f'cpu_usage {{ format = "{LITERAL}" }}',
        {},
        LITERAL,
    ),
    "020-percentliteral-ddate": (["ddate"], f'ddate {{ format = "{LITERAL}" }}', {}, LITERAL),
    "020-percentliteral-disk": (["disk /"], f'disk / {{ format = "{LITERAL}" }}', {}, LITERAL),
    "020-percentliteral-ethernet": (
        ["ethernet NONEXISTINGETHERNETDEVICE"],
        f'ethernet NONEXISTINGETHERNETDEVICE {{ format_down = "{LITERAL}" }}',
        {},
        LITERAL,
    ),
    "020-percentliteral-ipv6": (
        ["ipv6"],
        f'ipv6 {{ format_up   = "{LITERAL}"\n format_down = "{LITERAL}" }}',
        {},
        LITERAL,
    ),
    "020-percentliteral-load": (["load"], f'load {{ format = "{LITERAL}" }}', {}, LITERAL),
    "020-percentliteral-memory": (["memory"], f'memory {{ format = "{LITERAL}" }}', {}, LITERAL),
    "020-percentliteral-time": (
        ["time"],
        'time { format = "I can %%haz literal% % ?" }',
        {},
        LITERAL,
    ),
    "020-percentliteral-wireless": (
        ["wireless _first_"],
        f'wireless _first_ {{ format_up   = "{LITERAL}"\n format_down = "{LITERAL}" }}',
        {},
        LITERAL,
    ),
    "021-battery-second": (
        ["battery all"],
        'battery all { format = "%status %percentage %remaining"\n'
        'path = "DIR/BAT%d_uevent"\n hide_seconds = false }',
        {"BAT0_uevent": BATTERY},
        "BAT 30.64% 02:09:32",
    ),
    "023-battery-not-charging": (
        ["battery all"],
        'battery all { format = "%status"\n path = "DIR/BAT%d_uevent" }',
        {"BAT0_uevent": "POWER_SUPPLY_STATUS=Not charging\n"},
        "IDLE",
    ),
    "024-cpu-usage-invalid-cpu": (
        ["cpu_usage"],
        'cpu_usage { format = "CPU: %cpu" }',
        {},
        "CPU: ",
    ),
    "025-file-contents": (
        ["read_file EXISTING", "read_file TRUNCATED", "read_file NONEXISTANT"],
        'read_file EXISTING { path = "DIR/short.txt" }\n'
        'read_file TRUNCATED { path = "DIR/short.txt"\n max_characters = 3 }\n'
        'read_file NONEXISTANT { path = "DIR/nonexistant" }',
        {"short.txt": "contents\n"},
        "contents | con | NONEXISTANT - 2: No such file or directory",
    ),
    "026-battery-time-to-empty": (
        ["battery 0"],
        'battery 0 { format = "%status %percentage %remaining"\n path = "DIR/BAT0_uevent" }',
        {
            "BAT0_uevent": "POWER_SUPPLY_STATUS=Discharging\nPOWER_SUPPLY_TIME_TO_EMPTY_NOW=655\n"
            "POWER_SUPPLY_CHARGE_FULL_DESIGN=7800000\nPOWER_SUPPLY_CHARGE_NOW=2390000\n"
        },
        "BAT 30.64% 10:55",
    ),
}


@pytest.fixture
def run_config(tmp_path):
    """Load a config as py3status does and return each module's output."""
    folder = Path(i3status_modules.__file__).parent
    modules = {path.stem: (folder, path.name) for path in folder.glob("[a-z]*.py")}

    def _run_config(order, text, files=None):
        for name, content in (files or {}).items():
            path = tmp_path / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(content)
        config_file = tmp_path / "i3status.conf"
        orders = "".join(f'order += "{name}"\n' for name in order)
        config_file.write_text(f"{orders}\n{text}\n".replace("DIR", str(tmp_path)))

        config = process_config(config_file)
        outputs = []
        for name in config["order"]:
            module = Module(name, modules, MockPy3statusWrapper(config))
            module.prepare_module()
            outputs.append(getattr(module.module_class, module.method["method"])())
        return outputs

    return _run_config


def full_text(output):
    text = output["full_text"]
    return text if isinstance(text, str) else text.text()


@pytest.mark.parametrize("name", CASES)
def test_i3status_testcase(run_config, name):
    order, config, files, expected = CASES[name]
    assert " | ".join(full_text(x) for x in run_config(order, config, files)) == expected


@pytest.mark.parametrize(
    "config, cpus, expected",
    [
        # 010-cpu-usage
        (CPU_USAGE, ["100 0 0 0"], "all: 100% CPU_0: 100% CPU_1: "),
        (CPU_USAGE, ["100 0 0 0", "50 0 0 50"], "all: 75% CPU_0: 100% CPU_1: 50%"),
        # 011-cpu-usage
        (CPU_USAGE, ["0 0 0 300"], "all: 00% CPU_0: 00% CPU_1: "),
        (CPU_USAGE, ["0 0 0 300", "100 100 100 0"], "all: 50% CPU_0: 00% CPU_1: 100%"),
        # 022-cpu-usage-tenth-cpu
        (CPU_USAGE.replace("1", "10"), ["0 0 0 0"] * 4, "all: 00% CPU_0: 00% CPU_10: "),
        (CPU_USAGE.replace("1", "10"), ["0 0 0 0"] * 12, "all: 00% CPU_0: 00% CPU_10: 00%"),
    ],
)
def test_i3status_testcase_cpus(run_config, monkeypatch, config, cpus, expected):
    # i3status writes these files for the number of CPUs of the machine
    monkeypatch.setattr(os, "sysconf", lambda name: len(cpus))
    stat = "cpu  0 0 0 0 0 0 0 0 0 0\n"
    stat += "".join(f"cpu{i} {cpu} 0 0 0 0 0 0\n" for i, cpu in enumerate(cpus))
    assert full_text(run_config(["cpu_usage"], config, {"stat": stat})[0]) == expected
