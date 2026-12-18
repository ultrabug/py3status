r"""
Native reimplementation of i3status's `load` module.

Gets the system load (number of processes waiting for CPU time in
the last 1, 5 and 15 minutes).

Configuration parameters:
    cache_timeout: refresh interval for this module (default None)
    format: see placeholders below (default '%1min %5min %15min')
    format_above_threshold: format used when the 1-minute load average is at
        or above max_threshold, else format (default None)
    format_module: display format for this module (default '{output}')
    max_threshold: 1-minute load average at/above which color_bad is used
        (default 5)

Format placeholders:
    %1min the 1 minute load average
    %5min the 5 minute load average
    %15min the 15 minute load average

format_module placeholders:
    {output} the i3status module's output

Color options:
    color_bad: 1-minute load average is at/above max_threshold

Type: Singleton (supports only one, unnamed section)

Notes:
    If getloadavg() fails, outputs "cant read load" with no color,
    matching i3status.

@author claude

SAMPLE OUTPUT
{'full_text': '1.16 1.09 0.91'}
"""

import os

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    format_module_output,
    format_placeholders,
    resolve_cache_timeout,
    select_format,
)


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    format = "%1min %5min %15min"
    format_above_threshold = None
    format_module = DEFAULT_FORMAT_MODULE
    max_threshold = 5

    def post_config_hook(self):
        self.cache_timeout = resolve_cache_timeout(self.py3, self.cache_timeout)

    @format_module_output
    def load(self):
        try:
            one, five, fifteen = os.getloadavg()
        except OSError:
            return {
                "cached_until": self.py3.time_in(self.cache_timeout),
                "full_text": "cant read load",
            }

        # only the 1-minute average counts, inclusively; format_above_threshold replaces format
        above_threshold = one >= self.max_threshold
        format_string = select_format(self.format, self.format_above_threshold, above_threshold)

        # snprintf(..., STRING_SIZE, "%1.2f", ...) into 10-byte buffers
        full_text = format_placeholders(
            format_string,
            [
                ("%1min", f"{one:1.2f}"[:9]),
                ("%5min", f"{five:1.2f}"[:9]),
                ("%15min", f"{fifteen:1.2f}"[:9]),
            ],
        )

        response = {"cached_until": self.py3.time_in(self.cache_timeout), "full_text": full_text}
        if above_threshold:
            response["color"] = self.py3.COLOR_BAD
        return response


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
