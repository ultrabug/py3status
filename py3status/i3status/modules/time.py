r"""
Native reimplementation of i3status's `time` module.

Outputs the current time in the local timezone. See strftime(3) for
format directives; unlike most other placeholders in this package, the
format string here is a raw strftime pattern, not %name placeholders.

Configuration parameters:
    cache_timeout: refresh interval for this module; if unset it is worked
        out from format: every second when it shows seconds, otherwise every
        minute, ignoring the general interval (default None)
    format: strftime(3) format string (default '%Y-%m-%d %H:%M:%S')
    format_module: display format for this module (default '{output}')

Format placeholders:
    the strftime(3) directives, eg %Y %m %d %H %M %S (the format is a raw
    strftime pattern, not %name placeholders)

format_module placeholders:
    {output} the i3status module's output

Type: Singleton (supports only one, unnamed section)

@author claude

SAMPLE OUTPUT
{'full_text': '2026-09-20 00:09:25'}
"""

import time

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    ThreadLocale,
    format_module_output,
    localtime,
    strftime_refresh_interval,
)


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    format = "%Y-%m-%d %H:%M:%S"
    format_module = DEFAULT_FORMAT_MODULE

    def post_config_hook(self):
        # redraw as often as the format changes, not on the general interval
        # (py3status's default is 5 seconds, i3status's 1)
        if self.cache_timeout is None:
            self.cache_timeout = strftime_refresh_interval(self.format)
        self._locale = ThreadLocale("")

    @format_module_output
    def time(self):
        # C's strftime() on localtime(), as i3status does: %Z/%z from the local zone,
        # in the environment's locale (i3status's setlocale(LC_ALL, ""))
        with self._locale.applied():
            full_text = time.strftime(self.format, localtime(int(time.time())))
        return {
            "cached_until": self.py3.time_in(sync_to=self.cache_timeout),
            "full_text": full_text,
        }

    def kill(self):
        if hasattr(self, "_locale"):
            self._locale.close()


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
