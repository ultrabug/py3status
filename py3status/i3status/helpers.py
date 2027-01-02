"""
Shared helpers for the native i3status-compatible modules.
"""

import contextlib
import ctypes
import glob
import importlib
import math
import os
import re
import struct
import time
from functools import wraps

from py3status.helpers import get_module_name
from py3status.i3status.constants import (
    DEFAULT_FORMAT_MODULE,
    DEFAULT_GENERAL_INTERVAL,
    I3S_BOOLS,
    I3S_MODULE_NAMES,
    I3S_OPTION_TYPES,
    I3S_SINGLE_NAMES,
)


def is_i3status_module_name(name):
    # is this an i3status.conf-style section name (eg "disk /")?
    return get_module_name(name) in I3S_MODULE_NAMES


def is_i3status_single_name(name):
    # i3status type that can never take an instance (eg "time", not "tztime")
    return get_module_name(name) in I3S_SINGLE_NAMES


def resolve_cache_timeout(py3, cache_timeout):
    """
    Resolve a module's effective cache_timeout.

    Real i3status has no per-module interval; a single `general { interval }`
    ticks every configured module together. If the user has explicitly set
    this module's own cache_timeout, that wins (a py3status module-level
    override real i3status doesn't have, but is backwards compatible with
    it). Otherwise fall back to `general { interval }` (or py3status { interval
    }), then to py3status's own default of 5 seconds (i3status: 1), spelt out
    here so it doesn't depend on where the general defaults happen to live.

    cache_timeout must default to None on the class for this to distinguish
    "user configured this module's cache_timeout" from "still the default".
    """
    if cache_timeout is not None:
        return cache_timeout
    return py3._get_config_setting("interval", DEFAULT_GENERAL_INTERVAL)


def require_config(**config):
    """
    Raise if any of the given config values is None, naming all of them
    (in the given order) in a single error.

    Several i3status-compatible modules have config keys with no sane
    default (eg run_watch's title/pidfile, path_exists's title/path,
    read_file's title/path). Call this from post_config_hook() with
    those as keyword arguments.
    """
    missing = [name for name, value in config.items() if value is None]
    if missing:
        raise Exception(f"missing {', '.join(missing)}")


def resolve_tilde(path):
    """
    i3status's resolve_tilde(): glob(GLOB_TILDE) the path's first component
    only, and use the result if there's exactly one match. So "~" and
    "~user" expand, and so does a wildcard in the first component of a
    relative path; anything else is left as it is.
    """
    head, slash, tail = path.partition("/")
    matches = glob.glob(os.path.expanduser(head)) if head else []
    if len(matches) != 1:
        return path
    return matches[0] + slash + tail


def select_format(format, format_override, use_override):
    """
    format_override if use_override and format_override is not None,
    else format.

    Several i3status-compatible modules swap in an alternate format
    string only when both some condition holds (a threshold crossed, a
    down/error state) AND the user configured that alternate
    format (its default is None), eg cpu_usage's format_above_threshold,
    memory's format_degraded, run_watch's format_down.
    """
    return format_override if use_override and format_override is not None else format


def format_module_output(method):
    """
    Decorate a module's method so what it returns goes through its
    format_module, where {output} is the module's own output, so its color
    (color_good, color_bad...) stays on that part, and the rest of
    format_module is free to add text and its own colors.

    The default format_module, "{output}", leaves the response untouched.
    """

    @wraps(method)
    def wrapper(self):  # exactly (self), which is what py3status looks for
        response = method(self)
        if self.format_module == DEFAULT_FORMAT_MODULE:
            return response
        item = {key: value for key, value in response.items() if key != "cached_until"}
        output = {"output": self.py3.composite_create(item)}
        formatted = {
            "composite": self.py3.safe_format(self.format_module, output, force_composite=True)
        }
        if "cached_until" in response:
            formatted["cached_until"] = response["cached_until"]
        return formatted

    return wrapper


