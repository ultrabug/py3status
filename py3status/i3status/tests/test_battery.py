"""Tests for the battery i3status-compatible module."""

import pytest

BATTERY_UEVENT_NOT_CHARGING = """POWER_SUPPLY_STATUS=Not charging
POWER_SUPPLY_VOLTAGE_NOW=14888000
POWER_SUPPLY_POWER_NOW=0
POWER_SUPPLY_ENERGY_FULL_DESIGN=52500000
POWER_SUPPLY_ENERGY_FULL=50990000
POWER_SUPPLY_ENERGY_NOW=9430000
POWER_SUPPLY_CAPACITY=18
"""


BATTERY_UEVENT_DISCHARGING = """POWER_SUPPLY_STATUS=Discharging
POWER_SUPPLY_VOLTAGE_NOW=14888000
POWER_SUPPLY_CURRENT_NOW=1000000
POWER_SUPPLY_ENERGY_FULL_DESIGN=52500000
POWER_SUPPLY_ENERGY_FULL=50990000
POWER_SUPPLY_ENERGY_NOW=9430000
POWER_SUPPLY_CAPACITY=18
"""


def test_battery_real_hardware_uevent_matches_i3status(make_module, tmp_path):
    # a real BAT0 uevent; i3status prints "IDLE 17.96%   0.00W"
    from py3status.i3status.modules.battery import Py3status as Battery

    (tmp_path / "uevent0").write_text(BATTERY_UEVENT_NOT_CHARGING)
    module = make_module(
        Battery,
        path=str(tmp_path / "uevent%d"),
        number=0,
        format="%status %percentage %remaining %emptytime %consumption",
    )
    module.post_config_hook()

    result = module.battery()

    assert result["full_text"] == "IDLE 17.96%   0.00W"


def test_battery_discharging_below_time_threshold_colors_bad(make_module, tmp_path):
    from py3status.i3status.modules.battery import Py3status as Battery

    (tmp_path / "uevent0").write_text(BATTERY_UEVENT_DISCHARGING)
    module = make_module(
        Battery,
        path=str(tmp_path / "uevent%d"),
        number=0,
        low_threshold=999999,
        threshold_type="time",
    )
    module.py3.COLOR_BAD = "#FF0000"
    module.post_config_hook()

    result = module.battery()

    assert result["color"] == "#FF0000"
    assert result["full_text"].startswith("BAT")


def test_battery_down_when_path_missing(make_module, tmp_path):
    from py3status.i3status.modules.battery import Py3status as Battery

    module = make_module(
        Battery,
        path=str(tmp_path / "nonexistent%d"),
        number=5,
        format_down="NO BATTERY HERE",
    )
    module.post_config_hook()

    result = module.battery()

    assert result["full_text"] == "NO BATTERY HERE"


def test_battery_all_aggregates_multiple_batteries(make_module, tmp_path):
    from py3status.i3status.modules.battery import Py3status as Battery

    (tmp_path / "uevent0").write_text(BATTERY_UEVENT_NOT_CHARGING)
    module = make_module(Battery, path=str(tmp_path / "uevent%d"), number="all", format="%status")
    module.post_config_hook()

    result = module.battery()

    assert result["full_text"] == "IDLE"


def test_battery_parse_battery_missing_fields_default_by_mode(make_module, tmp_path):
    # print_battery_info.c starts missing fields at -1 for one battery, but
    # slurp_all_batteries() starts them at 0
    from py3status.i3status.modules.battery import Py3status as Battery

    uevent = tmp_path / "uevent0"
    uevent.write_text("POWER_SUPPLY_STATUS=Discharging\nPOWER_SUPPLY_CAPACITY=50\n")
    module = make_module(Battery)
    module.post_config_hook()

    single = module._parse_battery(str(uevent))
    assert single["full_design"] == -1
    assert single["full_last"] == -1
    assert single["remaining"] == -1

    aggregated = module._parse_battery(str(uevent), default=0)
    assert aggregated["full_design"] == 0
    assert aggregated["full_last"] == 0
    assert aggregated["remaining"] == 0


