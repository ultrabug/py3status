"""Tests for the tztime i3status-compatible module."""

import pytest


def _require_de_locale():
    import py3status.i3status.helpers as helpers_module

    libc = helpers_module._libc
    probe = libc.newlocale(helpers_module._LC_ALL_MASK, b"de_DE.UTF-8", None) if libc else None
    if not probe:
        pytest.skip("de_DE.UTF-8 locale not available")
    libc.freelocale(probe)


def test_tztime_uses_given_timezone(make_module):
    import py3status.i3status.modules.tztime as tztime_module

    TzTime = tztime_module.Py3status

    module = make_module(TzTime, cache_timeout=1, timezone="Europe/Berlin", format="%Z")
    module.post_config_hook()

    assert module.tztime()["full_text"] in ("CET", "CEST")


def test_tztime_hide_if_equals_localtime(make_module):
    from datetime import datetime

    import py3status.i3status.modules.tztime as tztime_module

    TzTime = tztime_module.Py3status

    local_tz_name = (
        datetime.now().astimezone().tzinfo.key
        if hasattr(datetime.now().astimezone().tzinfo, "key")
        else None
    )

    module = make_module(
        TzTime, cache_timeout=1, timezone=local_tz_name or "", hide_if_equals_localtime=True
    )
    module.post_config_hook()

    assert module.tztime()["full_text"] == ""


def test_tztime_format_time_substitutes_into_format(make_module):
    import py3status.i3status.modules.tztime as tztime_module

    TzTime = tztime_module.Py3status

    module = make_module(
        TzTime,
        cache_timeout=1,
        timezone="Europe/Berlin",
        format="<b>time:</b> %time",
        format_time="%H:%M",
    )
    module.post_config_hook()

    result = module.tztime()["full_text"]
    assert result.startswith("<b>time:</b> ")
    assert "%time" not in result


def test_tztime_format_time_truncated_to_49_chars(make_module):
    # matches i3status's fixed 50-byte stack buffer for format_time's
    # rendered output (STRING_SIZE in print_time.c)
    import py3status.i3status.modules.tztime as tztime_module

    TzTime = tztime_module.Py3status

    module = make_module(
        TzTime,
        cache_timeout=1,
        format="%time",
        format_time="x" * 60,  # all-literal strftime pattern, no directives
    )
    module.post_config_hook()

    result = module.tztime()["full_text"]

    assert result == "x" * 49


def test_tztime_syncs_to_second_boundary(make_module):
    import py3status.i3status.modules.tztime as tztime_module

    module = make_module(tztime_module.Py3status, cache_timeout=1)
    module.post_config_hook()
    module.tztime()
    module.py3.time_in.assert_called_once_with(sync_to=1)


def _tztime(make_module, timezone):
    import py3status.i3status.modules.tztime as tztime_module

    module = make_module(
        tztime_module.Py3status, cache_timeout=1, timezone=timezone, format="%H:%M %Z"
    )
    module.post_config_hook()
    return module


def test_tztime_unknown_timezone_name_is_utc_labelled_with_the_name(make_module):
    # setenv("TZ", "Foo/Bar") in C: no such zone, so UTC named "Foo"
    from datetime import datetime, timezone

    module = _tztime(make_module, "Foo/Bar")

    text = module.tztime()["full_text"]

    assert text.endswith(" Foo")
    assert text.split()[0] == datetime.now(timezone.utc).strftime("%H:%M")


def test_tztime_posix_tz_string(make_module):
    # "CET-1CEST" is a POSIX TZ string, not a zoneinfo key; glibc accepts it
    module = _tztime(make_module, "CET-1CEST")

    assert module.tztime()["full_text"].split()[1] in ("CET", "CEST")


def test_tztime_utc_plus_three_posix_string_is_three_hours_behind(make_module):
    from datetime import datetime, timedelta, timezone

    module = _tztime(make_module, "UTC+3")

    text = module.tztime()["full_text"]

    assert text.endswith(" UTC")
    expected = datetime.now(timezone.utc) - timedelta(hours=3)
    assert text.split()[0] == expected.strftime("%H:%M")