def c_printf(fmt, *args):
    """
    printf(fmt, args...), tolerating unused trailing arguments the way C's
    snprintf() does; Python's % operator would raise on them instead.
    """
    for count in range(len(args), -1, -1):
        try:
            return fmt % args[:count]
        except TypeError:
            continue
        except (ValueError, OverflowError):
            # %d of inf/NaN (eg battery's zero-capacity percentage) is undefined
            # in C, so there's no output to match: show 0 rather than crash
            args = tuple(0 if isinstance(a, float) and not math.isfinite(a) else a for a in args)
            return c_printf(fmt, *args)
    return fmt


def format_pct(fmt, value):
    """
    printf(fmt, value, pct_mark), the way i3status formats percentages.

    A format with a single conversion (eg "%.0f%%") leaves pct_mark
    unused, as in C.
    """
    text = c_printf(fmt, value, "%")
    # glibc prints a NaN's sign bit ("-nan"); Python's % drops it
    if value != value and math.copysign(1, value) < 0:
        text = re.sub("nan", r"-\g<0>", text, count=1, flags=re.IGNORECASE)
    return text


# glibc's per-thread locale (newlocale()/uselocale()): setlocale() is process-wide
# and would leak into every other module's thread
_LC_ALL_MASK = sum(1 << category for category in range(13) if category != 6)
try:
    _libc = ctypes.CDLL(None)
    _libc.newlocale.restype = ctypes.c_void_p
    _libc.newlocale.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p]
    _libc.uselocale.restype = ctypes.c_void_p
    _libc.uselocale.argtypes = [ctypes.c_void_p]
    _libc.freelocale.argtypes = [ctypes.c_void_p]
except (OSError, AttributeError):  # not glibc
    _libc = None


def per_thread_locales_available():
    return _libc is not None


class ThreadLocale:
    """
    Locale `name` ("" is the environment's, as i3status's startup
    setlocale(LC_ALL, "") gives it), created once and applied to the
    calling thread only while applied() is active. The process locale
    can't be relied on: py3status's own clock module, for one, changes it
    process-wide. A locale that can't be created is ignored, as i3status
    ignores it; without glibc's per-thread locales this does nothing.
    """

    def __init__(self, name):
        self._locale = _libc.newlocale(_LC_ALL_MASK, name.encode(), None) if _libc else None

    @contextlib.contextmanager
    def applied(self):
        if not self._locale:
            yield
            return
        previous = _libc.uselocale(self._locale)
        try:
            yield
        finally:
            _libc.uselocale(previous)

    def close(self):
        if self._locale:
            _libc.freelocale(self._locale)
            self._locale = None


# strftime directives that print seconds or finer (%S %s %T %c %X %r %f), with
# glibc's flags (%-S) and E/O modifiers (%OS)
_SECONDS_DIRECTIVE = re.compile(r"%[-_0^#]*[EO]?[SsTcXrf]")


def localtime(timestamp):
    """
    time.localtime() that follows a changed system time zone. Python calls
    localtime_r(), which reads /etc/localtime only once; i3status calls
    tzset() on every update.
    """
    time.tzset()
    return time.localtime(timestamp)


def strftime_refresh_interval(format_string):
    """
    How often, in seconds, a strftime format needs to be redrawn to stay
    right: every second if it shows seconds, otherwise every minute.
    Mirrors what the clock module works out from its format.
    """
    without_literal_percents = format_string.replace("%%", "")
    return 1 if _SECONDS_DIRECTIVE.search(without_literal_percents) else 60


# maybe_escape_markup(): what i3status escapes when general { markup = "pango" }
_MARKUP_ESCAPES = {"&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&apos;", '"': "&quot;"}


def escape_markup(text):
    """
    Escape text for pango markup, exactly as i3status's maybe_escape_markup():
    the five XML characters, and control characters as &#xN; (tab, newline and
    carriage return are left alone).
    """
    escaped = []
    for char in text:
        code = ord(char)
        if char in _MARKUP_ESCAPES:
            escaped.append(_MARKUP_ESCAPES[char])
        elif 0x1 <= code <= 0x8 or 0xB <= code <= 0xC or 0xE <= code <= 0x1F:
            escaped.append(f"&#x{code:x};")
        else:
            escaped.append(char)
    return "".join(escaped)


def markup_is_pango(py3):
    """Whether markup is on: i3status only knows "none" (default) and "pango"."""
    return str(py3._get_config_setting("markup", "none")).lower() == "pango"