def test_battery_all_aggregate_sums_raw_values_without_clamping(make_module):
    # add_battery_info() sums with plain += and no clamping: an unset field (-1)
    # reduces the total
    from py3status.i3status.modules.battery import Py3status as Battery

    module = make_module(Battery)
    module.post_config_hook()

    complete = {
        "full_design": 1000,
        "full_last": 1000,
        "remaining": 500,
        "present_rate": 0,
        "seconds_remaining": -1,
        "percentage_remaining": -1,
        "status": "idle",
    }
    missing_fields = {**complete, "full_design": -1, "full_last": -1, "remaining": -1}

    acc = module._aggregate([complete, missing_fields])

    assert acc["full_design"] == 999
    assert acc["full_last"] == 999
    assert acc["remaining"] == 499


def test_battery_aggregate_mixed_charging_and_discharging_nets_the_rate(make_module):
    # i3status carries acc->present_rate unsigned and re-signs it per battery;
    # a signed carry would flip it twice while discharging
    from py3status.i3status.modules.battery import Py3status as Battery

    module = make_module(Battery)
    module.post_config_hook()

    zero = {
        "full_design": 0,
        "full_last": 0,
        "remaining": 0,
        "seconds_remaining": -1,
        "percentage_remaining": -1,
    }
    discharging_1000 = {**zero, "present_rate": 1000, "status": "discharging"}
    charging_1500 = {**zero, "present_rate": 1500, "status": "charging"}

    acc = module._aggregate([discharging_1000, charging_1500])

    # net: 1500 charging - 1000 discharging = 500 charging, not 2500
    assert acc["present_rate"] == 500
    assert acc["status"] == "charging"


def test_battery_aggregate_three_batteries_mixed_status(make_module):
    from py3status.i3status.modules.battery import Py3status as Battery

    module = make_module(Battery)
    module.post_config_hook()

    zero = {
        "full_design": 0,
        "full_last": 0,
        "remaining": 0,
        "seconds_remaining": -1,
        "percentage_remaining": -1,
    }
    batteries = [
        {**zero, "present_rate": 1000, "status": "discharging"},
        {**zero, "present_rate": 1500, "status": "charging"},
        {**zero, "present_rate": 300, "status": "discharging"},
    ]

    acc = module._aggregate(batteries)

    # net: 1500 charging - (1000 + 300) discharging = 200 charging
    assert acc["present_rate"] == 200
    assert acc["status"] == "charging"


def test_battery_integer_battery_capacity_overrides_default_format_percentage(make_module):
    # matches i3status (i3status.c): only takes effect while
    # format_percentage is still the literal default string
    from py3status.i3status.modules.battery import Py3status as Battery

    module = make_module(Battery, integer_battery_capacity=True)
    module.post_config_hook()

    assert module.format_percentage == "%.00f%s"
    module.py3.log.assert_not_called()


def test_battery_integer_battery_capacity_is_noop_when_format_percentage_customized(make_module):
    # like i3status, a customized format_percentage wins over
    # integer_battery_capacity, with a warning logged
    from py3status.i3status.modules.battery import Py3status as Battery

    module = make_module(Battery, integer_battery_capacity=True, format_percentage="%.01f%s")
    module.post_config_hook()

    assert module.format_percentage == "%.01f%s"
    module.py3.log.assert_called_once_with(
        "battery: integer_battery_capacity is deprecated",
        level=module.py3.LOG_WARNING,
    )


def _battery(make_module, tmp_path, uevent, **config):
    from py3status.i3status.modules.battery import Py3status as Battery

    (tmp_path / "uevent0").write_text(uevent)
    module = make_module(Battery, path=str(tmp_path / "uevent%d"), number=0, **config)
    module.post_config_hook()
    return module


