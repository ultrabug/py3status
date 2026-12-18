r"""
Native reimplementation of i3status's `read_file` module.

Outputs the contents of the specified file. You can use this to
check contents of files on your system, for example /proc/uptime.

Configuration parameters:
    cache_timeout: refresh interval for this module (default None)
    format: see placeholders below (default '%content')
    format_bad: format used when path can't be opened
        (default '%title - %errno: %error')
    format_module: display format for this module (default '{output}')
    max_characters: maximum number of characters read from path
        (default 255)
    path: file to read, '~' is expanded (default None)
    title: label available as the %title placeholder (default None)

Format placeholders:
    %title the configured title
    %content the file's content, newlines removed, truncated to
        max_characters
    %errno the errno of the failure to open path, or 0 after a
        successful read
    %error a human readable description of the failure to open path,
        or 'Success' after a successful read

format_module placeholders:
    {output} the i3status module's output

Color options:
    color_good: path was read successfully
    color_bad: path couldn't be opened

Type: Instance (supports multiple sections via an instance/title)

Notes:
    Real i3status has no 'title' config key: it comes from the
    section's title instead (eg `read_file UPTIME { }` gives
    title="UPTIME"). This module exposes 'title' as an ordinary config
    key instead, so it works with zero config.

    Both 'title' and 'path' are required, unlike eg ethernet/wireless's
    interface: post_config_hook() raises if either is unset. Real
    i3status prints "error: path not configured" with no color when
    path is unconfigured, but that state is unreachable here.

    %errno/%error are deterministically 0/'Success' after a successful
    read. Real i3status's errno there is a process-global never reset
    on success, so it can leak a stale nonzero value left over from an
    earlier failed syscall anywhere in the process. That's not a documented
    behavior worth reproducing, so this module always starts from a
    clean errno=0 per call instead.

@author claude

SAMPLE OUTPUT
{'color': '#00FF00', 'full_text': 'Linux'}
"""

import os

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    format_module_output,
    format_placeholders,
    require_config,
    resolve_cache_timeout,
    resolve_tilde,
)


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    format = "%content"
    format_bad = "%title - %errno: %error"
    format_module = DEFAULT_FORMAT_MODULE
    max_characters = 255
    path = None
    title = None

    def post_config_hook(self):
        self.cache_timeout = resolve_cache_timeout(self.py3, self.cache_timeout)
        require_config(title=self.title, path=self.path)
        self._abs_path = resolve_tilde(self.path)

    @format_module_output
    def read_file(self):
        abs_path = self._abs_path
        errno = 0
        content = ""
        ok = False
        try:
            fd = os.open(abs_path, os.O_RDONLY)
        except OSError as err:
            errno = err.errno or 0
        else:
            # like the C code, a successful open() is "good" even if the
            # read() then fails (eg the path is a directory): empty content
            ok = True
            try:
                # a C string: the content ends at the first NUL byte
                data = os.read(fd, self.max_characters).split(b"\0", 1)[0]
                content = data.decode(errors="replace")
            except OSError as err:
                errno = err.errno or 0
            finally:
                os.close(fd)

        # newlines are dropped, not turned into spaces
        content = content.replace("\n", "")

        selected_format = self.format if ok else self.format_bad
        placeholders = [
            ("%title", self.title),
            ("%content", content),
            ("%errno", str(errno)),
            # strerror(0) is "Success"; errno starts at 0 per call, unlike i3status's
            # leftover process global (see Notes)
            ("%error", os.strerror(errno)),
        ]

        return {
            "cached_until": self.py3.time_in(self.cache_timeout),
            "full_text": format_placeholders(selected_format, placeholders),
            "color": self.py3.COLOR_GOOD if ok else self.py3.COLOR_BAD,
        }


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
