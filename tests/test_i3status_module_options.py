from unittest.mock import Mock

import pytest

from py3status.i3status.module_options import (
    apply_module_options,
    dispatch_click,
    needs_composite,
    parse_module_options,
)


def make_py3():
    py3 = Mock()
    py3._get_color.side_effect = lambda c: c
    py3._py3_wrapper.config.get.return_value = None
    return py3


def test_parse_module_options_none_configured():
    module = {"name": "load"}
    assert parse_module_options(module, make_py3()) is None
    assert module == {"name": "load"}


def test_parse_module_options_on_click():
    module = {"name": "load", "on_click 1": "exec foo", "format": "%1min"}
    options = parse_module_options(module, make_py3())
    assert options == {"clicks": {"1": "exec foo"}}
    assert "on_click 1" not in module
    assert module["format"] == "%1min"


@pytest.mark.parametrize("button", ["0", "20", "x"])
def test_parse_module_options_on_click_invalid_button(button):
    module = {"name": "load", f"on_click {button}": "exec foo"}
    with pytest.raises(Exception, match="button not in range"):
        parse_module_options(module, make_py3())


def test_parse_module_options_on_click_missing_button():
    module = {"name": "load", "on_click": "exec foo"}
    with pytest.raises(Exception, match="button not in range"):
        parse_module_options(module, make_py3())


def test_parse_module_options_min_length_and_position():
    module = {"name": "load", "min_length": 10, "position": "center"}
    options = parse_module_options(module, make_py3())
    assert options["min_length"] == 10
    assert options["position"] == "center"
    assert options["random"] in (0, 1)
    assert "min_length" not in module and "position" not in module


def test_parse_module_options_min_length_defaults_position_left():
    module = {"name": "load", "min_length": 10}
    options = parse_module_options(module, make_py3())
    assert options["position"] == "left"


def test_parse_module_options_min_length_must_be_int():
    module = {"name": "load", "min_length": "10"}
    with pytest.raises(Exception, match="must be an int"):
        parse_module_options(module, make_py3())


def test_parse_module_options_position_must_be_valid():
    module = {"name": "load", "min_length": 10, "position": "up"}
    with pytest.raises(Exception, match="position must be one of"):
        parse_module_options(module, make_py3())


def test_parse_module_options_background():
    module = {"name": "load", "background": "#112233"}
    options = parse_module_options(module, make_py3())
    assert options == {"background": "#112233"}
    assert "background" not in module


def test_parse_module_options_background_invalid():
    py3 = Mock()
    py3._get_color.return_value = None
    py3._py3_wrapper.config.get.return_value = None
    module = {"name": "load", "background": "notacolor"}
    with pytest.raises(Exception, match="invalid background color"):
        parse_module_options(module, py3)


def test_parse_module_options_border_defaults_sides():
    module = {"name": "load", "border": "#ff0000"}
    options = parse_module_options(module, make_py3())
    assert options["border"] == "#ff0000"
    for side in ("top", "right", "bottom", "left"):
        assert options[f"border_{side}"] == 1


def test_parse_module_options_border_custom_sides():
    module = {"name": "load", "border": "#ff0000", "border_left": 3}
    options = parse_module_options(module, make_py3())
    assert options["border_left"] == 3
    assert options["border_right"] == 1
    assert "border_left" not in module


def test_parse_module_options_border_side_without_border_raises():
    module = {"name": "load", "border_left": 3}
    with pytest.raises(Exception, match="border_<side> set without border"):
        parse_module_options(module, make_py3())
    # still popped so it never leaks into the generated i3status.conf
    assert "border_left" not in module


def test_parse_module_options_markup():
    module = {"name": "load", "markup": "pango"}
    options = parse_module_options(module, make_py3())
    assert options == {"markup": "pango"}
    assert "markup" not in module


def test_parse_module_options_markup_invalid():
    module = {"name": "load", "markup": "html"}
    with pytest.raises(Exception, match="markup must be one of"):
        parse_module_options(module, make_py3())


def test_parse_module_options_color():
    module = {"name": "load", "color": "#abcdef"}
    options = parse_module_options(module, make_py3())
    assert options == {"color": "#abcdef"}
    assert "color" not in module


def test_parse_module_options_color_invalid():
    py3 = Mock()
    py3._get_color.return_value = None
    py3._py3_wrapper.config.get.return_value = None
    module = {"name": "load", "color": "notacolor"}
    with pytest.raises(Exception, match="invalid color"):
        parse_module_options(module, py3)


def test_parse_module_options_allow_urgent_false():
    module = {"name": "load", "allow_urgent": False}
    options = parse_module_options(module, make_py3())
    assert options == {"allow_urgent": False}


def test_parse_module_options_allow_urgent_true_is_default_noop():
    module = {"name": "load", "allow_urgent": True}
    options = parse_module_options(module, make_py3())
    assert options is None


