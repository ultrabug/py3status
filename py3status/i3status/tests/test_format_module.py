"""format_module wraps every i3status module's output without touching its color."""

import importlib
from pathlib import Path

import pytest

from py3status.constants import GENERAL_DEFAULTS
from py3status.i3status.helpers import format_module_output
from py3status.module import Module
from py3status.module_test import MockPy3statusWrapper

MODULES_DIR = Path(__file__).resolve().parent.parent / "modules"
MODULE_NAMES = sorted(p.stem for p in MODULES_DIR.glob("*.py") if p.stem != "__init__")


def run_path_exists(path, **options):
    from py3status.i3status.modules.path_exists import Py3status as PathExists

    config = {
        "general": dict(GENERAL_DEFAULTS),
        "py3status": {},
        ".module_groups": {},
        "path_exists T": {"title": "T", "path": path, **options},
    }
    module = Module("path_exists T", {}, MockPy3statusWrapper(config), PathExists())
    module.prepare_module()
    module.run()
    return module.get_latest()


def test_default_format_module_leaves_the_output_alone(tmp_path):
    (item,) = run_path_exists(str(tmp_path))

    assert item["full_text"] == "T: yes"
    assert item["color"] == "#00FF00"


def test_format_module_adds_text_around_the_output(tmp_path):
    items = run_path_exists(str(tmp_path), format_module="<< {output} >>")

    assert "".join(item["full_text"] for item in items) == "<< T: yes >>"


def test_format_module_keeps_the_modules_own_color_on_the_output(tmp_path):
    # good and bad come from the module; format_module's own color is only for its text
    good = run_path_exists(str(tmp_path), format_module=r"\?color=orange PRE {output}")
    bad = run_path_exists(str(tmp_path / "missing"), format_module=r"\?color=orange PRE {output}")

    assert [(i["full_text"], i["color"]) for i in good] == [
        ("PRE ", "#FFA500"),
        ("T: yes", "#00FF00"),
    ]
    assert [(i["full_text"], i["color"]) for i in bad] == [
        ("PRE ", "#FFA500"),
        ("T: no", "#FF0000"),
    ]


def test_an_output_without_a_color_takes_format_modules_color(monkeypatch):
    from py3status.i3status.modules.load import Py3status as Load

    # below load's threshold whatever the real machine load is right now
    monkeypatch.setattr("os.getloadavg", lambda: (0.1, 0.1, 0.1))

    config = {
        "general": dict(GENERAL_DEFAULTS),
        "py3status": {},
        ".module_groups": {},
        "load": {"format_module": r"\?color=orange {output}"},
    }
    module = Module("load", {}, MockPy3statusWrapper(config), Load())
    module.prepare_module()
    module.run()

    (item,) = module.get_latest()
    # load is below its threshold so it has no color of its own to keep
    assert item["color"] == "#FFA500"


class _FakePy3:
    def composite_create(self, item):
        return ("composite", item)

    def safe_format(self, format_module, output, force_composite=False):
        assert force_composite
        return (format_module, output["output"])


def _decorated(format_module, response):
    class Fake:
        py3 = _FakePy3()

        @format_module_output
        def method(self):
            return response

    fake = Fake()
    fake.format_module = format_module
    return fake.method()


def test_default_format_module_returns_the_response_itself():
    response = {"cached_until": 5, "full_text": "x"}

    assert _decorated("{output}", response) is response


def test_format_module_keeps_cached_until_and_drops_the_rest_from_the_top_level():
    response = {"cached_until": 7, "full_text": "x", "color": "#123456"}

    formatted = _decorated("[{output}]", response)

    assert formatted["cached_until"] == 7
    assert formatted["composite"] == (
        "[{output}]",
        ("composite", {"full_text": "x", "color": "#123456"}),
    )
    assert "full_text" not in formatted and "color" not in formatted


@pytest.mark.parametrize("name", MODULE_NAMES)
def test_every_i3status_module_supports_format_module(name):
    py3status_class = importlib.import_module(f"py3status.i3status.modules.{name}").Py3status

    assert py3status_class.format_module == "{output}"
    # the main method is wrapped, and py3status still sees a plain (self) method
    method = getattr(py3status_class, name)
    assert hasattr(method, "__wrapped__")
    assert method.__code__.co_varnames[: method.__code__.co_argcount] == ("self",)
