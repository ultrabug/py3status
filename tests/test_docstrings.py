from py3status.docstrings import _docstring_to_markdown, core_module_docstrings, show_modules


def test_core_module_docstrings_no_format_argument():
    # format="rst" support was removed (dead, nothing used it); no format kwarg now
    data = core_module_docstrings()
    assert "clock" in data
    assert "".join(data["clock"]).startswith("Display date and time.")


def test_core_module_docstrings_name_filter_skips_unmatched_modules():
    # name_filter skips parsing unmatched files, not just filters the results
    data = core_module_docstrings(name_filter=["clock"])
    assert list(data) == ["clock"]

    data = core_module_docstrings(name_filter=["keyboard*"])
    assert set(data) == {"keyboard_layout", "keyboard_locks"}


def test_docstring_to_markdown_escapes_tags_in_summary():
    # a summary containing < > & gets HTML-escaped for markdown display
    raw = "Do a thing with <input> & things.\n"
    markdown = _docstring_to_markdown(raw.strip().split("\n"))
    assert "&lt;input&gt;" in markdown[0]
    assert "&amp;" in markdown[0]


def test_show_modules_brief_mode(capsys):
    config = {"user": False, "core": False, "include_paths": []}
    show_modules(config, ["clock"])
    out = capsys.readouterr().out
    assert out.startswith("clock")
    assert "Display date and time." in out


def test_show_modules_unescapes_tags_in_summary(capsys, monkeypatch):
    # show_modules() must undo the escaping - print < > & raw, not as entities
    def fake_docstrings(**kwargs):
        return {"fake_module": ["Do a thing with <input> & things.\n"]}

    monkeypatch.setattr("py3status.docstrings.core_module_docstrings", fake_docstrings)
    config = {"user": False, "core": False, "include_paths": []}
    show_modules(config, ["fake_module"])
    out = capsys.readouterr().out
    assert "<input>" in out
    assert "&lt;" not in out
    assert " & things." in out


def test_show_modules_brief_mode_has_no_leftover_markdown():
    # broad sweep: no module's summary should leak HTML-escaped tag entities
    import contextlib
    import io

    data = core_module_docstrings()
    config = {"user": False, "core": False, "include_paths": []}
    errors = []
    for name in sorted(data):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            show_modules(config, [name])
        out = buf.getvalue()
        for marker in ("&lt;", "&gt;", "&amp;"):
            if marker in out:
                errors.append((name, marker))
    assert not errors, errors