# C's isspace() and digits are ASCII-only, unlike Python's \s and \d
_C_INTEGER = re.compile(r"[ \t\n\v\f\r]*([+-]?[0-9]+)")
ULONG_MAX = 2**64 - 1


def f32(value):
    """Round to single precision, like storing into a C float."""
    return struct.unpack("f", struct.pack("f", value))[0]


def c_strtol(text):
    """
    Parse a leading base-10 integer like C's strtol(text, NULL, 10): skip
    leading whitespace, accept an optional sign, stop at the first non-digit,
    and return 0 if there are no digits at all (never raises).
    """
    match = _C_INTEGER.match(text)
    if not match:
        return 0
    # strtol() saturates at LONG_MIN/LONG_MAX instead of overflowing
    return max(-(2**63), min(2**63 - 1, int(match.group(1))))


def c_strtoul(text):
    """
    strtoul(text, NULL, 10): like c_strtol(), but a negative number is
    negated as an unsigned long (wrapping around), and overflow saturates
    at ULONG_MAX.
    """
    match = _C_INTEGER.match(text)
    if not match:
        return 0
    value = int(match.group(1))
    if abs(value) > ULONG_MAX:
        return ULONG_MAX
    return value & ULONG_MAX


def c_int(value):
    """Wrap to a C int, like assigning a long to an int (or a pid_t)."""
    return (value + 2**31) % 2**32 - 2**31


def c_atoi(text):
    """atoi(): strtol() truncated to an int."""
    return c_int(c_strtol(text))


def c_idiv(numerator, denominator):
    """
    Integer division that truncates toward zero, like C's `/` on two
    ints, unlike Python's `//`, which floors (rounds toward negative
    infinity). The two only disagree when exactly one operand is
    negative and the division isn't exact, eg -6950 // 100 == -70 but
    C's -6950 / 100 == -69.
    """
    quotient = numerator // denominator
    if quotient < 0 and numerator % denominator != 0:
        quotient += 1
    return quotient


def format_placeholders(format_string, placeholders):
    """
    Replace %placeholder occurrences in format_string.

    placeholders is an ordered sequence of (name, value) pairs, eg
    [("%percentage_used_of_avail", "42.0%"), ("%percentage_used", "12.0%")].

    Matches i3status's own format_placeholders(): a single left-to-right
    scan, checking placeholder names in the given order at each '%' and
    using the first one that matches as a prefix. The order matters when
    one placeholder name is itself a prefix of another (eg %percentage_used
    is a prefix of %percentage_used_of_avail): the more specific name must
    come first or it will never be reached.
    """
    out = []
    i = 0
    length = len(format_string)
    while i < length:
        char = format_string[i]
        if char != "%":
            out.append(char)
            i += 1
            continue
        for name, value in placeholders:
            if format_string.startswith(name, i):
                out.append(value)
                i += len(name)
                break
        else:
            out.append(char)
            i += 1
    return "".join(out)


# module name -> the i3status-compatible module's config key implied by
# its instance
_INSTANCE_CONFIG_KEYS = {
    "battery": "number",
    "cpu_temperature": "zone",
    "disk": "path",
    "ethernet": "interface",
    "path_exists": "title",
    "read_file": "title",
    "run_watch": "title",
    "wireless": "interface",
}

# keys i3status atoi()s from the title that are later used with %d
# (battery's number is too, but that module int()s it itself)
_INT_KEYS = {"zone"}


def instance_config_key(module_name):
    """
    Return the i3status-compatible-only config key this module derives
    from its instance/title (eg 'path' for 'disk', 'title' for
    'run_watch'), or None if this module has no such key.

    Real i3status has no such config option; it takes the value from the
    section's title. parse_config.py fills it in from the title, unless
    the section sets it explicitly.
    """
    return _INSTANCE_CONFIG_KEYS.get(module_name)