def test_tztime_leading_colon_zone_name(make_module):
    module = _tztime(make_module, ":Europe/Berlin")

    assert module.tztime()["full_text"].split()[1] in ("CET", "CEST")


def test_tztime_posix_tz_leaves_the_process_timezone_alone(make_module, monkeypatch):
    import os

    monkeypatch.setenv("TZ", "Asia/Tokyo")
    module = _tztime(make_module, "UTC+3")

    module.tztime()

    assert os.environ["TZ"] == "Asia/Tokyo"


def test_tztime_unsupported_locale_is_ignored(make_module):
    # setlocale() failing is silent in C: the environment's locale stays in use
    import py3status.i3status.modules.tztime as tztime_module

    module = make_module(tztime_module.Py3status, cache_timeout=1, locale="nope", format="%Y")
    module.post_config_hook()

    assert module.tztime()["full_text"].isdigit()


def test_tztime_locale_is_per_thread_and_never_touches_the_process_locale(make_module):
    # formatting in another locale must not leak into other threads' locale
    # (eg a clock module in the same process rendering in German)
    import locale
    import threading

    import py3status.i3status.modules.tztime as tztime_module

    _require_de_locale()

    module = make_module(
        tztime_module.Py3status, cache_timeout=1, locale="de_DE.UTF-8", format="%B"
    )
    module.post_config_hook()
    before = locale.setlocale(locale.LC_ALL)
    seen = []

    def other_thread():
        # the same call another module's thread would make
        import time

        seen.append(time.strftime("%B", time.strptime("2026-03-05", "%Y-%m-%d")))

    stop = threading.Event()
    results = []

    def formatting():
        while not stop.is_set():
            results.append(module._strftime("%B", (2026, 3, 5, 0, 0, 0, 3, 64, -1)))

    worker = threading.Thread(target=formatting)
    worker.start()
    try:
        for _ in range(50):
            t = threading.Thread(target=other_thread)
            t.start()
            t.join()
    finally:
        stop.set()
        worker.join()

    assert set(seen) == {"March"}
    assert set(results) == {"März"}
    assert locale.setlocale(locale.LC_ALL) == before


def test_tztime_environment_locale_by_default_uses_the_thread_locale(make_module, monkeypatch):
    import py3status.i3status.modules.tztime as tztime_module

    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    _require_de_locale()
    module = make_module(tztime_module.Py3status, cache_timeout=1, format="%B")
    module.post_config_hook()

    from datetime import datetime

    assert module._strftime("%B", datetime(2026, 3, 5).timetuple()) == "März"


def test_tztime_refuses_to_load_without_per_thread_locales(make_module, monkeypatch):
    import pytest

    import py3status.i3status.helpers as helpers_module
    import py3status.i3status.modules.tztime as tztime_module

    monkeypatch.setattr(helpers_module, "_libc", None)
    module = make_module(tztime_module.Py3status, cache_timeout=1)

    with pytest.raises(Exception, match="per-thread locales"):
        module.post_config_hook()


def test_tztime_refresh_follows_the_format(make_module):
    import py3status.i3status.modules.tztime as tztime_module

    cases = [
        ({"format": "%H:%M:%S %Z"}, 1),
        ({"format": "%H:%M %Z"}, 60),
        # only format_time is run through strftime when it is set
        ({"format": "<b>%time</b> %S", "format_time": "%H:%M"}, 60),
        ({"format": "%H:%M", "format_time": "%T"}, 1),
    ]
    for config, expected in cases:
        module = make_module(tztime_module.Py3status, **config)
        module.post_config_hook()
        module.tztime()
        module.py3.time_in.assert_called_once_with(sync_to=expected)


def test_tztime_explicit_cache_timeout_wins_over_the_format(make_module):
    import py3status.i3status.modules.tztime as tztime_module

    module = make_module(tztime_module.Py3status, format="%T", cache_timeout=30)
    module.post_config_hook()
    module.tztime()

    module.py3.time_in.assert_called_once_with(sync_to=30)


