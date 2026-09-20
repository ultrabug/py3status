from unittest.mock import Mock

import pytest

from py3status.module_options import ModuleOptions, resolve_resources

UNSET = type("Unset", (), {"none_setting": True})()


def options(**settings):
    py3 = Mock()
    py3._get_color.side_effect = lambda color: color
    return ModuleOptions(lambda name: settings.get(name, UNSET), py3)


def block(text="x", **kwargs):
    return {"full_text": text, **kwargs}


def test_nothing_configured():
    opts = options()
    blocks = [block()]
    opts.process_composite(blocks)
    assert blocks == [block()]


@pytest.mark.parametrize(
    "settings, error",
    [
        ({"min_width": "a"}, TypeError),
        ({"min_width": 1, "align": "up"}, ValueError),
        ({"separator_block_width": "a"}, TypeError),
        ({"min_length": "a"}, TypeError),
        ({"min_length": 1, "position": "up"}, ValueError),
        ({"markup": "html"}, ValueError),
        ({"border": "#fff", "border_top": "a"}, TypeError),
    ],
)
def test_invalid(settings, error):
    with pytest.raises(error):
        options(**settings)


def test_invalid_color():
    py3 = Mock()
    py3._get_color.return_value = None
    with pytest.raises(ValueError):
        ModuleOptions(lambda name: "bad" if name == "background" else UNSET, py3)


def test_background_and_border_only_outer_edges():
    opts = options(background="#111", border="#222", border_top=2)
    blocks = [block("a"), block("b"), block("c")]
    opts.process_composite(blocks)
    assert [b["border_left"] for b in blocks] == [1, 0, 0]
    assert [b["border_right"] for b in blocks] == [0, 0, 1]
    assert all(b["background"] == "#111" and b["border_top"] == 2 for b in blocks)


def test_color_does_not_override_block_color():
    blocks = [block("a"), block("b", color="#333")]
    options().process_composite(blocks, color="#444")
    assert [b["color"] for b in blocks] == ["#444", "#333"]


def test_urgent_options_apply_only_when_urgent():
    opts = options(urgent_background="#f00", urgent_foreground="#fff", urgent_border="#0f0")
    blocks = [block()]
    opts.process_composite(blocks, urgent=False)
    assert blocks == [block()]
    blocks = [block(urgent=True)]
    opts.process_composite(blocks, urgent=True)
    assert blocks[0]["background"] == "#f00"
    assert blocks[0]["color"] == "#fff"
    assert blocks[0]["border"] == "#0f0"
    assert "urgent" not in blocks[0]


def test_urgent_kept_without_urgent_options_and_dropped_when_disallowed():
    blocks = [block(urgent=True)]
    options().process_composite(blocks, urgent=True)
    assert blocks[0]["urgent"] is True
    blocks = [block(urgent=True)]
    options(allow_urgent=False).process_composite(blocks, urgent=True)
    assert "urgent" not in blocks[0]


def test_i3bar_options_on_last_block():
    blocks = [block("a"), block("b")]
    options(min_width=5, align="center", separator_block_width=3).process_composite(blocks)
    assert "min_width" not in blocks[0]
    assert blocks[1]["min_width"] == 5
    assert blocks[1]["align"] == "center"
    assert blocks[1]["separator_block_width"] == 3


def test_markup_on_all_blocks():
    blocks = [block("a"), block("b")]
    options(markup="pango").process_composite(blocks)
    assert [b["markup"] for b in blocks] == ["pango", "pango"]


@pytest.mark.parametrize(
    "position, expected",
    [("left", ["ab", "c  "]), ("right", ["  ab", "c"])],
)
def test_min_length_position(position, expected):
    blocks = [block("ab"), block("c")]
    options(min_length=5, position=position).process_composite(blocks)
    assert [b["full_text"] for b in blocks] == expected


def test_min_length_skipped_when_long_enough():
    blocks = [block("abcdef")]
    options(min_length=3).process_composite(blocks)
    assert blocks[0]["full_text"] == "abcdef"


def test_process_simple():
    result = {"full_text": "x", "urgent": True}
    options(allow_urgent=False, min_width=4).process_simple(result)
    assert result == {"full_text": "x", "min_width": 4}


def test_resolve_resources():
    resources = [("color", "*.color1", "#000"), ("width", "*.width", 3)]
    assert resolve_resources(resources, {"*.color1": "#abc"}) == {"color": "#abc", "width": 3}


@pytest.mark.parametrize("resources", ["x", [("a", "b")], [["a", "b", "c"]]])
def test_resolve_resources_invalid(resources):
    with pytest.raises(TypeError):
        resolve_resources(resources, {})
