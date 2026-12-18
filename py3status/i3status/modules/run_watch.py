r"""
Native reimplementation of i3status's `run_watch` module.

Expands the given path to a pidfile and checks if the process ID
found inside is valid (that is, if the process is running). You can
use this to check if a specific application, such as a VPN client or
your DHCP client is running.

Configuration parameters:
    cache_timeout: refresh interval for this module (default None)
    format: see placeholders below (default '%title: %status')
    format_down: format used when the process isn't running, else format
        (default None)
    format_module: display format for this module (default '{output}')
    pidfile: path (glob pattern and '~' both expanded) to a file
        containing the watched process's PID (default None)
    title: label available as the %title placeholder (default None)

Format placeholders:
    %title the configured title
    %status 'yes' if the process is running, 'no' otherwise

format_module placeholders:
    {output} the i3status module's output

Color options:
    color_good: process is running
    color_bad: process is not running

Type: Instance (supports multiple sections via an instance/title)

Notes:
    If pidfile is a glob matching several files, they're checked in
    order and the first readable one decides the result: an unreadable
    match means "not running", even if a later match would have
    succeeded (matches i3status, which gives up at the first unreadable
    match).

    Real i3status has no 'title' config key: it comes from the
    section's title instead (eg `run_watch VPN { }` gives title="VPN").
    This module exposes 'title' as an ordinary config key instead, so
    it works with zero config.

    Both 'title' and 'pidfile' are required: post_config_hook() raises
    if either is unset. Real i3status crashes its whole process instead
    if pidfile is unset while the section is present; this module
    disables just the one module instead.

@author claude

SAMPLE OUTPUT
{'color': '#00FF00', 'full_text': 'DHCP: yes'}
"""

import os
from glob import glob

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    c_int,
    c_strtol,
    format_module_output,
    format_placeholders,
    require_config,
    resolve_cache_timeout,
    select_format,
)


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    format = "%title: %status"
    format_down = None
    format_module = DEFAULT_FORMAT_MODULE
    pidfile = None
    title = None

    def post_config_hook(self):
        self.cache_timeout = resolve_cache_timeout(self.py3, self.cache_timeout)
        require_config(title=self.title, pidfile=self.pidfile)
        self._expanded_pidfile = os.path.expanduser(self.pidfile)

    @staticmethod
    def _process_runs(expanded_pidfile):
        """expanded_pidfile must already have '~' expanded by the caller; that
        part of the path is static config, only the glob itself needs to be
        re-evaluated every tick."""
        # sorted() to match glibc's glob(), which sorts by default (the C code
        # doesn't pass GLOB_NOSORT); Python's glob.glob() makes no such guarantee
        matches = sorted(glob(expanded_pidfile)) or [expanded_pidfile]

        for path in matches:
            try:
                # binary, like slurp() + strtol(): any content parses (0 for none,
                # and kill(0, 0) succeeds), so only open()/read() can fail
                with open(path, "rb") as f:
                    content = f.read(15).decode(errors="replace")
                    pid = c_int(c_strtol(content))  # kill() takes a pid_t
            except OSError:
                return False

            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                continue
            # EPERM: the process exists, we just can't signal it
            except PermissionError:
                return True
            else:
                return True

        return False

    @format_module_output
    def run_watch(self):
        running = self._process_runs(self._expanded_pidfile)

        # format_down only replaces format when set
        selected_format = select_format(self.format, self.format_down, not running)
        placeholders = [("%title", self.title), ("%status", "yes" if running else "no")]

        return {
            "cached_until": self.py3.time_in(self.cache_timeout),
            "full_text": format_placeholders(selected_format, placeholders),
            "color": self.py3.COLOR_GOOD if running else self.py3.COLOR_BAD,
        }


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