def test_parse_module_options_urgent_border_defaults_sides():
    module = {"name": "load", "urgent_border": "#ff0000"}
    options = parse_module_options(module, make_py3())
    assert options["urgent_border"] == "#ff0000"
    for side in ("top", "right", "bottom", "left"):
        assert options[f"urgent_border_{side}"] == 1


def test_parse_module_options_urgent_border_side_without_urgent_border_raises():
    module = {"name": "load", "urgent_border_left": 3}
    with pytest.raises(Exception, match="urgent_border_<side> set without urgent_border"):
        parse_module_options(module, make_py3())


def test_parse_module_options_urgent_background_and_foreground():
    module = {"name": "load", "urgent_background": "#f00", "urgent_foreground": "#fff"}
    options = parse_module_options(module, make_py3())
    assert options == {"urgent_background": "#f00", "urgent_foreground": "#fff"}


def test_parse_module_options_block_level_passthrough():
    module = {
        "name": "load",
        "min_width": 50,
        "align": "center",
        "separator": False,
        "separator_block_width": 5,
    }
    options = parse_module_options(module, make_py3())
    assert options == {
        "min_width": 50,
        "align": "center",
        "separator": False,
        "separator_block_width": 5,
    }
    assert module == {"name": "load"}


def test_parse_module_options_resources_resolves_matching_pattern():
    py3 = make_py3()
    py3._py3_wrapper.config.get.return_value = {
        "*.color0": "#abcdef",
        "*.background": "#000000",
    }
    module = {
        "name": "load",
        "resources": [("border", "*.color0", "#fallback")],
    }
    options = parse_module_options(module, py3)
    assert options["border"] == "#abcdef"
    assert "resources" not in module
    assert "border" not in module


def test_parse_module_options_resources_falls_back_when_no_match():
    py3 = make_py3()
    py3._py3_wrapper.config.get.return_value = {"*.other": "#111111"}
    module = {
        "name": "load",
        "resources": [("border", "*.color0", "#fallback")],
    }
    options = parse_module_options(module, py3)
    assert options["border"] == "#fallback"


def test_parse_module_options_resources_no_xresources_available():
    py3 = make_py3()
    py3._py3_wrapper.config.get.return_value = None
    module = {"name": "load", "resources": [("border", "*.color0", "#fallback")]}
    options = parse_module_options(module, py3)
    assert options["border"] == "#fallback"


def test_parse_module_options_resources_invalid_shape():
    module = {"name": "load", "resources": [("border", "*.color0")]}
    with pytest.raises(Exception, match="resources must be a list of 3-tuples"):
        parse_module_options(module, make_py3())


def test_needs_composite():
    assert needs_composite(None) is False
    assert needs_composite({}) is False
    assert needs_composite({"clicks": {"1": "x"}}) is True
    assert needs_composite({"min_length": 5, "position": "left", "random": 0}) is True
    assert needs_composite({"background": "#000"}) is True
    assert needs_composite({"border": "#fff", "border_left": 1}) is True
    assert needs_composite({"markup": "pango"}) is True


def test_apply_module_options_noop_without_options_or_output():
    output = [{"full_text": "x"}]
    apply_module_options(output, None, "load", {})
    assert output == [{"full_text": "x"}]
    apply_module_options([], {"clicks": {"1": "x"}}, "load", {})


def test_apply_module_options_click_single_block():
    output = [{"full_text": "1.36"}]
    clicks_registry = {}
    apply_module_options(output, {"clicks": {"1": "exec foo"}}, "load", clicks_registry)
    assert output[0]["index"] == "load"
    assert clicks_registry == {"load": {"1": "exec foo"}}


def test_apply_module_options_click_multi_block_indexes():
    output = [{"full_text": "a"}, {"full_text": "b"}]
    clicks_registry = {}
    apply_module_options(output, {"clicks": {"1": "exec foo"}}, "load", clicks_registry)
    assert output[0]["index"] == "load 0"
    assert output[1]["index"] == "load 1"
    assert clicks_registry == {
        "load 0": {"1": "exec foo"},
        "load 1": {"1": "exec foo"},
    }


def test_apply_module_options_background_and_border_single_block():
    output = [{"full_text": "x"}]
    apply_module_options(
        output,
        {
            "background": "#222",
            "border": "#f00",
            "border_top": 1,
            "border_right": 1,
            "border_bottom": 1,
            "border_left": 1,
        },
        "memory",
        {},
    )
    block = output[0]
    assert block["background"] == "#222"
    assert block["border"] == "#f00"
    assert block["border_left"] == 1
    assert block["border_right"] == 1


