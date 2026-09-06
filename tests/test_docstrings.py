from py3status.docstrings import (
    _docstring_to_markdown,
    _markdown_to_docstring,
    core_module_docstrings,
    show_modules,
)


def test_core_module_docstrings_no_format_argument():
    # format="rst" support was removed (dead, nothing used it); no format kwarg now
    data = core_module_docstrings()
    assert "clock" in data
    assert "".join(data["clock"]).startswith("Display date and time.")


def test_docstring_to_markdown_and_back_roundtrip():
    # _docstring_to_markdown() and _markdown_to_docstring() are inverse ops -
    # a param's name and description should survive a round trip
    raw = """Do a thing.

Configuration parameters:
    cache_timeout: how often to refresh (default 10)
"""
    markdown = _docstring_to_markdown(raw.strip().split("\n"))
    docstring = _markdown_to_docstring(markdown)
    text = "".join(docstring)
    assert "cache_timeout" in text
    assert "how often to refresh" in text
    assert "(default 10)" in text


def test_show_modules_full_mode_uses_markdown_to_docstring(capsys):
    # show_modules() (py3-cmd list --full) depends on _markdown_to_docstring()
    config = {"full": True, "user": False, "core": False, "include_paths": []}
    show_modules(config, ["clock"])
    out = capsys.readouterr().out
    assert "Configuration parameters:" in out
    assert "- `block_hours`" not in out


def test_show_modules_brief_mode(capsys):
    config = {"full": False, "user": False, "core": False, "include_paths": []}
    show_modules(config, ["clock"])
    out = capsys.readouterr().out
    assert out.startswith("clock")
    assert "Display date and time." in out


def test_markdown_to_docstring_handles_multi_word_bullet_name():
    # a multi-word name (eg hueshift's "dust storm on mars") used to be missed
    markdown = ["Configuration parameters:\n", "\n- `dust storm on mars` 2000\n"]
    text = "".join(_markdown_to_docstring(markdown))
    assert "dust storm on mars: 2000" in text


def test_markdown_to_docstring_handles_angle_bracket_name():
    # a name starting with "<" (eg xrandr's "<OUTPUT>_icon") used to be missed
    markdown = ["Configuration parameters:\n", "\n- `<OUTPUT>_icon` use this icon\n"]
    text = "".join(_markdown_to_docstring(markdown))
    assert "<OUTPUT>_icon: use this icon" in text


def test_markdown_to_docstring_handles_name_only_bullet():
    # a name-only bullet (weather_owm's `format_clouds:`) used to never match
    markdown = ["Format placeholders:\n", "\n- `format_clouds`\n"]
    text = "".join(_markdown_to_docstring(markdown))
    assert "format_clouds:" in text


def test_markdown_to_docstring_handles_multiline_default():
    # a multiline default used to leave a stray "*" on each end
    markdown = [
        "Configuration parameters:\n",
        "\n- `format_time` a list\n",
        "    *(default ['a',\n",
        "    'b'])*\n",
    ]
    text = "".join(_markdown_to_docstring(markdown))
    assert "*(default" not in text
    assert ")*" not in text
    assert "(default ['a',\n        'b'])" in text


def test_show_modules_full_mode_has_no_leftover_markdown():
    # broad sweep: each bug above only showed up in specific modules' docstrings
    import contextlib
    import io

    data = core_module_docstrings()
    config = {"full": True, "user": False, "core": False, "include_paths": []}
    errors = []
    for name in sorted(data):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            show_modules(config, [name])
        out = buf.getvalue()
        for marker in ("- `", "*(default", "**author**", "**license**", "**source**"):
            if marker in out:
                errors.append((name, marker))
    assert not errors, errors
