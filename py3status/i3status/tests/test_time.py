"""Tests for the time i3status-compatible module."""

import pytest


@pytest.fixture
def at_moment(monkeypatch):
    """Pin the local zone and the current time (whole seconds, like tv_sec)."""
    import time

    def pin(tz, timestamp):
        monkeypatch.setenv("TZ", tz)
        time.tzset()
        monkeypatch.setattr(time, "time", lambda: timestamp + 0.75)

    yield pin
    monkeypatch.undo()
    time.tzset()


def test_time_default_format(make_module, at_moment):
    from py3status.i3status.modules.time import Py3status as Time

    at_moment("UTC", 1787734700)
    module = make_module(Time, cache_timeout=1)
    module.post_config_hook()

    result = module.time()

    assert result["full_text"] == "2026-08-26 08:58:20"


def test_time_zone_directives_come_from_the_local_zone(make_module, at_moment):
    # a naive datetime leaves %Z and %z empty; i3status's localtime() fills them
    # (in America/Chicago: "CDT|-0500")
    from py3status.i3status.modules.time import Py3status as Time

    at_moment("America/Chicago", 1791310715)
    module = make_module(Time, cache_timeout=1, format="%Z|%z|%H:%M:%S")
    module.post_config_hook()

    assert module.time()["full_text"] == "CDT|-0500|13:18:35"


def test_time_formats_in_the_environment_locale(make_module, at_moment, monkeypatch):
    # i3status's startup setlocale(LC_ALL, ""); with
    # LC_ALL=de_DE.UTF-8 it prints "Oktober|Di 06 Okt 2026 13:18:35 CDT"
    import py3status.i3status.helpers as helpers_module
    from py3status.i3status.modules.time import Py3status as Time

    libc = helpers_module._libc
    probe = libc.newlocale(helpers_module._LC_ALL_MASK, b"de_DE.UTF-8", None) if libc else None
    if not probe:
        pytest.skip("de_DE.UTF-8 locale not available")
    libc.freelocale(probe)
    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    at_moment("America/Chicago", 1791310715)
    module = make_module(Time, cache_timeout=1, format="%B|%c")
    module.post_config_hook()

    assert module.time()["full_text"] == "Oktober|Di 06 Okt 2026 13:18:35 CDT"


def test_time_syncs_to_second_boundary(make_module):
    from py3status.i3status.modules.time import Py3status as Time

    module = make_module(Time, cache_timeout=1)
    module.post_config_hook()
    module.time()
    module.py3.time_in.assert_called_once_with(sync_to=1)

    module = make_module(Time, cache_timeout=5)
    module.post_config_hook()
    module.time()
    module.py3.time_in.assert_called_once_with(sync_to=5)


def test_time_refresh_follows_the_format_not_the_general_interval(make_module):
    from py3status.i3status.modules.time import Py3status as Time

    module = make_module(Time, format="%H:%M:%S")
    module.py3._get_config_setting = lambda name, default=None: 5  # py3status' default
    module.post_config_hook()
    module.time()
    module.py3.time_in.assert_called_once_with(sync_to=1)

    module = make_module(Time, format="%H:%M")
    module.post_config_hook()
    module.time()
    module.py3.time_in.assert_called_once_with(sync_to=60)


def test_time_explicit_cache_timeout_wins_over_the_format(make_module):
    from py3status.i3status.modules.time import Py3status as Time

    module = make_module(Time, format="%H:%M:%S", cache_timeout=10)
    module.post_config_hook()
    module.time()

    module.py3.time_in.assert_called_once_with(sync_to=10)


def test_time_locale_is_created_once_and_survives_process_setlocale(
    make_module, at_moment, monkeypatch
):
    # the clock module calls setlocale() process-wide; this module formats in the
    # environment's locale, created once, not on every refresh
    import locale

    import py3status.i3status.helpers as helpers_module
    from py3status.i3status.modules.time import Py3status as Time

    libc = helpers_module._libc
    probe = libc.newlocale(helpers_module._LC_ALL_MASK, b"de_DE.UTF-8", None) if libc else None
    if not probe:
        pytest.skip("de_DE.UTF-8 locale not available")
    libc.freelocale(probe)
    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    at_moment("America/Chicago", 1791310715)
    module = make_module(Time, cache_timeout=1, format="%B")
    module.post_config_hook()

    created = []
    real_newlocale = libc.newlocale
    monkeypatch.setattr(libc, "newlocale", lambda *a: created.append(a) or real_newlocale(*a))
    before = locale.setlocale(locale.LC_TIME)
    try:
        locale.setlocale(locale.LC_TIME, "C")
        assert [module.time()["full_text"] for _ in range(3)] == ["Oktober"] * 3
    finally:
        locale.setlocale(locale.LC_TIME, before)
        module.kill()

    assert created == []
