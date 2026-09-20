"""The per-module boolean `separator` comes from the module or py3status{}, never general{}."""

from py3status.module_test import MockPy3statusWrapper
from py3status.parse_config import process_config


def resolve(tmp_path, text, module="static_string"):
    config_path = tmp_path / "py3status.conf"
    config_path.write_text(text + f'order += "{module}"\n')
    config = process_config(config_path)
    return MockPy3statusWrapper(config).get_config_attribute(module, "separator")


def test_boolean_separator_in_py3status_section_applies_to_modules(tmp_path):
    assert resolve(tmp_path, "py3status {\n    separator = false\n}\n") is False


def test_module_separator_wins_over_py3status_section(tmp_path):
    text = "py3status {\n    separator = false\n}\nstatic_string {\n    separator = true\n}\n"

    assert resolve(tmp_path, text) is True


def test_general_separator_is_not_a_module_option(tmp_path):
    for value in ("false", '" || "'):
        setting = resolve(tmp_path, f"general {{\n    separator = {value}\n}}\n")

        assert hasattr(setting, "none_setting"), value  # unset: modules get no option


def test_other_general_settings_still_reach_modules(tmp_path):
    config_path = tmp_path / "py3status.conf"
    config_path.write_text(
        'general {\n    separator_block_width = 12\n}\norder += "static_string"\n'
    )
    wrapper = MockPy3statusWrapper(process_config(config_path))

    assert wrapper.get_config_attribute("static_string", "separator_block_width") == 12
