import random
from types import SimpleNamespace

import pytest

from py3status import core
from py3status.py3 import Py3


class Module:
    def __init__(self, name):
        self.module_full_name = name


@pytest.fixture
def clock(monkeypatch):
    clock = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(core, "time", SimpleNamespace(monotonic=lambda: clock.now))
    return clock


@pytest.fixture
def wrapper(monkeypatch, clock):
    wrapper = core.Py3statusWrapper(SimpleNamespace())
    wrapper.ran = []

    def runner(module, py3_wrapper, module_name):
        # runs finish at once
        wrapper.ran.append(module)
        py3_wrapper.timeout_finished.append(module_name)

    monkeypatch.setattr(core, "Runner", runner)
    return wrapper


def process(wrapper, *adds):
    wrapper.ran.clear()
    wrapper.timeout_add_queue.extend(adds)
    wrapper.timeout_queue_process()
    return wrapper.ran


def test_timeout_queue_shared_time_forever(wrapper, clock):
    a, b = Module("a"), Module("b")
    process(wrapper, (a, 1005.0), (b, 1005.0))
    # a leaves for good, b at the same time must still run
    process(wrapper, (a, Py3.CACHE_FOREVER))
    clock.now = 1005.0
    assert process(wrapper) == [b]
    assert wrapper.timeout_due is None


def test_timeout_queue_next_due_removed(wrapper, clock):
    a, b = Module("a"), Module("b")
    process(wrapper, (a, 1001.0), (b, 1005.0))
    assert process(wrapper, (a, 0)) == [a]
    assert wrapper.timeout_due == 1005.0


def test_timeout_queue_moved_back_runs_once(wrapper, clock):
    a = Module("a")
    process(wrapper, (a, 1001.0), (a, 1002.0), (a, 1001.0))
    clock.now = 1002.0
    assert process(wrapper) == [a]
    assert not wrapper.timeout_queue_lookup


def test_timeout_queue_moves_stay_bounded(wrapper, clock):
    a, b = Module("a"), Module("b")
    # b stays on top, so the times a leaves behind are never popped
    process(wrapper, (b, 1001.0))
    for i in range(1000):
        process(wrapper, (a, 2000.0 + i))
    assert len(wrapper.timeout_heap) <= 2 * len(wrapper.timeout_queue) + 17
    assert wrapper.timeout_due == 1001.0


def test_timeout_queue_random(wrapper, clock):
    # modules come due, run and queue again on shared whole seconds, or are
    # moved, run now or go forever; after each pass every module is queued
    # once, timeout_due is the earliest time and the heap stays bounded
    rng = random.Random(4)
    modules = [Module(str(i)) for i in range(12)]
    process(wrapper, *((m, clock.now + rng.randint(1, 5)) for m in modules))
    for _ in range(20000):
        clock.now += rng.choice((0, 0.5, 1))
        adds = [(m, int(clock.now) + rng.randint(1, 5)) for m in wrapper.ran]
        for _ in range(rng.randint(0, 2)):
            later = int(clock.now) + rng.randint(0, 5)
            adds.append((rng.choice(modules), rng.choice((0, Py3.CACHE_FOREVER, later))))
        process(wrapper, *adds)
        queue = wrapper.timeout_queue
        assert wrapper.timeout_due == min(queue, default=None)
        assert wrapper.timeout_due is None or wrapper.timeout_due > clock.now
        queued = [m for modules_at in queue.values() for m in modules_at]
        assert sorted(queued, key=id) == sorted(wrapper.timeout_queue_lookup, key=id)
        assert len(wrapper.timeout_heap) <= 2 * len(queue) + 17