def option_type(module_name, option):
    """
    The type i3status reads an option as: bool, int, float or str. It is the type
    of the module's default, where None is an unset text. Returns None if the
    module has no such option, eg on_click.
    """
    if option in I3S_OPTION_TYPES:
        return I3S_OPTION_TYPES[option]
    name = get_module_name(module_name)
    module = importlib.import_module(f"py3status.i3status.modules.{name}")
    if not hasattr(module.Py3status, option):
        return None
    default = getattr(module.Py3status, option)
    return str if default is None else type(default)


def convert_option(module_name, option, value):
    """
    Convert a text value of a bool or number option as i3status does, eg
    hide_seconds = no or max_threshold = "5". Anything else, and text that
    can't be converted, eg min_width = "100%", is returned as it is.
    """
    if not isinstance(value, str):
        return value
    if option == "align":
        return value.lower()
    kind = option_type(module_name, option)
    if kind is bool:
        return I3S_BOOLS.get(value.lower(), value)
    if kind in (int, float):
        for convert in (int, lambda x: int(x, 0), float):
            with contextlib.suppress(ValueError):
                return convert(value)
    return value


# what libconfuse replaces in a double quoted string, plus our own unicode escapes
_TEXT_ESCAPES = re.compile(
    rb"\\(?P<octal>[0-3]?[0-7]{1,2})"
    rb"|\\x(?P<hex>[0-9A-Fa-f]{1,2})"
    rb"|(?P<unicode>\\u[0-9A-Fa-f]{4}|\\U[0-9A-Fa-f]{8}|\\N\{[^}]+\})"
    rb"|\\(?P<char>.)"
    rb"|\$\{(?P<env>[^}]*)\}"
)

_TEXT_CHARS = {
    b"a": b"\a",
    b"b": b"\b",
    b"e": b"\x1b",
    b"f": b"\f",
    b"n": b"\n",
    b"r": b"\r",
    b"t": b"\t",
    b"v": b"\v",
}


def _replace_text_escape(match):
    if match["octal"]:
        return bytes([int(match["octal"], 8)])
    if match["hex"]:
        return bytes([int(match["hex"], 16)])
    if match["unicode"]:
        return match["unicode"].decode("unicode-escape").encode()
    if match["char"]:
        return _TEXT_CHARS.get(match["char"], match["char"])
    name, _, default = match["env"].decode().partition(":-")
    return os.environ.get(name, default).encode()


def parse_text(value):
    r"""
    Read the value of a text option as written in the config, as i3status does.
    Without quotes it is kept as it is, eg 5, 1.50 or none. Double quotes allow
    escapes like \n and \x41, and environment variables like ${HOME}.
    """
    if len(value) > 1 and value[0] == value[-1] == '"':
        # bytes, as \xc3\xa9 is one character
        text = _TEXT_ESCAPES.sub(_replace_text_escape, value[1:-1].encode())
        return text.decode(errors="replace")
    if len(value) > 1 and value[0] == value[-1] == "'":
        return re.sub(r"\\(['\\])", r"\1", value[1:-1])
    return value


def translate_instance(name):
    """
    Given an i3status order-entry (eg 'disk /home', 'battery 0',
    'load'), return a dict of the i3status-compatible config key(s)
    implied by its instance/title portion, eg {'path': '/home'},
    {'number': '0'}.

    Several i3status modules derive part of their behavior from the
    config section's own title/instance rather than a separate config
    key: `disk "/home" { }` implies path="/home", `battery 0 { }`
    implies number=0 (i3status.c's CASE_SEC_TITLE
    blocks: .path = title, .number = atoi(title), etc). py3status
    modules have no way to discover this on their own: py3status
    doesn't tell a module what section name it was configured under,
    unlike i3status's C code. This fills that gap, so an unmodified
    i3status.conf section's instance can be translated into the
    equivalent config key without the user having to duplicate it by
    hand.

    Returns {} for modules with no title-derived config key (eg 'load',
    'tztime', 'volume'; the latter two do have a title in real
    i3status, but it's only used for i3bar instance metadata there, not
    derived into any actual config value), or if name has no
    instance/title at all.
    """
    module_name, _, instance = name.partition(" ")
    if not instance:
        return {}
    key = instance_config_key(module_name)
    if key is None:
        return {}
    if key in _INT_KEYS:
        return {key: c_atoi(instance)}  # i3status.c: .zone = atoi(title)
    return {key: instance}
