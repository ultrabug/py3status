r"""
Native reimplementation of i3status's `cpu_temperature` module.

Gets the temperature of the given thermal zone.

Configuration parameters:
    cache_timeout: refresh interval for this module (default None)
    format: see placeholders below (default '%degrees C')
    format_above_threshold: format used when the temperature is at/above
        max_threshold, else format (default None)
    format_module: display format for this module (default '{output}')
    max_threshold: temperature (degrees C) at/above which color_bad is
        used (default 75)
    path: path or glob pattern to read instead of the default thermal
        zone path; the first match is used, and if nothing matches the
        pattern is opened as written; unlike the default path, a '%d'
        here is never substituted with zone (default None)
    zone: thermal zone number (default 0)

Format placeholders:
    %degrees the temperature, in whole degrees C, or '?' if unavailable

format_module placeholders:
    {output} the i3status module's output

Color options:
    color_bad: temperature is at/above max_threshold

Type: Instance (supports multiple sections via an instance/title)

Notes:
    Reads /sys/class/thermal/thermal_zoneN/temp (or a user-provided
    path/glob).

    Real i3status has no 'zone' config key: it comes from the
    section's title instead (eg `cpu_temperature 0 { }` gives zone=0).
    This module exposes 'zone' as an ordinary config key instead, so it
    works with zero config.

@author claude

SAMPLE OUTPUT
{'full_text': '49 C'}
"""

import os
from glob import glob

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    c_idiv,
    c_strtol,
    format_module_output,
    format_placeholders,
    resolve_cache_timeout,
    select_format,
)

DEFAULT_PATH = "/sys/class/thermal/thermal_zone%d/temp"
LONG_MAX = 2**63 - 1


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    format = "%degrees C"
    format_above_threshold = None
    format_module = DEFAULT_FORMAT_MODULE
    max_threshold = 75
    path = None
    zone = 0

    def post_config_hook(self):
        self.cache_timeout = resolve_cache_timeout(self.py3, self.cache_timeout)
        self.py3.log(
            f"cpu_temperature: reading {self._resolve_path(self.path, self.zone)!r}", "debug"
        )

    @staticmethod
    def _resolve_path(path, zone):
        if path is None:  # only an unset path, not an empty one
            return DEFAULT_PATH % zone
        # sorted() like glibc's glob() without GLOB_NOSORT; GLOB_TILDE expands a leading ~
        matches = sorted(glob(os.path.expanduser(path)))
        # GLOB_NOCHECK: with no match the pattern itself is used, verbatim;
        # a "%d" in a user-supplied path is not replaced; only the default path's is
        return matches[0] if matches else path

    @staticmethod
    def _read_temperature(path):
        """Return (raw_degrees_int_or_None, formatted_string)."""
        try:
            with open(path, "rb") as f:
                # slurp() reads at most 15 raw bytes and strtol() gives 0 ("?") for junk,
                # so nothing here decodes in a way that can fail
                millidegrees = c_strtol(f.read(15).split(b"\0", 1)[0].decode("latin-1"))
        except OSError:
            return None, None

        degrees = c_idiv(millidegrees, 1000)  # long division, like C
        # "?" is decided on the raw millidegrees, like i3status (500 prints "0");
        # LONG_MAX is strtol()'s overflow sentinel, unreachable from 15 bytes
        if millidegrees <= 0 or millidegrees == LONG_MAX:
            return degrees, "?"
        return degrees, str(degrees)

    @format_module_output
    def cpu_temperature(self):
        path = self._resolve_path(self.path, self.zone)
        degrees, formatted = self._read_temperature(path)

        if degrees is None:
            return {
                "cached_until": self.py3.time_in(self.cache_timeout),
                "full_text": "can't read temp",
            }

        # whole degrees; an unreadable value shows "?" but is 0 here
        above_threshold = degrees >= self.max_threshold
        color = self.py3.COLOR_BAD if above_threshold else None
        selected_format = select_format(self.format, self.format_above_threshold, above_threshold)

        response = {
            "cached_until": self.py3.time_in(self.cache_timeout),
            "full_text": format_placeholders(selected_format, [("%degrees", formatted)]),
        }
        if color:
            response["color"] = color
        return response


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
