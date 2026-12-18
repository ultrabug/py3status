"""Tests for the ethernet i3status-compatible module."""

import os

import pytest


def test_ethernet_prefers_ipv4(make_module, monkeypatch):
    import py3status.i3status.modules.ethernet as ethernet_module

    Ethernet = ethernet_module.Py3status

    monkeypatch.setattr(ethernet_module, "get_ipv4_address", lambda i: "192.168.1.5")
    monkeypatch.setattr(ethernet_module, "get_ipv6_address", lambda i: "fe80::1")

    module = make_module(Ethernet, interface="eth0")
    monkeypatch.setattr(module, "_is_running", lambda i: True)
    monkeypatch.setattr(module, "_get_speed", lambda i: "1 Gbit/s")
    module.py3.COLOR_GOOD = "#00FF00"
    module.post_config_hook()

    result = module.ethernet()

    assert result["full_text"] == "E: 192.168.1.5 (1 Gbit/s)"
    assert result["color"] == "#00FF00"


def test_ethernet_falls_back_to_ipv6(make_module, monkeypatch):
    import py3status.i3status.modules.ethernet as ethernet_module

    Ethernet = ethernet_module.Py3status

    monkeypatch.setattr(ethernet_module, "get_ipv4_address", lambda i: None)
    monkeypatch.setattr(ethernet_module, "get_ipv6_address", lambda i: "fe80::1")

    module = make_module(Ethernet, interface="eth0")
    monkeypatch.setattr(module, "_is_running", lambda i: True)
    monkeypatch.setattr(module, "_get_speed", lambda i: "?")
    module.py3.COLOR_GOOD = "#00FF00"
    module.post_config_hook()

    result = module.ethernet()

    assert result["full_text"] == "E: fe80::1 (?)"
    assert result["color"] == "#00FF00"


def test_ethernet_no_ip_but_running(make_module, monkeypatch):
    import py3status.i3status.modules.ethernet as ethernet_module

    Ethernet = ethernet_module.Py3status

    monkeypatch.setattr(ethernet_module, "get_ipv4_address", lambda i: None)
    monkeypatch.setattr(ethernet_module, "get_ipv6_address", lambda i: None)

    module = make_module(Ethernet, interface="eth0")
    monkeypatch.setattr(module, "_is_running", lambda i: True)
    monkeypatch.setattr(module, "_get_speed", lambda i: "?")
    module.py3.COLOR_DEGRADED = "#FFFF00"
    module.post_config_hook()

    result = module.ethernet()

    assert result["full_text"] == "E: no IP (?)"
    assert result["color"] == "#FFFF00"


def test_ethernet_down(make_module, monkeypatch):
    import py3status.i3status.modules.ethernet as ethernet_module

    Ethernet = ethernet_module.Py3status

    monkeypatch.setattr(ethernet_module, "get_ipv4_address", lambda i: None)
    monkeypatch.setattr(ethernet_module, "get_ipv6_address", lambda i: None)

    module = make_module(Ethernet, interface="eth0")
    monkeypatch.setattr(module, "_is_running", lambda i: False)
    module.post_config_hook()

    result = module.ethernet()

    assert result["full_text"] == "E: down"
    assert result["color"] == "#FF0000"


def test_ethernet_ipv4_via_real_ioctl_on_loopback():
    # the real ioctl path, unmocked, against the always-present loopback interface
    import py3status.i3status.modules.ethernet as ethernet_module

    get_ipv4_address = ethernet_module.get_ipv4_address
    get_ipv6_address = ethernet_module.get_ipv6_address

    assert get_ipv4_address("lo") == "127.0.0.1"
    assert get_ipv6_address("lo") == "::1"


def test_ethernet_get_speed_reads_real_link_speed():
    # the real ETHTOOL_GSET ioctl, unmocked; skipped without a linked interface
    import py3status.i3status.modules.ethernet as ethernet_module

    _get_speed = ethernet_module.Py3status._get_speed

    speed = None
    for ifname in sorted(os.listdir("/sys/class/net")):
        if ifname == "lo":
            continue
        try:
            with open(f"/sys/class/net/{ifname}/carrier") as f:
                has_carrier = f.read().strip() == "1"
        except OSError:
            continue
        if not has_carrier:
            continue
        result = _get_speed(ifname)
        if result != "?":
            speed = result
            break

    if speed is None:
        pytest.skip("no real ethernet link with a nonzero reported speed in this environment")

    assert speed.endswith(("Mbit/s", "Gbit/s"))


def test_ethernet_first_resolves_interface(make_module, monkeypatch):
    import py3status.i3status.modules.ethernet as ethernet_module
    import py3status.i3status.network as network_module

    Ethernet = ethernet_module.Py3status

    monkeypatch.setattr(network_module, "resolve_first_interface", lambda net_type: "eth7")
    module = make_module(Ethernet, interface="_first_")
    module.post_config_hook()

    assert module._resolve_interface() == "eth7"


def test_ethernet_first_is_case_insensitive(make_module, monkeypatch):
    # matches i3status: strcasecmp(title, "_first_"); the
    # special value is recognized regardless of case
    import py3status.i3status.modules.ethernet as ethernet_module
    import py3status.i3status.network as network_module

    Ethernet = ethernet_module.Py3status

    monkeypatch.setattr(network_module, "resolve_first_interface", lambda net_type: "eth7")
    module = make_module(Ethernet, interface="_FIRST_")
    module.post_config_hook()

    assert module._resolve_interface() == "eth7"


