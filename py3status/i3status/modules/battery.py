r"""
Native reimplementation of i3status's `battery` module.

Gets the status (charging, discharging, unknown, full), percentage,
remaining time and power consumption (in Watts) of the given battery
and when it's estimated to be empty.

Configuration parameters:
    cache_timeout: refresh interval for this module (default None)
    format: see placeholders below (default '%status %percentage %remaining')
    format_down: format used when no battery information is available
        (default 'No battery')
    format_module: display format for this module (default '{output}')
    format_percentage: printf-style format for %percentage (default '%.02f%s')
    hide_seconds: hide seconds in %remaining/%emptytime (default True)
    last_full_capacity: use the battery's last full charge instead of its
        design capacity as 100%, and clamp %percentage to 100
        (default False)
    low_threshold: threshold, interpreted per threshold_type, below which
        color_bad is used while discharging (default 30)
    number: battery number (eg 0 for BAT0), or 'all' (case-insensitive)
        or any negative number to aggregate every battery matching
        path's '%d' wildcard; read like C's atoi(), so trailing junk is
        ignored ('1a' is 1) (default 0)
    path: path to a battery's uevent file, with '%d' as the battery
        number (default '/sys/class/power_supply/BAT%d/uevent')
    status_bat: %status text while discharging (default 'BAT')
    status_chr: %status text while charging (default 'CHR')
    status_full: %status text when full (default 'FULL')
    status_idle: %status text when not charging (default 'IDLE')
    status_unk: %status text when unknown (default 'UNK')
    threshold_type: 'time' or 'percentage', what low_threshold is
        interpreted as (default 'time')

Format placeholders:
    %status one of status_chr/status_bat/status_full/status_idle/status_unk
    %percentage remaining charge, formatted per format_percentage
    %remaining time remaining until empty/full, as [HH:]MM:SS
    %emptytime wall-clock time when the battery will be empty/full
    %consumption current power draw in Watts, eg '12.34W'

format_module placeholders:
    {output} the i3status module's output

Color options:
    color_bad: discharging and low_threshold (per threshold_type)
        applies

Type: Instance (supports multiple sections via an instance/title)

Notes:
    Real i3status has no 'number' config key: it comes from the
    section's title instead (eg `battery 0 { }` gives number=0,
    `battery all { }` aggregates every battery). This module exposes
    'number' as an ordinary config key instead, so it works with zero
    config.

    Output is trimmed of leading/trailing whitespace, matching
    i3status.

    'integer_battery_capacity' is a real, deprecated-upstream i3status
    option (cfg_opt_t battery_opts), supported for anyone migrating an
    existing i3status.conf, but deliberately left out of
    'Configuration parameters' above and off the class body so it
    isn't advertised. Matches i3status's legacy semantics: it
    only takes effect if format_percentage is still the literal default
    '%.02f%s' (overridden to '%.00f%s'); otherwise it's a no-op and a
    deprecation warning is logged instead.

@author claude

SAMPLE OUTPUT
{'full_text': 'IDLE 65.96%'}
"""

from glob import glob
from math import copysign, inf, nan
from time import time

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    c_atoi,
    c_printf,
    f32,
    format_module_output,
    format_pct,
    format_placeholders,
    localtime,
    resolve_cache_timeout,
)