def test_apply_module_options_border_suppressed_between_multi_blocks():
    output = [{"full_text": "a"}, {"full_text": "b"}, {"full_text": "c"}]
    apply_module_options(
        output,
        {
            "border": "#f00",
            "border_top": 1,
            "border_right": 1,
            "border_bottom": 1,
            "border_left": 1,
        },
        "memory",
        {},
    )
    # left border only on the first block, right border only on the last
    assert output[0]["border_left"] == 1
    assert output[0]["border_right"] == 0
    assert output[1]["border_left"] == 0
    assert output[1]["border_right"] == 0
    assert output[2]["border_left"] == 0
    assert output[2]["border_right"] == 1


def test_apply_module_options_markup_applies_to_all_blocks():
    output = [{"full_text": "a"}, {"full_text": "b"}]
    apply_module_options(output, {"markup": "pango"}, "load", {})
    assert output[0]["markup"] == "pango"
    assert output[1]["markup"] == "pango"


def test_apply_module_options_color_does_not_override_existing():
    output = [{"full_text": "a", "color": "#already"}, {"full_text": "b"}]
    apply_module_options(output, {"color": "#abcdef"}, "load", {})
    assert output[0]["color"] == "#already"
    assert output[1]["color"] == "#abcdef"


def test_apply_module_options_urgent_colors_only_apply_to_urgent_blocks():
    output = [{"full_text": "a", "urgent": True}, {"full_text": "b"}]
    apply_module_options(
        output,
        {"urgent_background": "#f00", "urgent_foreground": "#fff"},
        "load",
        {},
    )
    assert output[0]["background"] == "#f00"
    assert output[0]["color"] == "#fff"
    assert "urgent" not in output[0]
    assert "background" not in output[1]


def test_apply_module_options_allow_urgent_false_strips_flag():
    output = [{"full_text": "a", "urgent": True}]
    apply_module_options(output, {"allow_urgent": False}, "load", {})
    assert "urgent" not in output[0]
    assert "background" not in output[0]


def test_apply_module_options_urgent_border_suppressed_between_multi_blocks():
    output = [{"full_text": "a", "urgent": True}, {"full_text": "b", "urgent": True}]
    apply_module_options(
        output,
        {
            "urgent_border": "#f00",
            "urgent_border_top": 1,
            "urgent_border_right": 1,
            "urgent_border_bottom": 1,
            "urgent_border_left": 1,
        },
        "load",
        {},
    )
    assert output[0]["border_left"] == 1
    assert output[0]["border_right"] == 0
    assert output[1]["border_left"] == 0
    assert output[1]["border_right"] == 1


def test_apply_module_options_block_level_passthrough_last_block_only():
    output = [{"full_text": "a"}, {"full_text": "b"}]
    apply_module_options(
        output,
        {"min_width": 50, "align": "center", "separator": False, "separator_block_width": 5},
        "load",
        {},
    )
    assert "min_width" not in output[0]
    assert output[1]["min_width"] == 50
    assert output[1]["align"] == "center"
    assert output[1]["separator"] is False
    assert output[1]["separator_block_width"] == 5


def test_apply_module_options_min_length_pads_short_text():
    output = [{"full_text": "hi"}]
    apply_module_options(output, {"min_length": 6, "position": "left", "random": 0}, "load", {})
    assert output[0]["full_text"] == "hi    "


def test_apply_module_options_min_length_skips_when_long_enough():
    output = [{"full_text": "already long enough"}]
    apply_module_options(output, {"min_length": 6, "position": "left", "random": 0}, "load", {})
    assert output[0]["full_text"] == "already long enough"


def test_apply_module_options_min_length_position_right():
    output = [{"full_text": "hi"}]
    apply_module_options(output, {"min_length": 6, "position": "right", "random": 0}, "load", {})
    assert output[0]["full_text"] == "    hi"


def test_apply_module_options_min_length_position_center_spans_blocks():
    output = [{"full_text": "a"}, {"full_text": "b"}]
    apply_module_options(output, {"min_length": 5, "position": "center", "random": 0}, "load", {})
    # total length before padding is 2 ("a"+"b"), pad split across first/last block
    assert output[0]["full_text"].endswith("a")
    assert output[1]["full_text"].startswith("b")
    total_padding = len(output[0]["full_text"]) + len(output[1]["full_text"]) - 2
    assert total_padding == 3


def test_dispatch_click_runs_matching_command():
    py3 = Mock()
    clicks_registry = {"load": {"1": "exec foo"}}
    dispatch_click(py3, clicks_registry, {"index": "load", "button": 1})
    py3._run_config_click.assert_called_once_with({"index": "load", "button": 1}, "exec foo")
    py3.prevent_refresh.assert_called_once()


def test_dispatch_click_no_match_does_not_run_command():
    py3 = Mock()
    clicks_registry = {"load": {"1": "exec foo"}}
    dispatch_click(py3, clicks_registry, {"index": "load", "button": 2})
    py3._run_config_click.assert_not_called()
    py3.prevent_refresh.assert_called_once()
