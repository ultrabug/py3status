"""Tests for the read_file i3status-compatible module."""

import pytest


def test_read_file_success(make_module, tmp_path):
    from py3status.i3status.modules.read_file import Py3status as ReadFile

    f = tmp_path / "content.txt"
    f.write_text("line one\nline two")
    module = make_module(ReadFile, path=str(f), title="MyFile")
    module.py3.COLOR_GOOD = "#00FF00"
    module.post_config_hook()

    result = module.read_file()

    assert result["full_text"] == "line oneline two"
    assert result["color"] == "#00FF00"


def test_read_file_missing_uses_format_bad(make_module, tmp_path):
    from py3status.i3status.modules.read_file import Py3status as ReadFile

    module = make_module(ReadFile, path=str(tmp_path / "missing"), title="MyFile")
    module.post_config_hook()

    result = module.read_file()

    assert result["full_text"] == "MyFile - 2: No such file or directory"
    assert result["color"] == "#FF0000"


def test_read_file_no_path_configured_raises(make_module):
    # i3status prints "error: path not configured"; path has no sane default, so raise
    from py3status.i3status.modules.read_file import Py3status as ReadFile

    module = make_module(ReadFile, title="MyFile")

    with pytest.raises(Exception, match="missing path"):
        module.post_config_hook()


def test_read_file_no_title_configured_raises(make_module, tmp_path):
    # i3status always has a title from the section syntax; here it's required, like path
    from py3status.i3status.modules.read_file import Py3status as ReadFile

    module = make_module(ReadFile, path=str(tmp_path / "content.txt"))

    with pytest.raises(Exception, match="missing title"):
        module.post_config_hook()


def test_read_file_no_title_or_path_configured_raises_combined(make_module):
    from py3status.i3status.modules.read_file import Py3status as ReadFile

    module = make_module(ReadFile)

    with pytest.raises(Exception, match="missing title, path"):
        module.post_config_hook()


def test_read_file_success_deterministically_reports_strerror_success(make_module, tmp_path):
    # i3status's errno can leak from an earlier failed syscall; this starts from 0
    from py3status.i3status.modules.read_file import Py3status as ReadFile

    f = tmp_path / "content.txt"
    f.write_text("hi")
    module = make_module(ReadFile, path=str(f), title="T", format="%content|%errno|%error")
    module.post_config_hook()

    assert module.read_file()["full_text"] == "hi|0|Success"


def test_read_file_directory_is_good_but_empty(make_module, tmp_path):
    # open() succeeds on a directory and only read() fails, which the C code
    # treats as a successful (empty) read
    from py3status.i3status.modules.read_file import Py3status as ReadFile

    module = make_module(ReadFile, path=str(tmp_path), title="T", format="[%content]")
    module.py3.COLOR_GOOD = "#00FF00"
    module.post_config_hook()

    result = module.read_file()

    assert result["full_text"] == "[]"
    assert result["color"] == "#00FF00"


def test_read_file_content_ends_at_a_nul_byte(make_module, tmp_path):
    from py3status.i3status.modules.read_file import Py3status as ReadFile

    path = tmp_path / "f"
    path.write_bytes(b"before\x00after")
    module = make_module(ReadFile, title="t", path=str(path))
    module.post_config_hook()

    assert module.read_file()["full_text"] == "before"


def test_resolve_tilde_globs_only_the_first_component(tmp_path, monkeypatch):
    # i3status's resolve_tilde(): glob(GLOB_TILDE) the first component,
    # used only if it matches exactly once
    from py3status.i3status.helpers import resolve_tilde

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "only-one").mkdir()
    (tmp_path / "two-a").mkdir()
    (tmp_path / "two-b").mkdir()

    assert resolve_tilde("~/x/*") == f"{tmp_path}/x/*"
    assert resolve_tilde("~") == str(tmp_path)
    assert resolve_tilde("only-*/f") == "only-one/f"
    assert resolve_tilde("two-*/f") == "two-*/f"  # two matches: left alone
    assert resolve_tilde("missing/f") == "missing/f"
    assert resolve_tilde("/abs/*") == "/abs/*"
