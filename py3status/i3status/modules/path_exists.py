r"""
Native reimplementation of i3status's `path_exists` module.

Checks if the given path exists in the filesystem. You can use this
to check if something is active, like for example a VPN tunnel
managed by NetworkManager.

Configuration parameters:
    cache_timeout: refresh interval for this module (default None)
    format: see placeholders below (default '%title: %status')
    format_down: format used when path doesn't exist, else format
        (default None)
    format_module: display format for this module (default '{output}')
    path: filesystem path to check (default None)
    title: label available as the %title placeholder (default None)

Format placeholders:
    %title the configured title
    %status 'yes' if path exists, 'no' otherwise

format_module placeholders:
    {output} the i3status module's output

Color options:
    color_good: path exists
    color_bad: path doesn't exist

Type: Instance (supports multiple sections via an instance/title)

Notes:
    Real i3status has no 'title' config key: it comes from the
    section's title instead (eg `path_exists VPN { }` gives
    title="VPN"; the "X: no" example below is really just the section
    title showing through). This module exposes 'title' as an ordinary
    config key instead, so it works with zero config.

    Both 'title' and 'path' are required: post_config_hook() raises if
    either is unset. Real i3status has no distinct error styling for a
    missing path either: it silently renders an empty %status-driven
    "no" (uncolored) instead.

@author claude

SAMPLE OUTPUT
{'color': '#00FF00', 'full_text': 'VPN: yes'}
"""

import os

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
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
    path = None
    title = None

    def post_config_hook(self):
        self.cache_timeout = resolve_cache_timeout(self.py3, self.cache_timeout)
        require_config(title=self.title, path=self.path)

    @format_module_output
    def path_exists(self):
        # stat() semantics: a dangling symlink doesn't exist
        exists = os.path.exists(self.path)

        # format_down only replaces format when set; the color follows exists either way
        selected_format = select_format(self.format, self.format_down, not exists)
        placeholders = [("%title", self.title), ("%status", "yes" if exists else "no")]

        return {
            "cached_until": self.py3.time_in(self.cache_timeout),
            "full_text": format_placeholders(selected_format, placeholders),
            "color": self.py3.COLOR_GOOD if exists else self.py3.COLOR_BAD,
        }


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
