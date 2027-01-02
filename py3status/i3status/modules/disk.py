r"""
Native reimplementation of i3status's `disk` module.

Gets used, free, available and total amount of bytes on the given
mounted filesystem.

Configuration parameters:
    cache_timeout: refresh interval for this module (default None)
    format: see placeholders below (default '%free')
    format_below_threshold: format used when low_threshold applies, else format
        (default None)
    format_module: display format for this module (default '{output}')
    format_not_mounted: format used when path isn't a mount point
        (default '')
    low_threshold: value (interpreted per threshold_type) below which
        color_bad is used; 0 disables this (default 0)
    path: filesystem path to check (default '/')
    prefix_type: 'binary' (Ki/Mi/Gi/Ti), 'decimal' (k/M/G/T) or 'custom'
        (K/M/G/T using a binary base) (default 'binary')
    threshold_type: one of 'percentage_free', 'percentage_avail',
        'bytes_free', 'bytes_avail', or a value prefixed with an iec
        symbol (T/G/M/K) followed by '_bytes_free'/'_bytes_avail'
        (default 'percentage_avail')

Format placeholders:
    %free the free disk space
    %used the used disk space
    %total the total disk space
    %avail the available (non-reserved) disk space
    %percentage_free free space, in percent
    %percentage_used_of_avail used space relative to available, in percent
    %percentage_used used space, in percent
    %percentage_avail available space, in percent

format_module placeholders:
    {output} the i3status module's output

Color options:
    color_bad: value (per threshold_type) is below low_threshold
        (0 disables this)

Type: Instance (supports multiple sections via an instance/title)

Notes:
    Real i3status has no 'path' config key: it comes from the
    section's title instead (eg `disk "/" { }` gives path="/"). This
    module exposes 'path' as an ordinary config key instead, so it
    works with zero config.

@author claude

SAMPLE OUTPUT
{'full_text': '29.2 GiB'}
"""

import os
import re

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    format_module_output,
    format_placeholders,
    resolve_cache_timeout,
    select_format,
)

BINARY_BASE = 1024
DECIMAL_BASE = 1000
MAX_EXPONENT = 4

IEC_SYMBOLS = ["", "Ki", "Mi", "Gi", "Ti"]
SI_SYMBOLS = ["", "k", "M", "G", "T"]
CUSTOM_SYMBOLS = ["", "K", "M", "G", "T"]


# glibc's getmntent() decodes exactly these escapes, nothing else
_MNT_ESCAPES = re.compile(rb"\\040|\\011|\\012|\\134|\\\\")
_MNT_UNESCAPED = {b"\\040": b" ", b"\\011": b"\t", b"\\012": b"\n", b"\\134": b"\\", b"\\\\": b"\\"}


def _mount_dirs(data):
    """Each entry's mnt_dir, as raw bytes, the way glibc's getmntent() reads them."""
    for line in data.split(b"\n"):
        line = line.rstrip(b" \t").lstrip(b" \t")
        if not line or line.startswith(b"#"):
            continue
        # fields are separated by runs of spaces/tabs; mnt_dir is the second
        fields = re.split(rb"[ \t]+", line, maxsplit=2)
        mnt_dir = fields[1] if len(fields) > 1 else b""
        yield _MNT_ESCAPES.sub(lambda m: _MNT_UNESCAPED[m.group()], mnt_dir)


def _is_mount_point(path):
    """
    Mirror i3status: the path must be listed as a mount directory in
    /etc/mtab (or, failing that, /proc/mounts), compared byte for byte
    after dropping one trailing slash; statvfs() succeeding is not enough.
    Bytes, not text: a mount point can be any bytes, not just UTF-8.
    """
    sanitized = os.fsencode(path)
    if len(sanitized) > 1 and sanitized.endswith(b"/"):
        sanitized = sanitized[:-1]
    for mounts_file in ("/etc/mtab", "/proc/mounts"):
        try:
            with open(mounts_file, "rb") as f:
                data = f.read()
        except OSError:
            continue
        return any(mnt_dir == sanitized for mnt_dir in _mount_dirs(data))
    return False