def test_battery_without_rate_reading_has_empty_consumption(make_module, tmp_path):
    # a single battery starts at present_rate -1, so %consumption stays empty
    # when the uevent file has neither CURRENT_NOW nor POWER_NOW
    module = _battery(
        make_module,
        tmp_path,
        "POWER_SUPPLY_STATUS=Discharging\nPOWER_SUPPLY_CAPACITY=50\n",
        format="[%consumption]",
    )

    assert module.battery()["full_text"] == "[]"


def test_battery_garbage_numbers_are_zero_like_atoi(make_module, tmp_path):
    module = _battery(
        make_module,
        tmp_path,
        "POWER_SUPPLY_STATUS=Discharging\nPOWER_SUPPLY_CURRENT_NOW=\n"
        "POWER_SUPPLY_ENERGY_NOW=n/a\nPOWER_SUPPLY_ENERGY_FULL_DESIGN=1000\n",
        format="%percentage %consumption",
    )

    assert module.battery()["full_text"] == "0.00% 0.00W"


def test_battery_discharging_below_percentage_threshold_colors_bad(make_module, tmp_path):
    module = _battery(
        make_module,
        tmp_path,
        BATTERY_UEVENT_DISCHARGING,
        low_threshold=20,
        threshold_type="percentage",
    )
    module.py3.COLOR_BAD = "#FF0000"

    # BATTERY_UEVENT_DISCHARGING is ~17.96% remaining, below the 20% threshold
    assert module.battery()["color"] == "#FF0000"


def test_battery_percentage_threshold_not_crossed_has_no_color(make_module, tmp_path):
    module = _battery(
        make_module,
        tmp_path,
        BATTERY_UEVENT_DISCHARGING,
        low_threshold=10,
        threshold_type="percentage",
    )

    # ~17.96% remaining is above the 10% threshold
    assert "color" not in module.battery()


LAST_FULL_CAPACITY_UEVENT = """POWER_SUPPLY_STATUS=Discharging
POWER_SUPPLY_ENERGY_FULL_DESIGN=1000000
POWER_SUPPLY_ENERGY_FULL=500000
POWER_SUPPLY_ENERGY_NOW=600000
"""


def test_battery_last_full_capacity_prefers_full_design_by_default(make_module, tmp_path):
    module = _battery(
        make_module,
        tmp_path,
        LAST_FULL_CAPACITY_UEVENT,
        format="%percentage",
        format_percentage="%.0f%s",
    )

    # 600000 / full_design(1000000) * 100 = 60%
    assert module.battery()["full_text"] == "60%"


def test_battery_last_full_capacity_prefers_full_last_and_clamps_to_100(make_module, tmp_path):
    module = _battery(
        make_module,
        tmp_path,
        LAST_FULL_CAPACITY_UEVENT,
        format="%percentage",
        format_percentage="%.0f%s",
        last_full_capacity=True,
    )

    # 600000 / full_last(500000) * 100 = 120%, clamped to 100
    assert module.battery()["full_text"] == "100%"


def test_battery_emptytime_placeholder_is_a_wall_clock_time(make_module, tmp_path):
    import re

    module = _battery(
        make_module,
        tmp_path,
        "POWER_SUPPLY_STATUS=Discharging\n"
        "POWER_SUPPLY_ENERGY_FULL_DESIGN=1000000\n"
        "POWER_SUPPLY_ENERGY_NOW=500000\n"
        "POWER_SUPPLY_POWER_NOW=500000\n",
        format="%emptytime",
    )

    result = module.battery()["full_text"]

    assert re.fullmatch(r"\d{2}:\d{2}", result)


def test_battery_status_is_matched_by_prefix(make_module, tmp_path):
    module = _battery(
        make_module,
        tmp_path,
        "POWER_SUPPLY_STATUS=Charging (trickle)\nPOWER_SUPPLY_CAPACITY=50\n",
        format="%status",
    )

    assert module.battery()["full_text"] == "CHR"


