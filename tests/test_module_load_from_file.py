"""Loading modules from files must not clobber modules that are already imported."""

import sys
import time as stdlib_time

from py3status.module import Module

TIME_PY = "from datetime import datetime\n\nclass Py3status:\n    marker = '{}'\n"


def write_time_py(directory, marker="user"):
    """A user module named time.py, like the stdlib time module."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "time.py"
    path.write_text(TIME_PY.format(marker))
    return path


def test_load_from_file_named_like_a_stdlib_module_leaves_it_alone(tmp_path):
    # time.py's stem is "time": it used to be exec'd inside the stdlib time module
    instance = Module.load_from_file(write_time_py(tmp_path))

    assert instance is not None
    assert type(instance).__module__ != "time"
    assert sys.modules["time"] is stdlib_time
    assert not hasattr(stdlib_time, "Py3status")
    assert not hasattr(stdlib_time, "datetime")


def test_load_from_file_keeps_the_plain_name_for_ordinary_modules(tmp_path):
    # only a name that clashes with a different, already-imported module is
    # renamed; everything else (including a reload) keeps loading as before
    path = tmp_path / "some_unique_user_module.py"
    path.write_text("class Py3status:\n    pass\n")

    first = Module.load_from_file(path)
    second = Module.load_from_file(path)

    assert type(first).__module__ == type(second).__module__ == "some_unique_user_module"
    assert sys.modules["some_unique_user_module"].__file__ == path.as_posix()


def test_load_from_file_named_like_a_stdlib_module_gets_a_prefix(tmp_path):
    instance = Module.load_from_file(write_time_py(tmp_path))

    assert type(instance).__module__ == "py3status_time"


def test_load_from_file_reloading_the_same_file_keeps_its_name(tmp_path):
    path = write_time_py(tmp_path)

    first = Module.load_from_file(path)
    second = Module.load_from_file(path)

    assert type(first).__module__ == type(second).__module__ == "py3status_time"


def test_load_from_file_a_later_file_of_the_same_name_replaces_the_earlier_one(tmp_path):
    # eg a time.py on a later include path in place of an earlier one
    earlier = write_time_py(tmp_path / "earlier", marker="earlier")
    later = write_time_py(tmp_path / "later", marker="later")

    Module.load_from_file(earlier)
    instance = Module.load_from_file(later)

    assert instance.marker == "later"
    assert sys.modules["py3status_time"].__file__ == later.as_posix()
    assert sys.modules["time"] is stdlib_time  # never touched


def test_load_from_file_never_replaces_a_module_it_did_not_load(tmp_path):
    other = tmp_path / "json.py"  # named like the stdlib json, which someone else imported
    other.write_text("class Py3status:\n    pass\n")
    import json

    Module.load_from_file(other)

    assert sys.modules["json"] is json
    assert sys.modules["py3status_json"].__file__ == other.as_posix()


def test_load_from_file_marks_the_modules_it_loads(tmp_path):
    path = tmp_path / "marked_by_the_loader.py"
    path.write_text("class Py3status:\n    pass\n")

    Module.load_from_file(path)

    assert getattr(sys.modules["marked_by_the_loader"], "__py3status_file__") is True
    assert not hasattr(stdlib_time, "__py3status_file__")


def test_load_from_file_only_replaces_what_is_really_marked(tmp_path):
    # the answer comes from the module in sys.modules, not from a record of what
    # was loaded: a foreign module that took over the name is left alone
    import types

    path = tmp_path / "taken_over_later.py"
    path.write_text("class Py3status:\n    pass\n")
    Module.load_from_file(path)
    foreign = types.ModuleType("taken_over_later")
    sys.modules["taken_over_later"] = foreign
    try:
        Module.load_from_file(path)

        assert sys.modules["taken_over_later"] is foreign
        assert sys.modules["py3status_taken_over_later"].__file__ == path.as_posix()
    finally:
        sys.modules.pop("taken_over_later", None)
        sys.modules.pop("py3status_taken_over_later", None)
