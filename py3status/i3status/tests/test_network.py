"""Tests for shared network-interface helpers (py3status/i3status/network.py)."""

import py3status.i3status.network as network_module


def test_get_ipv6_address_and_iface_are_inverses_on_loopback():
    # exercises the real /proc/net/if_inet6 parsing (not mocked) against the
    # always-present loopback interface/address
    assert network_module.get_ipv6_address("lo") == "::1"
    assert network_module.get_ipv6_iface("::1") == "lo"


def test_get_ipv6_iface_returns_none_for_unknown_address():
    assert network_module.get_ipv6_iface("2001:db8::dead:beef") is None


def test_get_outbound_ipv6_address_returns_string_or_none():
    # the real UDP-connect probe, unmocked; IPv6 may or may not be routable here,
    # so only check it doesn't raise and returns the right shape
    result = network_module.get_outbound_ipv6_address()
    assert result is None or isinstance(result, str)


def test_resolve_first_interface_picks_wireless_with_address(monkeypatch):
    monkeypatch.setattr(network_module.os, "listdir", lambda path: ["lo", "eth0", "wlan0"])
    # lo is excluded by name, the other two are real (non-virtual) devices
    monkeypatch.setattr(network_module, "_iface_is_virtual", lambda ifname: False)
    monkeypatch.setattr(
        network_module,
        "_iface_net_type",
        lambda ifname: "wireless" if ifname == "wlan0" else "ethernet",
    )
    monkeypatch.setattr(
        network_module,
        "get_ipv4_address",
        lambda ifname: "192.168.1.5" if ifname == "wlan0" else None,
    )
    monkeypatch.setattr(network_module, "_iter_inet6", lambda: iter([]))

    assert network_module.resolve_first_interface("wireless") == "wlan0"
    # eth0 has no address in this fixture, so no ethernet interface qualifies
    assert network_module.resolve_first_interface("ethernet") is None


def _fake_interfaces(monkeypatch, interfaces):
    """interfaces: {name: (ifindex, ipv4, ipv6)}, all real ethernet devices."""
    monkeypatch.setattr(network_module.os, "listdir", lambda path: list(interfaces))
    monkeypatch.setattr(network_module, "_iface_is_virtual", lambda ifname: False)
    monkeypatch.setattr(network_module, "_iface_net_type", lambda ifname: "ethernet")
    monkeypatch.setattr(network_module, "_iface_index", lambda ifname: interfaces[ifname][0])
    monkeypatch.setattr(network_module, "get_ipv4_address", lambda ifname: interfaces[ifname][1])
    # the dump lists addresses in ifindex order, as the kernel does
    by_index = sorted(interfaces, key=lambda ifname: interfaces[ifname][0])
    monkeypatch.setattr(
        network_module,
        "_iter_inet6",
        lambda: iter([(interfaces[n][2], n) for n in by_index if interfaces[n][2]]),
    )


def test_resolve_first_interface_orders_by_ifindex_not_name(monkeypatch):
    _fake_interfaces(
        monkeypatch,
        {"enp3s0": (2, "10.0.0.3", None), "eno1": (3, "10.0.0.1", None)},
    )

    assert network_module.resolve_first_interface("ethernet") == "enp3s0"


def test_resolve_first_interface_prefers_ipv4_over_earlier_ipv6_only(monkeypatch):
    # getifaddrs() lists every IPv4 address before any IPv6 one
    _fake_interfaces(
        monkeypatch,
        {"eth0": (2, None, "fd00::2"), "eth1": (3, "10.0.0.3", None)},
    )

    assert network_module.resolve_first_interface("ethernet") == "eth1"


def test_resolve_first_interface_skips_names_starting_with_lo(monkeypatch):
    _fake_interfaces(
        monkeypatch,
        {"lo": (1, "127.0.0.1", None), "Lo1": (2, "10.1.1.1", None), "eth0": (3, "10.0.0.3", None)},
    )

    assert network_module.resolve_first_interface("ethernet") == "eth0"


def test_resolve_configured_interface_tracks_first_case_insensitively(monkeypatch):
    monkeypatch.setattr(network_module, "resolve_first_interface", lambda net_type: "wlan7")

    assert network_module.resolve_configured_interface("_first_", "wireless") == "wlan7"
    assert network_module.resolve_configured_interface("_FIRST_", "wireless") == "wlan7"


def test_resolve_configured_interface_passes_through_a_real_name(monkeypatch):
    def unexpected_call(net_type):
        raise AssertionError("resolve_first_interface should not be called")

    monkeypatch.setattr(network_module, "resolve_first_interface", unexpected_call)

    assert network_module.resolve_configured_interface("eth0", "ethernet") == "eth0"


def test_resolve_configured_interface_first_falls_back_to_literal_when_nothing_found(monkeypatch):
    # matches i3status falling back to the literal "_first_", which then
    # matches nothing further downstream
    monkeypatch.setattr(network_module, "resolve_first_interface", lambda net_type: None)

    assert network_module.resolve_configured_interface("_first_", "wireless") == "_first_"


def test_iface_net_type_unreadable_uevent_is_other(monkeypatch, tmp_path):
    # no uevent at all is "other", but a uevent without DEVTYPE is ethernet
    import builtins

    real_open = builtins.open
    files = {"/sys/class/net/gone/uevent": None, "/sys/class/net/plain/uevent": "INTERFACE=plain\n"}

    def fake_open(path, *args, **kwargs):
        if path in files:
            if files[path] is None:
                raise FileNotFoundError(path)
            f = tmp_path / "uevent"
            f.write_text(files[path])
            return real_open(f, *args, **kwargs)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", fake_open)

    assert network_module._iface_net_type("gone") == "other"
    assert network_module._iface_net_type("plain") == "ethernet"


def test_netlink_lists_loopback_ipv6_address():
    # the real netlink dump (getifaddrs() order), not mocked
    try:
        found = network_module._netlink_inet6()
    except OSError:
        return  # no netlink in this environment: the /proc fallback is used
    assert ("::1", "lo") in found


def test_iter_inet6_falls_back_to_proc_when_netlink_fails(monkeypatch):
    def broken():
        raise OSError("no netlink here")

    monkeypatch.setattr(network_module, "_netlink_inet6", broken)

    assert ("::1", "lo") in list(network_module._iter_inet6())


def test_resolve_first_interface_ipv6_pass_takes_one_address_dump(monkeypatch):
    # every IPv6-only candidate is checked against a single dump, not one
    # netlink dump per interface
    _fake_interfaces(
        monkeypatch,
        {name: (index, None, f"fd00::{index}") for index, name in enumerate(["a", "b", "c"], 2)},
    )
    dumps = []
    iter_inet6 = network_module._iter_inet6
    monkeypatch.setattr(network_module, "_iter_inet6", lambda: dumps.append(1) or iter_inet6())
    monkeypatch.setattr(network_module, "_iface_net_type", lambda ifname: "wireless")

    assert network_module.resolve_first_interface("ethernet") is None
    assert len(dumps) == 1


def test_resolve_first_interface_ipv6_only_follows_the_dump_order(monkeypatch):
    _fake_interfaces(
        monkeypatch,
        {"eth0": (2, None, None), "eth1": (3, None, "fd00::3"), "eth2": (4, None, "fd00::4")},
    )

    assert network_module.resolve_first_interface("ethernet") == "eth1"