def test_battery_format_percentage_with_single_conversion(make_module, tmp_path):
    # "%.0f%%" has no room for the pct_mark argument, which C's snprintf ignores
    module = _battery(
        make_module,
        tmp_path,
        "POWER_SUPPLY_STATUS=Full\nPOWER_SUPPLY_CAPACITY=50\n",
        format="%percentage",
        format_percentage="%.0f%%",
    )

    assert module.battery()["full_text"] == "50%"


def test_battery_all_without_placeholder_in_path(make_module, tmp_path):
    from py3status.i3status.modules.battery import Py3status as Battery

    module = make_module(Battery, path=str(tmp_path / "uevent"), number="all")
    module.post_config_hook()

    assert module.battery()["full_text"] == "no '%d' in battery path"


def test_battery_all_unreadable_battery_takes_it_down(make_module, tmp_path):
    from py3status.i3status.modules.battery import Py3status as Battery

    (tmp_path / "uevent0").write_text(BATTERY_UEVENT_DISCHARGING)
    (tmp_path / "uevent1").mkdir()  # matches the glob but can't be read
    module = make_module(Battery, path=str(tmp_path / "uevent%d"), number="all")
    module.post_config_hook()

    assert module.battery()["full_text"] == "No battery"


def test_battery_zero_capacity_is_inf_not_a_crash(make_module, tmp_path):
    # FULL and FULL_DESIGN both 0 with a charge reading: i3status divides as
    # floats and prints "inf%|00:30|BAT"
    module = _battery(
        make_module,
        tmp_path,
        "POWER_SUPPLY_STATUS=Discharging\nPOWER_SUPPLY_CURRENT_NOW=1000000\n"
        "POWER_SUPPLY_CHARGE_NOW=500000\nPOWER_SUPPLY_CHARGE_FULL=0\n"
        "POWER_SUPPLY_CHARGE_FULL_DESIGN=0\n",
        format="%percentage|%remaining|%status",
    )

    assert module.battery()["full_text"] == "inf%|00:30|BAT"


def test_battery_all_without_full_fields_is_minus_nan(make_module, tmp_path):
    # `all` never uses CAPACITY, and batteries reporting nothing else sum to
    # 0/0: a NaN glibc prints with its sign: real i3status gives "-nan%||BAT"
    from py3status.i3status.modules.battery import Py3status as Battery

    (tmp_path / "uevent0").write_text("POWER_SUPPLY_STATUS=Discharging\nPOWER_SUPPLY_CAPACITY=40\n")
    module = make_module(
        Battery,
        path=str(tmp_path / "uevent%d"),
        number="all",
        format="%percentage|%remaining|%status",
        low_threshold=50,
        threshold_type="percentage",
    )
    module.post_config_hook()

    result = module.battery()

    assert result["full_text"] == "-nan%||BAT"
    assert "color" not in result  # NaN compares false against the threshold


def test_battery_negative_number_aggregates_like_all(make_module, tmp_path):
    # print_battery_info() aggregates for any number < 0, not just "all"
    from py3status.i3status.modules.battery import Py3status as Battery

    (tmp_path / "uevent0").write_text(BATTERY_UEVENT_NOT_CHARGING)
    (tmp_path / "uevent1").write_text(BATTERY_UEVENT_NOT_CHARGING)
    module = make_module(
        Battery, path=str(tmp_path / "uevent%d"), number="-1", format="%percentage"
    )
    module.post_config_hook()

    assert module._number_is_all
    assert module.battery()["full_text"] == "17.96%"


def test_battery_number_is_read_like_atoi(make_module, tmp_path):
    # `battery 1a { }`: atoi("1a") is 1, not a config error
    from py3status.i3status.modules.battery import Py3status as Battery

    (tmp_path / "uevent1").write_text(BATTERY_UEVENT_NOT_CHARGING)
    module = make_module(Battery, path=str(tmp_path / "uevent%d"), number="1a", format="%status")
    module.post_config_hook()

    assert module.battery()["full_text"] == "IDLE"