def test_ethernet_helpers_handle_none_interface_gracefully():
    # module_test.py --term style invocation with no interface configured
    # must degrade gracefully, not crash
    import py3status.i3status.modules.ethernet as ethernet_module

    get_ipv4_address = ethernet_module.get_ipv4_address
    get_ipv6_address = ethernet_module.get_ipv6_address
    _get_speed = ethernet_module.Py3status._get_speed
    _is_running = ethernet_module.Py3status._is_running

    assert get_ipv4_address(None) is None
    assert get_ipv6_address(None) is None
    assert _is_running(None) is False
    assert _get_speed(None) == "?"


def test_ethernet_default_interface_is_first(make_module, monkeypatch):
    import py3status.i3status.modules.ethernet as ethernet_module
    import py3status.i3status.network as network_module

    Ethernet = ethernet_module.Py3status

    monkeypatch.setattr(network_module, "resolve_first_interface", lambda net_type: "eth9")
    module = make_module(Ethernet)
    module.post_config_hook()

    assert module._resolve_interface() == "eth9"


def test_ethernet_first_is_looked_up_on_every_update(make_module, monkeypatch):
    # i3status re-runs first_eth_interface() each tick, so a NIC that shows up
    # after startup is picked up (and one that goes away is dropped)
    import py3status.i3status.modules.ethernet as ethernet_module
    import py3status.i3status.network as network_module

    found = [None]
    monkeypatch.setattr(network_module, "resolve_first_interface", lambda net_type: found[0])
    monkeypatch.setattr(ethernet_module, "get_ipv4_address", lambda i: "10.0.0.2")
    monkeypatch.setattr(ethernet_module, "get_ipv6_address", lambda i: None)
    module = make_module(ethernet_module.Py3status, format_up="%interface %ip")
    monkeypatch.setattr(module, "_is_running", lambda i: i == "eth3")
    monkeypatch.setattr(module, "_get_speed", lambda i: "?")
    module.post_config_hook()

    assert module.ethernet()["full_text"] == "E: down"

    found[0] = "eth3"
    assert module.ethernet()["full_text"] == "eth3 10.0.0.2"

    found[0] = None
    assert module.ethernet()["full_text"] == "E: down"


def test_ethernet_configured_but_down_interface_is_down(make_module, monkeypatch):
    # not running wins over having an address (get_ip_addr() bails out on the
    # interface's AF_PACKET entry before it reaches the address entries)
    import py3status.i3status.modules.ethernet as ethernet_module

    monkeypatch.setattr(ethernet_module, "get_ipv4_address", lambda i: "10.9.9.9")
    monkeypatch.setattr(ethernet_module, "get_ipv6_address", lambda i: None)
    module = make_module(ethernet_module.Py3status, interface="eth0")
    monkeypatch.setattr(module, "_is_running", lambda i: False)
    module.post_config_hook()

    result = module.ethernet()

    assert result["full_text"] == "E: down"
    assert result["color"] == "#FF0000"


def test_ethernet_unknown_speed_marker_is_zero_mbit(monkeypatch):
    # ecmd.speed == USHRT_MAX is shown as "0 Mbit/s", not "?"
    import fcntl

    import py3status.i3status.modules.ethernet as ethernet_module

    def fake_ioctl(fd, request, arg):
        ecmd = ethernet_module._EthtoolCmd.from_address(int.from_bytes(arg[16:24], "little"))
        ecmd.speed = 0xFFFF
        ecmd.speed_hi = 0xFFFF
        return arg

    monkeypatch.setattr(fcntl, "ioctl", fake_ioctl)

    assert ethernet_module.Py3status._get_speed("eth0") == "0 Mbit/s"


def test_ethernet_ip_and_interface_are_cut_to_19_chars(make_module, monkeypatch):
    # i3status copies %ip and %interface into 20-byte buffers
    import py3status.i3status.modules.ethernet as ethernet_module

    monkeypatch.setattr(ethernet_module, "get_ipv4_address", lambda i: None)
    monkeypatch.setattr(ethernet_module, "get_ipv6_address", lambda i: "2a02:8071:1234:5678::1")
    module = make_module(ethernet_module.Py3status, interface="d2", format_up="[%ip|%interface]")
    monkeypatch.setattr(module, "_is_running", lambda i: True)
    module.post_config_hook()

    assert module.ethernet()["full_text"] == "[2a02:8071:1234:5678|d2]"


def test_ethernet_substituted_values_are_not_substituted_again(make_module, monkeypatch):
    # format_placeholders() is one left-to-right scan: a value containing
    # a later placeholder's name is output as-is
    import py3status.i3status.modules.ethernet as ethernet_module

    monkeypatch.setattr(ethernet_module, "get_ipv4_address", lambda i: "10.0.0.1")
    monkeypatch.setattr(ethernet_module, "get_ipv6_address", lambda i: None)
    module = make_module(ethernet_module.Py3status, interface="eth%speed", format_up="%interface")
    monkeypatch.setattr(module, "_is_running", lambda i: True)
    monkeypatch.setattr(module, "_get_speed", lambda i: "1 Gbit/s")
    module.post_config_hook()

    assert module.ethernet()["full_text"] == "eth%speed"