STATUS_CHARGING = "charging"
STATUS_DISCHARGING = "discharging"
STATUS_FULL = "full"
STATUS_IDLE = "idle"
STATUS_UNKNOWN = "unknown"


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    format = "%status %percentage %remaining"
    format_down = "No battery"
    format_module = DEFAULT_FORMAT_MODULE
    format_percentage = "%.02f%s"
    hide_seconds = True
    last_full_capacity = False
    low_threshold = 30
    number = 0
    path = "/sys/class/power_supply/BAT%d/uevent"
    status_bat = "BAT"
    status_chr = "CHR"
    status_full = "FULL"
    status_idle = "IDLE"
    status_unk = "UNK"
    threshold_type = "time"

    def post_config_hook(self):
        self.cache_timeout = resolve_cache_timeout(self.py3, self.cache_timeout)
        # undocumented i3status option (see Notes): honored if set, not advertised
        if getattr(self, "integer_battery_capacity", False):
            if self.format_percentage == "%.02f%s":
                self.format_percentage = "%.00f%s"
            else:
                self.py3.log(
                    "battery: integer_battery_capacity is deprecated",
                    level=self.py3.LOG_WARNING,
                )
        # i3status.c: strcasecmp(title, "all") == 0 ? -1 : atoi(title), and
        # print_battery_info() aggregates for any number < 0
        number = str(self.number)
        self._number = -1 if number.lower() == "all" else c_atoi(number)
        self._number_is_all = self._number < 0
        if self._number_is_all:
            # i3status only substitutes the first %d, and a path without one
            # can't be globbed, which battery() reports
            self._glob_pattern = self.path.replace("%d", "*", 1)
            self._path_has_placeholder = "%d" in self.path
        self._threshold_type_lower = self.threshold_type.lower()
        self._status_text = {
            STATUS_CHARGING: self.status_chr,
            STATUS_DISCHARGING: self.status_bat,
            STATUS_FULL: self.status_full,
            STATUS_IDLE: self.status_idle,
        }

    def _parse_battery(self, path, default=-1):
        """Return a dict describing one battery, or None if path is unreadable.

        default is what present_rate/remaining/full_design/full_last are
        when the uevent file has no corresponding reading: i3status starts
        a single battery's struct at -1 for all four, but each individual
        battery summed for `all` starts at 0 (slurp_all_batteries() vs the
        single-battery path in print_battery_info.c; the accumulator
        itself still starts at -1 either way, see _aggregate()).

        Follows slurp_battery_info()'s scan exactly: one read() of at most
        1023 bytes, then every "=" checks its line's prefix in turn, so
        the last matching line wins (eg CHARGE_NOW after ENERGY_NOW
        switches units back) and CAPACITY only counts while no charge has
        been read yet.
        """
        try:
            with open(path, "rb") as f:
                data = f.read(1023)
        except OSError:
            return None
        data = data.split(b"\0", 1)[0].decode("latin-1")

        remaining = default
        percentage = -1
        present_rate = default
        voltage = -1
        seconds_remaining = -1
        status = STATUS_UNKNOWN
        full_design = default
        full_last = default
        watt_as_unit = False
        for line in data.split("\n"):
            equals = -1
            while (equals := line.find("=", equals + 1)) != -1:
                # i3status reads numbers with atoi(): garbage is 0, never an error
                value = c_atoi(line[equals + 1 :])
                if line.startswith("POWER_SUPPLY_ENERGY_NOW="):
                    watt_as_unit = True
                    remaining, percentage = value, -1
                elif line.startswith("POWER_SUPPLY_CHARGE_NOW="):
                    watt_as_unit = False
                    remaining, percentage = value, -1
                elif line.startswith("POWER_SUPPLY_CAPACITY=") and remaining == -1:
                    percentage = value
                elif line.startswith("POWER_SUPPLY_CURRENT_NOW="):
                    present_rate = abs(value)
                elif line.startswith("POWER_SUPPLY_VOLTAGE_NOW="):
                    voltage = abs(value)
                elif line.startswith("POWER_SUPPLY_TIME_TO_EMPTY_NOW="):
                    seconds_remaining = abs(value) * 60
                elif line.startswith("POWER_SUPPLY_POWER_NOW="):
                    present_rate = abs(value)
                # i3status matches these by prefix, not equality
                elif line.startswith("POWER_SUPPLY_STATUS=Charging"):
                    status = STATUS_CHARGING
                elif line.startswith("POWER_SUPPLY_STATUS=Full"):
                    status = STATUS_FULL
                elif line.startswith("POWER_SUPPLY_STATUS=Discharging"):
                    status = STATUS_DISCHARGING
                elif line.startswith("POWER_SUPPLY_STATUS=Not charging"):
                    status = STATUS_IDLE
                elif line.startswith("POWER_SUPPLY_STATUS="):
                    status = STATUS_UNKNOWN
                elif line.startswith(
                    ("POWER_SUPPLY_CHARGE_FULL_DESIGN=", "POWER_SUPPLY_ENERGY_FULL_DESIGN=")
                ):
                    full_design = value
                elif line.startswith(("POWER_SUPPLY_ENERGY_FULL=", "POWER_SUPPLY_CHARGE_FULL=")):
                    full_last = value

        if not watt_as_unit and voltage >= 0:
            # ((float)voltage / 1000.0) * ((float)x / 1000.0), stored in an int
            def to_watts(x):
                return int(f32(voltage) / 1000.0 * (f32(x) / 1000.0))

            if present_rate > 0:
                present_rate = to_watts(present_rate)
            if remaining > 0:
                remaining = to_watts(remaining)
            if full_design > 0:
                full_design = to_watts(full_design)
            if full_last > 0:
                full_last = to_watts(full_last)

        return {
            "full_design": full_design,
            "full_last": full_last,
            "remaining": remaining,
            "present_rate": present_rate,
            "seconds_remaining": seconds_remaining,
            "percentage_remaining": percentage,
            "status": status,
        }

    @staticmethod
    def _merge_status(acc_status, batt_status, present_rate):
        if acc_status == STATUS_UNKNOWN:
            return batt_status
        if acc_status == STATUS_DISCHARGING:
            return STATUS_CHARGING if present_rate > 0 else acc_status
        if acc_status == STATUS_CHARGING:
            return STATUS_DISCHARGING if present_rate < 0 else acc_status
        if acc_status == STATUS_FULL:
            return batt_status if batt_status != STATUS_UNKNOWN else acc_status
        if acc_status == STATUS_IDLE:
            if batt_status not in (STATUS_UNKNOWN, STATUS_FULL):
                return batt_status
            return acc_status
        return acc_status

    def _aggregate(self, batteries):
        acc = {
            "full_design": 0,
            "full_last": 0,
            "remaining": 0,
            "present_rate": 0,
            "seconds_remaining": -1,
            "percentage_remaining": -1,
            "status": STATUS_UNKNOWN,
        }
        # carry the rate unsigned, like i3status's abs()'d acc->present_rate, and
        # re-sign it from the current status; a signed carry would flip it twice
        rate_magnitude = 0
        for batt in batteries:
            # i3status's add_battery_info() sums the raw values with no
            # clamping: an unset field (-1) reduces the total
            acc["full_design"] += batt["full_design"]
            acc["full_last"] += batt["full_last"]
            acc["remaining"] += batt["remaining"]

            signed_rate = (-1 if acc["status"] == STATUS_DISCHARGING else 1) * rate_magnitude
            signed_rate += (-1 if batt["status"] == STATUS_DISCHARGING else 1) * batt[
                "present_rate"
            ]
            acc["status"] = self._merge_status(acc["status"], batt["status"], signed_rate)
            rate_magnitude = abs(signed_rate)

        acc["present_rate"] = rate_magnitude
        return acc

    def _down(self):
        return {
            "cached_until": self.py3.time_in(self.cache_timeout),
            "full_text": self.format_down,
        }

    @format_module_output
    def battery(self):
        if self._number_is_all:
            if not self._path_has_placeholder:
                return {
                    "cached_until": self.py3.time_in(self.cache_timeout),
                    "full_text": "no '%d' in battery path",
                }
            batteries = [
                self._parse_battery(p, default=0) for p in sorted(glob(self._glob_pattern))
            ]
            # like i3status, one unreadable battery takes the whole thing down
            if not batteries or None in batteries:
                return self._down()
            batt = self._aggregate(batteries)
        else:
            # sprintf(batpath, path, number): a path without %d is used as-is
            batt = self._parse_battery(c_printf(self.path, self._number))
            if batt is None:
                return self._down()

        full = batt["full_design"]
        if full <= 0 or (self.last_full_capacity and batt["full_last"] > 0):
            full = batt["full_last"]
        # no capacity and no charge reading at all: nothing to show
        if full <= 0 and batt["remaining"] < 0 and batt["percentage_remaining"] < 0:
            return self._down()

        percentage = batt["percentage_remaining"]
        if percentage < 0:
            if full:
                # ((float)remaining / (float)full) * 100, in float
                percentage = f32(f32(f32(batt["remaining"]) / f32(full)) * 100)
            else:
                # i3status divides as floats: zero capacity gives inf/-inf, or
                # glibc's "-nan" for 0/0, and %remaining still renders
                remaining = batt["remaining"]
                percentage = copysign(inf, remaining) if remaining else -nan
            if self.last_full_capacity and percentage > 100:
                percentage = 100

        seconds_remaining = batt["seconds_remaining"]
        # no time-to-empty from the battery: derive it from the charge and rate
        if seconds_remaining < 0 and batt["present_rate"] > 0 and batt["status"] != STATUS_FULL:
            # computed as doubles, stored in an int
            if batt["status"] == STATUS_CHARGING:
                seconds_remaining = int(3600.0 * (full - batt["remaining"]) / batt["present_rate"])
            elif batt["status"] == STATUS_DISCHARGING:
                seconds_remaining = int(3600.0 * batt["remaining"] / batt["present_rate"])
            else:
                seconds_remaining = 0

        color = None
        if batt["status"] == STATUS_DISCHARGING and self.low_threshold > 0:
            if (
                percentage >= 0
                and self._threshold_type_lower == "percentage"
                and percentage < self.low_threshold
            ):
                color = self.py3.COLOR_BAD
            elif (
                seconds_remaining >= 0
                and self._threshold_type_lower == "time"
                and seconds_remaining < 60 * self.low_threshold
            ):
                color = self.py3.COLOR_BAD

        status_text = self._status_text.get(batt["status"], self.status_unk)

        remaining_str = ""
        emptytime_str = ""
        if seconds_remaining >= 0:
            hours, rem = divmod(seconds_remaining, 3600)
            minutes, seconds = divmod(rem, 60)
            if self.hide_seconds:
                remaining_str = f"{max(hours, 0):02d}:{max(minutes, 0):02d}"
            else:
                remaining_str = f"{max(hours, 0):02d}:{max(minutes, 0):02d}:{max(seconds, 0):02d}"

            # %emptytime is the local wall-clock time it will run out
            empty_tm = localtime(int(time()) + seconds_remaining)  # time(NULL)
            if self.hide_seconds:
                emptytime_str = f"{empty_tm.tm_hour:02d}:{empty_tm.tm_min:02d}"
            else:
                emptytime_str = (
                    f"{empty_tm.tm_hour:02d}:{empty_tm.tm_min:02d}:{empty_tm.tm_sec:02d}"
                )

        consumption_str = ""
        if batt["present_rate"] >= 0:
            consumption_str = f"{batt['present_rate'] / 1e6:1.2f}W"

        placeholders = [
            ("%status", status_text),
            ("%percentage", format_pct(self.format_percentage, percentage)),
            ("%remaining", remaining_str),
            ("%emptytime", emptytime_str),
            ("%consumption", consumption_str),
        ]

        response = {
            "cached_until": self.py3.time_in(self.cache_timeout),
            # trim(): C's isspace(), not Python's wider idea of whitespace
            "full_text": format_placeholders(self.format, placeholders).strip(" \t\n\v\f\r"),
        }
        if color:
            response["color"] = color
        return response


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