def test_tztime_warns_when_format_time_has_no_percent_time_to_fill(make_module):
    import py3status.i3status.modules.tztime as tztime_module

    module = make_module(
        tztime_module.Py3status, cache_timeout=1, format="%H:%M", format_time="%H:%M"
    )
    module.py3.LOG_WARNING = "warning"

    module.post_config_hook()

    module.py3.log.assert_called_once()
    assert "%time" in module.py3.log.call_args[0][0]


def test_tztime_does_not_warn_when_format_has_percent_time(make_module):
    import py3status.i3status.modules.tztime as tztime_module

    module = make_module(
        tztime_module.Py3status, cache_timeout=1, format="<b>%time</b>", format_time="%H:%M"
    )

    module.post_config_hook()

    module.py3.log.assert_not_called()


def test_tztime_format_time_output_is_escaped_only_with_pango_markup(make_module, monkeypatch):
    # man i3status: format_time is "automatically escaped", then replaces %time
    # in format, which stays as written so it can carry markup
    import py3status.i3status.modules.tztime as tztime_module

    def render(markup):
        module = make_module(
            tztime_module.Py3status,
            cache_timeout=1,
            format="<b>%time</b> & %Z",
            format_time="%H<%M>",
        )
        module.py3._get_config_setting = lambda name, default=None: markup
        module.post_config_hook()
        return module.tztime()["full_text"]

    pango = render("pango")
    assert pango.startswith("<b>") and "&lt;" in pango and "&gt;" in pango
    assert pango.endswith("</b> & %Z")  # format itself is not escaped or strftime'd
    assert "<" in render("none").replace("<b>", "").replace("</b>", "")


def _glibc_strftime(tz, fmt, timestamp):
    # what i3status itself would print: setenv("TZ"), localtime_r(), strftime()
    import os
    import subprocess
    import sys

    return subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, time; print(time.strftime(sys.argv[1], time.localtime(int(sys.argv[2]))))",
            fmt,
            str(timestamp),
        ],
        env=dict(os.environ, TZ=tz, LC_ALL="C"),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.rstrip("\n")


@pytest.mark.parametrize(
    "tz",
    [
        # all of these are glibc-only: zoneinfo's own POSIX TZ parser
        # rejects them, or (zero-based Julian days) reads them differently
        "EST5EDT",  # DST with no rules: glibc's posixrules / default rules
        "STD-1DST,M3.5.0",  # a start rule with no end rule
        "AAA3BBB,59,300",
        "UTC",
        "Foo",
        "Fo",  # too short to be a name: unnamed UTC, so %Z is glibc's fallback
        "ABC+25",  # hours clamped to 24: an offset datetime can't hold
        ":Europe/Berlin",
        "CET-1CEST,M3.5.0,M10.5.0/3",
    ],
)
@pytest.mark.parametrize("timestamp", [0, 1711846799, 1711846800, 1729990800, 4000000000])
def test_tztime_glibc_only_timezones_match_glibc(make_module, monkeypatch, tz, timestamp):
    module = _tztime(make_module, tz)
    monkeypatch.setenv("LC_ALL", "C")
    fmt = "%Y-%m-%d %H:%M:%S %Z %z"

    try:
        assert module._render(fmt, timestamp)[1] == _glibc_strftime(tz, fmt, timestamp)
    finally:
        module.kill()


def test_tztime_glibc_zone_never_changes_local_time_for_other_threads(make_module, monkeypatch):
    # a glibc zone must never touch this process's TZ: other threads read local time
    import threading
    import time

    monkeypatch.setenv("TZ", "Asia/Tokyo")
    time.tzset()
    try:
        module = _tztime(make_module, "UTC+3")
        stop = threading.Event()
        seen = set()

        def watch():
            while not stop.is_set():
                seen.add(time.localtime().tm_gmtoff)

        watcher = threading.Thread(target=watch)
        watcher.start()
        try:
            for _ in range(200):
                assert module._render("%z", int(time.time()))[:2] == (-3 * 3600, "-0300")
        finally:
            stop.set()
            watcher.join()
            module.kill()

        assert seen == {9 * 3600}
    finally:
        monkeypatch.undo()
        time.tzset()


