from py3status.docstrings import _docstring_to_markdown, core_module_docstrings, show_modules


def test_core_module_docstrings_no_format_argument():
    # format="rst" support was removed (dead, nothing used it); no format kwarg now
    data = core_module_docstrings()
    assert "clock" in data
    assert "".join(data["clock"]).startswith("Display date and time.")


def test_docstring_to_markdown_escapes_tags_in_summary():
    # a summary line containing < > & gets HTML-escaped for markdown display -
    # show_modules() (py3-cmd list) has to undo this for plain-text output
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
    # regression guard for the HTML-escaping show_modules() has to undo -
    # a module whose summary contains < > & must print them raw, not escaped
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
    # broad sweep: every core module's one-line summary, run through the real
    # show_modules()/list pipeline, must be plain text - no leftover HTML-escaped
    # tag entities from _docstring_to_markdown()'s display-only escaping.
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