def test_battery_path_without_placeholder_is_used_as_is(make_module, tmp_path):
    # sprintf(batpath, path, number) ignores an unused number
    from py3status.i3status.modules.battery import Py3status as Battery

    (tmp_path / "uevent").write_text(BATTERY_UEVENT_NOT_CHARGING)
    module = make_module(Battery, path=str(tmp_path / "uevent"), number=3, format="%status")
    module.post_config_hook()

    assert module.battery()["full_text"] == "IDLE"


_C_PARITY_FORMAT = "%percentage|%remaining|%consumption|%status"


@pytest.mark.parametrize(
    ("uevent", "expected"),
    [
        # every expected value here is the real i3status binary's output
        pytest.param(
            "POWER_SUPPLY_STATUS=Discharging\nPOWER_SUPPLY_POWER_NOW=7000000\n"
            "POWER_SUPPLY_ENERGY_NOW=8477500\nPOWER_SUPPLY_ENERGY_FULL_DESIGN=50000000\n",
            "16.95%|01:12:39|7.00W|BAT",
            id="percentage-is-a-c-float",  # 16.96% in double precision
        ),
        pytest.param(
            "POWER_SUPPLY_STATUS=Charging\nPOWER_SUPPLY_VOLTAGE_NOW=11893000\n"
            "POWER_SUPPLY_CURRENT_NOW=1234567\nPOWER_SUPPLY_CHARGE_NOW=2345678\n"
            "POWER_SUPPLY_CHARGE_FULL=4567891\nPOWER_SUPPLY_CHARGE_FULL_DESIGN=5000003\n",
            "46.91%|02:09:00|14.68W|CHR",
            id="voltage-conversion-truncates-to-int",
        ),
        pytest.param(
            "POWER_SUPPLY_STATUS=Discharging\nPOWER_SUPPLY_CHARGE_NOW=100=3000\n"
            "POWER_SUPPLY_ENERGY_FULL_DESIGN=10000\nPOWER_SUPPLY_ENERGY_NOW=2000\n"
            "POWER_SUPPLY_CHARGE_NOW=1000\nPOWER_SUPPLY_CURRENT_NOW=777\n",
            "10.00%|01:17:13|0.00W|BAT",
            id="last-matching-line-wins",
        ),
        pytest.param(
            "POWER_SUPPLY_STATUS=Discharging\nPOWER_SUPPLY_ENERGY_FULL_DESIGN=1000\n"
            "POWER_SUPPLY_X=" + "x" * 1000 + "\nPOWER_SUPPLY_ENERGY_NOW=500\n",
            "-0.10%|||BAT",
            id="only-the-first-1023-bytes-are-read",
        ),
    ],
)
def test_battery_uevent_parsing_matches_c(make_module, tmp_path, uevent, expected):
    module = _battery(make_module, tmp_path, uevent, format=_C_PARITY_FORMAT, hide_seconds=False)

    assert module.battery()["full_text"] == expected


def test_battery_trims_only_c_whitespace(make_module, tmp_path):
    # trim() uses isspace(): a no-break space is content, not padding
    module = _battery(make_module, tmp_path, BATTERY_UEVENT_NOT_CHARGING, format=" %status\t\n")

    assert module.battery()["full_text"] == " IDLE"


def test_battery_zero_capacity_with_integer_percentage_format(make_module, tmp_path):
    module = _battery(
        make_module,
        tmp_path,
        "POWER_SUPPLY_STATUS=Discharging\nPOWER_SUPPLY_CURRENT_NOW=1000000\n"
        "POWER_SUPPLY_CHARGE_NOW=500000\nPOWER_SUPPLY_CHARGE_FULL=0\n"
        "POWER_SUPPLY_CHARGE_FULL_DESIGN=0\n",
        format="%percentage|%remaining",
        format_percentage="%d%s",
    )

    assert module.battery()["full_text"] == "0%|00:30"
