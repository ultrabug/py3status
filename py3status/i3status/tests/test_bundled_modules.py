"""The bundled i3status modules are discovered by name and load like any py3status module."""

import argparse
import importlib
from pathlib import Path

import pytest

import py3status
from py3status.core import Py3statusWrapper
from py3status.module import Module
from py3status.module_test import MockPy3statusWrapper

MODULES_PATH = Path(py3status.__file__).resolve().parent / "i3status" / "modules"
MODULE_NAMES = sorted(
    p.stem for p in MODULES_PATH.iterdir() if p.suffix == ".py" and p.stem != "__init__"
)


def test_i3status_modules_are_discovered_by_name_from_their_own_folder():
    modules = Py3statusWrapper(argparse.Namespace())._get_i3status_python_modules()

    assert sorted(modules) == MODULE_NAMES
    assert len(MODULE_NAMES) == 16
    for path, _file in modules.values():
        assert path == MODULES_PATH


@pytest.mark.parametrize("name", MODULE_NAMES)
def test_i3status_module_loads_with_its_single_method(name):
    module_class = importlib.import_module(f"py3status.i3status.modules.{name}").Py3status
    config = {"general": {}, "py3status": {}, ".module_groups": {}, name: {}}

    module = Module(name, {}, MockPy3statusWrapper(config), module_class())

    assert module.method["method"] == name