def _percentage(numerator, blocks):
    """
    statvfs on eg /proc reports 0 blocks: C divides by zero as doubles
    rather than failing - 0/0 is a NaN glibc prints as "-nan", anything
    else (an unsigned count, so never negative) is "inf".
    """
    if not blocks:
        return "-nan%" if not numerator else "inf%"
    return f"{100.0 * numerator / blocks:.1f}%"


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    format = "%free"
    format_below_threshold = None
    format_module = DEFAULT_FORMAT_MODULE
    format_not_mounted = ""
    low_threshold = 0
    path = "/"
    prefix_type = "binary"
    threshold_type = "percentage_avail"

    def post_config_hook(self):
        self.cache_timeout = resolve_cache_timeout(self.py3, self.cache_timeout)
        self.prefix_type = (self.prefix_type or "").lower()
        self.threshold_type = (self.threshold_type or "").lower()

    @staticmethod
    def _format_bytes(num_bytes, base, symbols):
        size = float(num_bytes)
        exponent = 0
        while size >= base and exponent < MAX_EXPONENT:
            size /= base
            exponent += 1
        return f"{size:.1f} {symbols[exponent]}B"

    def _print_bytes_human(self, num_bytes, prefix_type):
        """prefix_type must already be normalized (lowercased) by the caller."""
        if prefix_type == "decimal":
            return self._format_bytes(num_bytes, DECIMAL_BASE, SI_SYMBOLS)
        elif prefix_type == "custom":
            return self._format_bytes(num_bytes, BINARY_BASE, CUSTOM_SYMBOLS)
        return self._format_bytes(num_bytes, BINARY_BASE, IEC_SYMBOLS)

    @staticmethod
    def _below_threshold(stat, prefix_type, threshold_type, low_threshold):
        """prefix_type/threshold_type must already be normalized (lowercased)
        by the caller."""
        frsize, blocks, bfree, bavail = stat.f_frsize, stat.f_blocks, stat.f_bfree, stat.f_bavail

        if threshold_type == "percentage_free":
            return bool(blocks) and 100.0 * bfree / blocks < low_threshold
        elif threshold_type == "percentage_avail":
            return bool(blocks) and 100.0 * bavail / blocks < low_threshold
        elif threshold_type == "bytes_free":
            return frsize * bfree < low_threshold
        elif threshold_type == "bytes_avail":
            return frsize * bavail < low_threshold
        elif len(threshold_type) > 6 and threshold_type[1:] in ("bytes_free", "bytes_avail"):
            base = DECIMAL_BASE if prefix_type == "decimal" else BINARY_BASE
            factor = {"t": base**4, "g": base**3, "m": base**2, "k": base}.get(threshold_type[0])
            if factor is None:
                return False
            # the K/M/G/T-prefixed variants use f_bsize, unlike bytes_free/avail
            # above which use f_frsize (an i3status inconsistency)
            if threshold_type[1:] == "bytes_free":
                return stat.f_bsize * bfree < low_threshold * factor
            return stat.f_bsize * bavail < low_threshold * factor
        return False

    @format_module_output
    def disk(self):
        selected_format = self.format
        color = None
        stat = None

        try:
            stat = os.statvfs(self.path)
            # statvfs() works on any path, but only mount points count as mounted
            mounted = _is_mount_point(self.path)
        except OSError:
            mounted = False

        if not mounted:
            selected_format = self.format_not_mounted
        elif self.low_threshold > 0 and self._below_threshold(
            stat, self.prefix_type, self.threshold_type, self.low_threshold
        ):
            color = self.py3.COLOR_BAD
            selected_format = select_format(selected_format, self.format_below_threshold, True)

        # like i3status, a statvfs() that works on a non-mount point still fills
        # format_not_mounted; only a failed one leaves it untouched
        if stat is not None:
            free_bytes = stat.f_frsize * stat.f_bfree
            used_bytes = stat.f_frsize * (stat.f_blocks - stat.f_bfree)
            total_bytes = stat.f_frsize * stat.f_blocks
            avail_bytes = stat.f_frsize * stat.f_bavail
            placeholders = [
                ("%free", self._print_bytes_human(free_bytes, self.prefix_type)),
                ("%used", self._print_bytes_human(used_bytes, self.prefix_type)),
                ("%total", self._print_bytes_human(total_bytes, self.prefix_type)),
                ("%avail", self._print_bytes_human(avail_bytes, self.prefix_type)),
                ("%percentage_free", _percentage(stat.f_bfree, stat.f_blocks)),
                (
                    "%percentage_used_of_avail",
                    _percentage(stat.f_blocks - stat.f_bavail, stat.f_blocks),
                ),
                ("%percentage_used", _percentage(stat.f_blocks - stat.f_bfree, stat.f_blocks)),
                ("%percentage_avail", _percentage(stat.f_bavail, stat.f_blocks)),
            ]
            full_text = format_placeholders(selected_format, placeholders)
        else:
            full_text = selected_format

        response = {"cached_until": self.py3.time_in(self.cache_timeout), "full_text": full_text}
        if color:
            response["color"] = color
        return response


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
