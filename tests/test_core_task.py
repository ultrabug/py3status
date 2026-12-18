import pytest

from py3status.core import Task


def test_task_run_is_abstract():
    with pytest.raises(NotImplementedError):
        Task().run()
