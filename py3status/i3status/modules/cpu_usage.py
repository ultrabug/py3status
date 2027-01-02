r"""
Native reimplementation of i3status's `cpu_usage` module.

Gets the percentual CPU usage from /proc/stat.

Configuration parameters:
    cache_timeout: refresh interval for this module (default None)
    degraded_threshold: usage percentage at/above which color_degraded is
        used (default 90)
    format: see placeholders below (default '%usage')
    format_above_degraded_threshold: format used when usage is at/above
        degraded_threshold but below max_threshold, else format
        (default None)
    format_above_threshold: format used when usage is at/above
        max_threshold, else format (default None)
    format_module: display format for this module (default '{output}')
    max_threshold: usage percentage at/above which color_bad is used
        (default 95)

Format placeholders:
    %usage overall CPU usage, across all CPUs
    %cpu0, %cpu1, ... usage of an individual CPU, starting from %cpu0

Usage is the percentage of non-idle time since the previous call; the
first ever call reports the average usage since boot, matching i3status.

format_module placeholders:
    {output} the i3status module's output

Color options:
    color_bad: usage is at/above max_threshold
    color_degraded: usage is at/above degraded_threshold

Type: Singleton (supports only one, unnamed section)

Notes:
    color_bad takes precedence over color_degraded if both thresholds
    apply.

    Real i3status also supports FreeBSD/OpenBSD via sysctl(3); this
    module only reads Linux's /proc/stat.

    If path can't be read, outputs "cant read cpu usage" with no
    color, matching i3status.

    'path' is an i3status option here (cfg_opt_t usage_opts,
    default '/proc/stat') absent from the man page for unknown reasons.
    This module supports it if set, but deliberately leaves it out of
    'Configuration parameters' above and off the class body so it
    isn't advertised. It exists purely so tests can point it at a
    fixture file instead of the real /proc/stat.

@author claude

SAMPLE OUTPUT
{'full_text': '02%'}
"""

import os
import re

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    c_idiv,
    format_module_output,
    resolve_cache_timeout,
    select_format,
)

CPU_LINE_RE = re.compile(r"^cpu(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)")
# sscanf(walk + 1, "cpu%d%n", ...): %d skips whitespace and takes a sign
PLACEHOLDER_RE = re.compile(r"%(usage|cpu(\s*[-+]?\d+)?)")
ZERO = (0, 0, 0, 0, 0)


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    degraded_threshold = 90
    format = "%usage"
    format_above_degraded_threshold = None
    format_above_threshold = None
    format_module = DEFAULT_FORMAT_MODULE
    max_threshold = 95

    def post_config_hook(self):
        self.cache_timeout = resolve_cache_timeout(self.py3, self.cache_timeout)
        # undocumented i3status option (see Notes): honored if set, not advertised
        self.path = getattr(self, "path", "/proc/stat")
        # i3status's static state: per-CPU counters sized by the configured
        # (not online) CPU count, and the aggregate kept separately
        self._cpu_count = 0
        self._prev_cpus = []
        self._prev_all = ZERO

    @staticmethod
    def _nprocs_conf():
        return os.sysconf("SC_NPROCESSORS_CONF")  # glibc's get_nprocs_conf()

    @staticmethod
    def _nprocs():
        return os.sysconf("SC_NPROCESSORS_ONLN")  # glibc's get_nprocs()

    def _read_cpu_stats(self, path, cpus):
        """
        Fill in `cpus` (a copy of the previous counters, indexed by CPU)
        from one line per online CPU, as i3status reads them, so a CPU
        that's offline, and has no line, keeps its old counters and adds
        nothing to this interval. Raises ValueError on anything i3status
        treats as an error.
        """
        with open(path) as f:
            if not f.readline():  # skip the aggregate "cpu " line
                raise ValueError("unexpected EOF")
            for _ in range(self._nprocs()):
                match = CPU_LINE_RE.match(f.readline())
                if not match:
                    raise ValueError("not a cpu line")
                idx, user, nice, system, idle = (int(x) for x in match.groups())
                if idx >= len(cpus):
                    raise ValueError("cpu index out of range")
                cpus[idx] = (user, nice, system, idle, user + nice + system + idle)

    @staticmethod
    def _usage_percent(prev, curr):
        prev_idle, prev_total = prev[3], prev[4]
        curr_idle, curr_total = curr[3], curr[4]
        diff_idle = curr_idle - prev_idle
        diff_total = curr_total - prev_total
        if not diff_total:
            return 0
        # C's (1000 * (diff_total - diff_idle) / diff_total + 5) / 10 truncates; it
        # differs from // only when a counter regressed (hot-unplug, resume)
        return c_idiv(c_idiv(1000 * (diff_total - diff_idle), diff_total) + 5, 10)

    @format_module_output
    def cpu_usage(self):
        # a changed CPU count restarts the per-CPU counters (not the aggregate's);
        # the first update compares against zeros, so it reports usage since boot
        cpu_count = self._nprocs_conf()
        if cpu_count != self._cpu_count:
            self._cpu_count = cpu_count
            self._prev_cpus = [ZERO] * cpu_count
        prev_cpus = self._prev_cpus
        curr_cpus = list(prev_cpus)
        try:
            self._read_cpu_stats(self.path, curr_cpus)
        except (OSError, ValueError):
            # like i3status's `goto error`: nothing is carried over
            return {
                "cached_until": self.py3.time_in(self.cache_timeout),
                "full_text": "cant read cpu usage",
            }

        curr_all = tuple(sum(values) for values in zip(ZERO, *curr_cpus))
        usage = self._usage_percent(self._prev_all, curr_all)
        self._prev_all = curr_all
        self._prev_cpus = curr_cpus

        above_threshold = usage >= self.max_threshold
        above_degraded_threshold = not above_threshold and usage >= self.degraded_threshold
        if above_threshold:
            color = self.py3.COLOR_BAD
        elif above_degraded_threshold:
            color = self.py3.COLOR_DEGRADED
        else:
            color = None
        selected_format = select_format(self.format, self.format_above_threshold, above_threshold)
        selected_format = select_format(
            selected_format, self.format_above_degraded_threshold, above_degraded_threshold
        )

        def substitute(match):
            if match.group(1) == "usage":
                return f"{usage:02d}%"
            number = match.group(2)
            # no number, or one beyond the configured CPUs: i3status prints nothing; a
            # negative one would index out of bounds there, so print nothing for it too
            if number is None or not 0 <= int(number) < cpu_count:
                return ""
            # any configured CPU, even an offline one (a 0 delta: "00%")
            cpu_usage = self._usage_percent(prev_cpus[int(number)], curr_cpus[int(number)])
            return f"{cpu_usage:02d}%"

        full_text = PLACEHOLDER_RE.sub(substitute, selected_format)

        response = {
            "cached_until": self.py3.time_in(self.cache_timeout),
            "full_text": full_text,
        }
        if color:
            response["color"] = color
        return response


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
