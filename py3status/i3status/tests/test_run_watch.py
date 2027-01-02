"""Tests for the run_watch i3status-compatible module."""

import os

import pytest


def test_run_watch_process_running(make_module, tmp_path):
    from py3status.i3status.modules.run_watch import Py3status as RunWatch

    pidfile = tmp_path / "test.pid"
    pidfile.write_text(str(os.getpid()))
    module = make_module(RunWatch, pidfile=str(pidfile), title="test")
    module.py3.COLOR_GOOD = "#00FF00"
    module.post_config_hook()

    result = module.run_watch()

    assert result["full_text"] == "test: yes"
    assert result["color"] == "#00FF00"


def test_run_watch_process_not_running_uses_format_down(make_module, tmp_path):
    from py3status.i3status.modules.run_watch import Py3status as RunWatch

    pidfile = tmp_path / "test.pid"
    pidfile.write_text("999999999")
    module = make_module(RunWatch, pidfile=str(pidfile), title="test", format_down="DEAD")
    module.post_config_hook()

    result = module.run_watch()

    assert result["full_text"] == "DEAD"
    assert result["color"] == "#FF0000"


def test_run_watch_no_pidfile_configured_raises(make_module):
    # i3status dies on glob(NULL); this raises so py3status disables only this module
    from py3status.i3status.modules.run_watch import Py3status as RunWatch

    module = make_module(RunWatch, title="test")

    with pytest.raises(Exception, match="missing pidfile"):
        module.post_config_hook()


def test_run_watch_glob_stops_at_first_unreadable_match(make_module, tmp_path):
    # matches i3status: gives up at the first unreadable glob match rather
    # than trying the rest, even if a later one would succeed
    from py3status.i3status.modules.run_watch import Py3status as RunWatch

    (tmp_path / "a.pid").mkdir()  # open() works, read() fails: slurp() gives up
    (tmp_path / "b.pid").write_text(str(os.getpid()))
    module = make_module(RunWatch, pidfile=str(tmp_path / "*.pid"), title="test")
    module.post_config_hook()

    result = module.run_watch()

    assert result["full_text"] == "test: no"
    assert result["color"] == "#FF0000"


def test_run_watch_no_title_configured_raises(make_module, tmp_path):
    # i3status always has a title from the section syntax; here it's required, like pidfile
    from py3status.i3status.modules.run_watch import Py3status as RunWatch

    pidfile = tmp_path / "test.pid"
    pidfile.write_text(str(os.getpid()))
    module = make_module(RunWatch, pidfile=str(pidfile))

    with pytest.raises(Exception, match="missing title"):
        module.post_config_hook()


def test_run_watch_no_title_or_pidfile_configured_raises_combined(make_module):
    from py3status.i3status.modules.run_watch import Py3status as RunWatch

    module = make_module(RunWatch)

    with pytest.raises(Exception, match="missing title, pidfile"):
        module.post_config_hook()


def test_run_watch_garbage_pidfile_counts_as_running(make_module, tmp_path):
    # strtol() gives 0 for garbage and kill(0, 0) succeeds, so real i3status
    # reports "running"
    from py3status.i3status.modules.run_watch import Py3status as RunWatch

    pidfile = tmp_path / "x.pid"
    pidfile.write_text("not-a-number")
    module = make_module(RunWatch, pidfile=str(pidfile), title="test")
    module.post_config_hook()

    assert module.run_watch()["full_text"] == "test: yes"


def test_run_watch_binary_pidfile_content_does_not_raise(make_module, tmp_path):
    # slurp() is a raw byte read: a non-UTF8 pidfile must not crash this module
    from py3status.i3status.modules.run_watch import Py3status as RunWatch

    pidfile = tmp_path / "x.pid"
    pidfile.write_bytes(b"\xff\xfe\x00garbage")
    module = make_module(RunWatch, pidfile=str(pidfile), title="test")
    module.post_config_hook()

    # no leading digits: strtol() gives 0, and kill(0, 0) succeeds
    assert module.run_watch()["full_text"] == "test: yes"


def test_run_watch_pid_with_trailing_garbage(make_module, tmp_path):
    from py3status.i3status.modules.run_watch import Py3status as RunWatch

    pidfile = tmp_path / "x.pid"
    pidfile.write_text(f"{os.getpid()} (my daemon)\n")
    module = make_module(RunWatch, pidfile=str(pidfile), title="test")
    module.post_config_hook()

    assert module.run_watch()["full_text"] == "test: yes"


def test_run_watch_pid_out_of_range_wraps_to_a_pid_t(make_module, tmp_path):
    # kill(strtol(...), 0): the long is truncated to a 32-bit pid_t, so this is
    # pid 1, not an OverflowError
    from py3status.i3status.modules.run_watch import Py3status as RunWatch

    pidfile = tmp_path / "x.pid"
    pidfile.write_text("4294967297")
    module = make_module(RunWatch, pidfile=str(pidfile), title="test")
    module.post_config_hook()

    assert module.run_watch()["full_text"] == "test: yes"


def test_run_watch_huge_pid_does_not_raise(make_module, tmp_path):
    from py3status.i3status.modules.run_watch import Py3status as RunWatch

    pidfile = tmp_path / "x.pid"
    pidfile.write_text("999999999999999")  # wraps to a pid that isn't running
    module = make_module(RunWatch, pidfile=str(pidfile), title="test")
    module.post_config_hook()

    assert module.run_watch()["full_text"] == "test: no"
