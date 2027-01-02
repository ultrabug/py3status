r"""
Native reimplementation of i3status's `tztime` module.

Outputs the current time in the given timezone. See strftime(3) for
format directives; unlike most other placeholders in this package, the
format string here is a raw strftime pattern, not %name placeholders,
except %time, see format_time below.

Configuration parameters:
    cache_timeout: refresh interval for this module; if unset it is worked
        out from format (or format_time, when set): every second when it
        shows seconds, otherwise every minute, ignoring the general
        interval (default None)
    format: strftime(3) format string, or a literal string containing
        %time if format_time is set (default '%Y-%m-%d %H:%M:%S %Z')
    format_module: display format for this module (default '{output}')
    format_time: if set, this strftime(3) pattern is rendered and
        substituted for %time in format, useful to add markup around
        the time without it being escaped by strftime (default None)
    hide_if_equals_localtime: hide the module (empty output) when
        timezone currently has the same UTC offset as local time
        (default False)
    locale: locale to use for this module's strftime output, eg
        'de_DE.UTF-8'; empty uses the environment's locale (default '')
    timezone: an IANA timezone name, eg 'Europe/Berlin'; empty uses
        local time (default '')

Format placeholders:
    the strftime(3) directives, eg %Y %m %d %H %M %S %Z (the format is a raw
    strftime pattern, not %name placeholders)
    %time the format_time output, when format_time is set

format_module placeholders:
    {output} the i3status module's output

Type: Instance (supports multiple sections via an instance/title)

Notes:
    Real i3status has a bug here: it scans format_time itself for
    %time instead of scanning format. Since format_time is normally a
    raw strftime pattern (not containing "%time" literally), the
    documented "add markup around the time" use case is non-functional
    there in practice. This module implements the documented behavior
    instead: format_time's rendered value substitutes into format's
    %time placeholder, and is escaped for markup when general { markup }
    is "pango" (format itself is left as written, so it can hold markup).
    format_time's rendered value is truncated to 49 characters, matching
    the fixed-size stack buffer real i3status renders it into.

    Locales are applied per thread (glibc's uselocale()), not with the
    process-wide setlocale(), so formatting here never changes what other
    py3status modules' threads see. With no locale configured the
    environment's locale is used, as in i3status. This needs glibc's
    newlocale()/uselocale(); the module refuses to load without them.

    A timezone that zoneinfo can't load (a POSIX TZ string like
    "CET-1CEST", a ":"-prefixed name, or an unknown name, which i3status
    renders as UTC) is resolved by glibc itself, in a small helper
    process started with that TZ: glibc has no per-thread timezone, and
    setting the TZ variable in py3status's own process would change the
    local time every other module sees. zoneinfo's own POSIX TZ parser
    is no substitute: it rejects much of what glibc's accepts (eg
    "EST5EDT" with no rules, or "UTC").

@author claude

SAMPLE OUTPUT
{'full_text': '2026-09-20 07:09:25 CEST'}
"""

import json
import os
import select
import subprocess
import sys
import threading
import time
from datetime import datetime
from time import monotonic
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    ThreadLocale,
    escape_markup,
    format_module_output,
    localtime,
    markup_is_pango,
    per_thread_locales_available,
    strftime_refresh_interval,
)

# i3status renders format_time into a fixed 50-byte stack buffer
# (STRING_SIZE in print_time.c); anything past that is truncated
FORMAT_TIME_MAX_LEN = 49

# print_time.c's sequence, run in the helper's own TZ: glibc's %Z for an unnamed
# zone (eg "Fo") uses the process's tzname. Single-threaded, so setlocale() is safe
_GLIBC_HELPER = """
import json, locale, sys, time

def setlocale(name):
    try:
        locale.setlocale(locale.LC_ALL, name)
    except locale.Error:
        pass

setlocale("")
for line in sys.stdin:
    timestamp, fmt, name, local_tm = json.loads(line)
    t = time.localtime(timestamp)
    # hide_if_equals_localtime: mktime() of the local broken-down time, in
    # this zone, honoring its tm_isdst, which is why only glibc can say
    mktime = None
    if local_tm is not None:
        try:
            mktime = int(time.mktime(tuple(local_tm)))
        except (OverflowError, ValueError):
            pass
    if name:
        setlocale(name)
    text = time.strftime(fmt, t)
    if name:
        setlocale("")
    print(json.dumps([t.tm_gmtoff, text, mktime]), flush=True)
"""


# how long one helper exchange may take, process start-up included
HELPER_TIMEOUT = 2.0


