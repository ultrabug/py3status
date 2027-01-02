r"""
Native reimplementation of i3status's `memory` module.

Gets the memory usage from system on a Linux system from
/proc/meminfo.

Configuration parameters:
    cache_timeout: refresh interval for this module (default None)
    decimals: number of decimals for the human-readable byte values,
        capped at 4 (default 1)
    format: see placeholders below (default '%used %free %available')
    format_degraded: format used when a threshold applies, else format
        (default None)
    format_module: display format for this module (default '{output}')
    memory_used_method: 'classical' (total - free - buffers - cached) or
        'memavailable' (total - available) (default 'classical')
    threshold_critical: color_bad is used, and format_degraded if set, when
        available memory falls below this value; an integer optionally
        suffixed with T/G/M/K, or a percentage of total memory eg '10%'
        (default None)
    threshold_degraded: same as threshold_critical but using color_degraded
        (default None)
    unit: 'auto', or one of 'B', 'KiB', 'MiB', 'GiB', 'TiB' to fix the unit
        used for the human-readable byte values (default 'auto')

Format placeholders:
    %total total memory
    %used used memory
    %free free memory
    %available available memory
    %shared shared memory
    %percentage_free free memory, in percent
    %percentage_available available memory, in percent
    %percentage_used used memory, in percent
    %percentage_shared shared memory, in percent

format_module placeholders:
    {output} the i3status module's output

Color options:
    color_bad: available memory is below threshold_critical
    color_degraded: available memory is below threshold_degraded

Type: Singleton (supports only one, unnamed section)

Notes:
    color_bad takes precedence over color_degraded if both thresholds
    apply.

    If /proc/meminfo can't be read or is missing a required field,
    outputs "can't read memory" with no color, like i3status.

@author claude

SAMPLE OUTPUT
{'full_text': '21.3 GiB 18.1 GiB 40.1 GiB'}
"""

import re

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    ULONG_MAX,
    c_strtoul,
    f32,
    format_module_output,
    format_placeholders,
    resolve_cache_timeout,
    select_format,
)

BINARY_BASE = 1024
IEC_SYMBOLS = ["B", "KiB", "MiB", "GiB", "TiB"]
MAX_DECIMALS = 4

