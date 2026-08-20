from py3status.formatter import FormatString
from py3status.module import Module
from py3status.module_test import MockPy3statusWrapper


class TestModule:
    format = "{value}"
    format_device = "{name}"
    unrelated = "text"
    static_variable = 123

    @classmethod
    def setup_class(cls):
        cls.instance_variable = 321

    def post_config_hook(self):
        self.format_device = "{alias}"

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
    assert isinstance(module.format, FormatString)
    assert module.format.setting_name == "format"
    assert isinstance(module.format_device, FormatString)
    assert module.format_device.setting_name == "format_device"
    assert type(module.unrelated) is str


class NoHookModule:
    format = "{value}"

    def instance_method(self):
        raise Exception("I don't want to be called!")


def test_module_load_without_post_config_hook():
    mock = MockPy3statusWrapper(
        {
            "general": {},
            "py3status": {},
            ".module_groups": {},
            "test_module": {},
        }
    )

    module = NoHookModule()
    m = Module("test_module", {}, mock, module)
    m.prepare_module()
    assert isinstance(module.format, FormatString)
    assert module.format.setting_name == "format"
