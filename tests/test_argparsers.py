"""Tests for py3status's command line options."""

from py3status.argparsers import build_parser, parse_cli_args


def test_removed_i3status_flags_are_accepted_and_ignored():
    # `status_command py3status -s` (or -u PATH) in a bar config must keep starting
    options = build_parser().parse_args(["-s", "-u", "/usr/bin/i3status"])

    assert options.standalone is True
    assert options.i3status == "/usr/bin/i3status"


def test_removed_i3status_flags_stay_out_of_the_help():
    text = build_parser().format_help()

    assert "--standalone" not in text
    assert "--i3status" not in text


def test_removed_i3status_flags_are_dropped_after_parsing(monkeypatch):
    # they never reach py3status's config
    monkeypatch.setattr("sys.argv", ["py3status", "-s", "-u", "/usr/bin/i3status"])

    options = parse_cli_args()

    assert not hasattr(options, "standalone")
    assert not hasattr(options, "i3status")