MEMINFO_FIELDS = {
    "MemTotal:": "total",
    "MemFree:": "free",
    "MemAvailable:": "available",
    "Buffers:": "buffers",
    "Cached:": "cached",
    "Shmem:": "shared",
}


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    decimals = 1
    format = "%used %free %available"
    format_degraded = None
    format_module = DEFAULT_FORMAT_MODULE
    memory_used_method = "classical"
    threshold_critical = None
    threshold_degraded = None
    unit = "auto"

    def post_config_hook(self):
        self.cache_timeout = resolve_cache_timeout(self.py3, self.cache_timeout)
        # i3status matches by prefix and dies on anything else
        if self.memory_used_method.startswith("memavailable"):
            self._used_from_available = True
        elif self.memory_used_method.startswith("classical"):
            self._used_from_available = False
        else:
            raise Exception(f"Unexpected value: memory_used_method = {self.memory_used_method}")
        # an unquoted number in the config (`threshold_degraded = 1000000000`,
        # a string to libconfuse) reaches here as an int, so go via str()
        self._threshold_degraded = (
            self._parse_threshold(str(self.threshold_degraded))
            if self.threshold_degraded is not None
            else None
        )
        self._threshold_critical = (
            self._parse_threshold(str(self.threshold_critical))
            if self.threshold_critical is not None
            else None
        )

    @staticmethod
    def _read_meminfo():
        values = {}
        with open("/proc/meminfo") as f:
            for line in f:
                for prefix, key in MEMINFO_FIELDS.items():
                    if line.startswith(prefix):
                        # values are in kB; convert to bytes
                        values[key] = int(line[len(prefix) :].split()[0]) * 1024
                        break
                if len(values) == len(MEMINFO_FIELDS):
                    break
        return values

    @staticmethod
    def _print_bytes_human(num_bytes, unit, decimals):
        base = float(num_bytes)
        exponent = 0
        while base >= BINARY_BASE and exponent < len(IEC_SYMBOLS) - 1:
            if unit.lower() == IEC_SYMBOLS[exponent].lower():
                break
            base /= BINARY_BASE
            exponent += 1
        # a negative precision means "omitted" (6 digits) to C's printf
        prec = 6 if decimals < 0 else min(decimals, MAX_DECIMALS)
        return f"{base:.{prec}f} {IEC_SYMBOLS[exponent]}"

    @staticmethod
    def _print_percentage(percent):
        # print_percentage(char *, float): the double is narrowed to a float
        return f"{f32(percent):.1f}%"

    @staticmethod
    def _parse_threshold(amount_str):
        """Parse '10%', '500M', '2G', etc. into (amount, unit) like the
        first half of memory_absolute(). unit is '%', 'k'/'m'/'g'/'t', or
        '' for a plain byte count. Config is static, so this only needs to
        run once, in post_config_hook()."""
        amount = c_strtoul(amount_str)
        # strtoul()'s endptr moves past the number only if there was one
        number = re.match(r"[ \t\n\v\f\r]*[+-]?[0-9]+", amount_str)
        rest = amount_str[number.end() :] if number else amount_str
        rest = rest.lstrip(" \t\n\v\f\r")
        unit = rest[:1].lower() if rest[:1] in ("T", "t", "G", "g", "M", "m", "K", "k", "%") else ""
        return amount, unit

    @staticmethod
    def _threshold_bytes(parsed, mem_total):
        """Apply a pre-parsed (amount, unit) threshold against a live mem_total
        (bytes), the only part of this that must run every tick. All in
        unsigned long, so out-of-range values wrap as they do in C."""
        amount, unit = parsed
        if unit == "%":
            return (mem_total * amount & ULONG_MAX) // 100
        multiplier = {"k": 1, "m": 2, "g": 3, "t": 4}.get(unit, 0)
        return amount * BINARY_BASE**multiplier & ULONG_MAX

    @format_module_output
    def memory(self):
        try:
            meminfo = self._read_meminfo()
            total = meminfo["total"]
            free = meminfo["free"]
            available = meminfo["available"]
            buffers = meminfo["buffers"]
            cached = meminfo["cached"]
            shared = meminfo["shared"]
        except (OSError, KeyError):
            return {
                "cached_until": self.py3.time_in(self.cache_timeout),
                "full_text": "can't read memory",
            }

        # used is total - available, or total - free - buffers - cached (default)
        if self._used_from_available:
            used = total - available
        else:
            used = total - free - buffers - cached
        # i3status's unsigned ram_used wraps where this goes negative; left
        # negative rather than emulating the wraparound

        color = None

        # thresholds test MemAvailable, not used; critical overrides degraded
        if self._threshold_degraded and available < self._threshold_bytes(
            self._threshold_degraded, total
        ):
            color = self.py3.COLOR_DEGRADED
        if self._threshold_critical and available < self._threshold_bytes(
            self._threshold_critical, total
        ):
            color = self.py3.COLOR_BAD

        selected_format = select_format(self.format, self.format_degraded, bool(color))

        placeholders = [
            ("%total", self._print_bytes_human(total, self.unit, self.decimals)),
            ("%used", self._print_bytes_human(used, self.unit, self.decimals)),
            ("%free", self._print_bytes_human(free, self.unit, self.decimals)),
            ("%available", self._print_bytes_human(available, self.unit, self.decimals)),
            ("%shared", self._print_bytes_human(shared, self.unit, self.decimals)),
            ("%percentage_free", self._print_percentage(100.0 * free / total)),
            ("%percentage_available", self._print_percentage(100.0 * available / total)),
            ("%percentage_used", self._print_percentage(100.0 * used / total)),
            ("%percentage_shared", self._print_percentage(100.0 * shared / total)),
        ]

        response = {
            "cached_until": self.py3.time_in(self.cache_timeout),
            "full_text": format_placeholders(selected_format, placeholders),
        }
        if color:
            response["color"] = color
        return response


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