class _GlibcZone:
    """glibc's own rendering for any TZ value, without touching this process's TZ."""

    def __init__(self, tz):
        self._env = dict(os.environ, TZ=tz)
        self._lock = threading.Lock()
        self._proc = None

    def _start(self):
        self._proc = subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", _GLIBC_HELPER],
            env=self._env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
        )

    def _exchange(self, request):
        """One request/reply, or None if the helper died or stalled."""
        deadline = monotonic() + HELPER_TIMEOUT
        try:
            self._proc.stdin.write(request)
            fd = self._proc.stdout.fileno()
            reply = b""
            # never wait unbounded: a stopped or wedged helper must not
            # freeze this module's thread
            while not reply.endswith(b"\n"):
                remaining = deadline - monotonic()
                if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
                    return None
                chunk = os.read(fd, 4096)
                if not chunk:
                    return None
                reply += chunk
        except OSError:
            return None
        return reply

    def render(self, timestamp, fmt, locale_name, local_tm=None):
        """
        (tm_gmtoff, strftime(fmt), mktime(local_tm) or None) for the moment,
        as i3status renders it.
        """
        request = (json.dumps([timestamp, fmt, locale_name, local_tm]) + "\n").encode()
        with self._lock:
            for _ in range(2):  # restart once if the helper went away or stalled
                if self._proc is None or self._proc.poll() is not None:
                    self._start()
                reply = self._exchange(request)
                if reply:
                    break
                self.close()
            else:
                raise Exception("glibc timezone helper process failed")
        gmtoff, text, mktime = json.loads(reply)
        return gmtoff, text, mktime

    def close(self):
        if self._proc is not None:
            self._proc.kill()
            self._proc.wait()
            self._proc = None


def _zoneinfo_localtime(timestamp, tz):
    """localtime() as if TZ were `tz`, for a zone zoneinfo can load."""
    when = datetime.fromtimestamp(timestamp, tz)
    offset = int(when.utcoffset().total_seconds())
    return time.struct_time((*when.timetuple(), when.tzname(), offset))


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    format = "%Y-%m-%d %H:%M:%S %Z"
    format_module = DEFAULT_FORMAT_MODULE
    format_time = None
    hide_if_equals_localtime = False
    locale = ""
    timezone = ""

    def post_config_hook(self):
        # see the time module: the format decides, not the general interval.
        # With format_time only that pattern is run through strftime
        if self.cache_timeout is None:
            shown = self.format if self.format_time is None else self.format_time
            self.cache_timeout = strftime_refresh_interval(shown)
        self._pango = markup_is_pango(self.py3)
        if not per_thread_locales_available():
            raise Exception("per-thread locales (newlocale/uselocale from glibc) are unavailable")
        if self.format_time is not None and "%time" not in self.format:
            # nothing to substitute the rendered time into
            self.py3.log(
                "tztime: format_time is set but format has no %time to put it in",
                level=self.py3.LOG_WARNING,
            )
        self._localtime = localtime
        self._glibc_zone = None
        self._locale = ThreadLocale(self.locale)
        if self.timezone:
            try:
                tz = ZoneInfo(self.timezone)
            except (ZoneInfoNotFoundError, ValueError, OSError):
                # i3status passes the value to setenv("TZ"), so let glibc take
                # POSIX strings ("CET-1CEST"), a leading ":" and unknown names
                self._glibc_zone = _GlibcZone(self.timezone)
            else:
                self._localtime = lambda timestamp: _zoneinfo_localtime(timestamp, tz)
                if self.hide_if_equals_localtime:
                    # see tztime(): only glibc's mktime() can decide this
                    self._glibc_zone = _GlibcZone(self.timezone)

    def _strftime(self, fmt, tm):
        # i3status calls setlocale(LC_ALL, "") at startup: no locale means the
        # environment's, and one that can't be set is ignored
        with self._locale.applied():
            return time.strftime(fmt, tm)

    def _render(self, fmt, timestamp, local_tm=None):
        """
        (tm_gmtoff, strftime(fmt), mktime(local_tm) or None) for the moment
        in the configured zone.
        """
        if self._glibc_zone:
            return self._glibc_zone.render(timestamp, fmt, self.locale, local_tm)
        tm = self._localtime(timestamp)
        return tm.tm_gmtoff, self._strftime(fmt, tm), None

    @format_module_output
    def tztime(self):
        now = int(time.time())  # i3status passes whole seconds (tv.tv_sec)
        fmt = self.format if self.format_time is None else self.format_time
        # print_time.c hides when mktime(local_tm) in the target zone returns the
        # same moment; it honors tm_isdst, so in CEST it still shows Etc/GMT-2 (both +02)
        local_tm = list(localtime(now)) if self.hide_if_equals_localtime else None
        _, rendered, mktime = self._render(fmt, now, local_tm)

        if self.hide_if_equals_localtime and (not self.timezone or mktime == now):
            return {
                "cached_until": self.py3.time_in(sync_to=self.cache_timeout),
                "full_text": "",
            }

        if self.format_time is not None:
            time_str = rendered[:FORMAT_TIME_MAX_LEN]
            # format_time is what makes markup in format safe: only its output
            # is escaped (man i3status), and only when markup is pango
            if self._pango:
                time_str = escape_markup(time_str)
            full_text = self.format.replace("%time", time_str)
        else:
            full_text = rendered

        return {
            "cached_until": self.py3.time_in(sync_to=self.cache_timeout),
            "full_text": full_text,
        }

    def kill(self):
        if getattr(self, "_glibc_zone", None):
            self._glibc_zone.close()
        if hasattr(self, "_locale"):
            self._locale.close()


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
