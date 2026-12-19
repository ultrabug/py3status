from py3status.module_test import MockPy3statusWrapper
from py3status.module import Module


class TestModule:
    static_variable = 123

    @classmethod
    def setup_class(cls):
        cls.instance_variable = 321

    def post_config_hook(self):
        pass

    @staticmethod
    def static_method(self):
        raise Exception("I don't want to be called!")

    @property
    def property(self):
        raise Exception("I don't want to be called!")

    def instance_method(self):
        raise Exception("I don't want to be called!")

    def _private_instance_method(self):
        raise Exception("I don't want to be called!")

    def on_click(self, event):
        raise Exception("I don't want to be called!")


def test_module_load():
    mock = MockPy3statusWrapper(
        {
            "general": {},
            "py3status": {},
            ".module_groups": {},
            "test_module": {},
        }
    )

    module = TestModule()
    m = Module("test_module", {}, mock, module)
    m.prepare_module()
    assert m.method["method"] == "instance_method"


class ColorModule:
    color_bad = "firebrick"  # class default
    color_text = "bad"  # not a color name, left alone
    color_hex = "#123456"
    color_short = "#abc"
    color_broken = "#zzz"  # bad hex, dropped

    def post_config_hook(self):
        self.color_min = self.py3.COLOR_MIN or "lightgreen"

    def color_module(self):
        return {"full_text": ""}


def test_module_color_names_are_expanded_once():
    config = {
        "general": {},
        "py3status": {},
        ".module_groups": {},
        "color_module": {"color_good": "ForestGreen"},
    }
    module = Module("color_module", {}, MockPy3statusWrapper(config), ColorModule())
    module.prepare_module()
    m = module.module_class
    assert m.color_bad == "#B22222"  # class default
    assert m.color_good == "#228B22"  # config
    assert m.color_min == "#90EE90"  # set in post_config_hook()
    assert m.color_text == "bad"
    assert m.color_hex == "#123456"
    assert m.color_short == "#AABBCC"
    assert m.color_broken is None