def test_tztime_glibc_zone_helper_restarts_after_dying(make_module):
    module = _tztime(make_module, "UTC+3")
    try:
        assert module._render("%H", 0)[:2] == (-3 * 3600, "21")
        module._glibc_zone._proc.kill()
        module._glibc_zone._proc.wait()

        assert module._render("%H", 0)[:2] == (-3 * 3600, "21")
    finally:
        module.kill()


def test_tztime_kill_stops_the_glibc_zone_helper(make_module):
    module = _tztime(make_module, "UTC+3")
    module.tztime()
    proc = module._glibc_zone._proc

    module.kill()

    assert proc.poll() is not None


def test_tztime_zoneinfo_zones_need_no_helper(make_module):
    module = _tztime(make_module, "Europe/Berlin")
    module.tztime()

    assert module._glibc_zone is None
    module.kill()  # harmless without a helper


def test_tztime_glibc_zone_formats_in_the_configured_locale(make_module):
    _require_de_locale()
    module = _tztime(make_module, "CET-1CEST,M3.5.0,M10.5.0/3")
    try:
        march = 1772712000  # 2026-03-05
        module.locale = "de_DE.UTF-8"
        assert module._render("%B", march)[:2] == (3600, "März")
        # an unusable locale is ignored, like setlocale() failing in C
        module.locale = "xx_XX.nonexistent"
        assert module._render("%B", march)[1] in ("March", "März")
    finally:
        module.kill()


def test_tztime_stalled_glibc_zone_helper_is_restarted_not_waited_on(make_module, monkeypatch):
    # a stopped (or wedged) helper never answers; render() must give up on
    # it within the timeout and start a fresh one
    import signal

    import py3status.i3status.modules.tztime as tztime_module

    monkeypatch.setattr(tztime_module, "HELPER_TIMEOUT", 0.5)
    module = _tztime(make_module, "UTC+3")
    try:
        module._render("%H", 0)
        stalled = module._glibc_zone._proc
        stalled.send_signal(signal.SIGSTOP)

        assert module._render("%H", 0)[:2] == (-3 * 3600, "21")
        assert module._glibc_zone._proc is not stalled
        assert stalled.poll() is not None  # killed, not leaked
    finally:
        module.kill()


@pytest.mark.parametrize(
    ("local", "timezone", "hidden"),
    [
        # all from the real i3status binary on 2026-10-06, when Berlin and
        # Paris are on CEST (+02, DST) and the others on +02 without DST
        ("Europe/Berlin", "Europe/Paris", True),
        ("Europe/Berlin", "Etc/GMT-2", False),
        ("Europe/Berlin", "Africa/Johannesburg", False),
        ("Europe/Berlin", "UTC-2", False),
        ("Africa/Johannesburg", "Etc/GMT-2", True),
        ("Africa/Johannesburg", "UTC-2", True),
        ("Africa/Johannesburg", "Europe/Berlin", False),
        ("Africa/Johannesburg", "", True),
    ],
)
def test_tztime_hide_if_equals_localtime_follows_mktime(
    make_module, monkeypatch, local, timezone, hidden
):
    # print_time.c's mktime(local_tm) honors tm_isdst, so an equal UTC offset with
    # a different DST status still shows the module
    import time

    import py3status.i3status.modules.tztime as tztime_module

    monkeypatch.setenv("TZ", local)
    time.tzset()
    monkeypatch.setattr(tztime_module.time, "time", lambda: 1791310715.5)
    try:
        module = make_module(
            tztime_module.Py3status,
            cache_timeout=1,
            timezone=timezone,
            format="%Z",
            hide_if_equals_localtime=True,
        )
        module.post_config_hook()
        try:
            assert (module.tztime()["full_text"] == "") is hidden
        finally:
            module.kill()
    finally:
        monkeypatch.undo()
        time.tzset()
