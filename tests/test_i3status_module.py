from unittest.mock import Mock

import pytest

from py3status.composite import Composite
from py3status.modules import i3status


@pytest.fixture
def make_module(monkeypatch):
    # configure the module without starting an i3status process
    monkeypatch.setattr(i3status, "Thread", Mock())

    def make(modules, xresources=None):
        module = i3status.Py3status()
        module.py3 = Mock()
        module.py3._py3_wrapper.config = {"resources": xresources}
        module.py3._get_color.side_effect = lambda color: color
        module.py3.safe_format.side_effect = lambda fmt, data, force_composite=False: Composite(
            {"full_text": data["output"]["full_text"]}
        )
        module._write_i3status_config = Mock()
        module.tmpfile = Mock()
        module.modules = modules
        module.post_config_hook()
        return module

    return make


def test_options_and_clicks_are_taken_out_of_the_i3status_config(make_module):
    module = make_module(
        [
            {
                "name": "load",
                "background": "#111",
                "color": "#222",
                "on_click 1": "exec true",
                "format": "%1min",
            }
        ]
    )
    assert module.modules[0] == {
        "name": "load",
        "format": "%1min",
        "format_module": "{output}",
        "interval": None,
    }
    assert module.entries[0]["clicks"] == {"1": "exec true"}


def test_resources_resolve_into_the_entry(make_module):
    def make(modules):
        return make_module(modules, xresources={"*.color1": "#abc"})

    module = make(
        [
            {
                "name": "load",
                "resources": [("background", "*.color1", "#000"), ("format", "*.nope", "%5min")],
            }
        ]
    )
    assert module.modules[0]["format"] == "%5min"
    assert "resources" not in module.modules[0]
    assert module.entries[0]["options"].gaps["background"] == "#abc"


def test_invalid_click_button(make_module):
    with pytest.raises(Exception, match="button not in range"):
        make_module([{"name": "load", "on_click 20": "exec true"}])


def test_render_applies_options_and_indexes_blocks_for_clicks(make_module):
    module = make_module(
        [
            {"name": "load", "background": "#111", "on_click 1": "exec true"},
            {"name": "disk /"},
        ]
    )
    module.output = [
        {"name": "load", "full_text": "1.0"},
        {"name": "disk", "full_text": "40%"},
    ]
    first, second = module._format_modules()
    assert first[0]["background"] == "#111"
    assert first[0]["index"] == "i3status_0"
    assert second[0]["index"] == "i3status_1"
    assert "background" not in second[0]

    module.on_click({"index": "i3status_0", "button": 1})
    module.py3._run_config_click.assert_called_once()
    assert module.py3._run_config_click.call_args[0][1] == "exec true"
    module.py3._run_config_click.reset_mock()
    module.on_click({"index": "i3status_1", "button": 1})
    module.on_click({"index": "i3status_0", "button": 3})
    module.py3._run_config_click.assert_not_called()
