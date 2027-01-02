"""Tests for the ipv6 i3status-compatible module."""


def test_ipv6_no_connectivity_matches_real_i3status(make_module):
    # with no global IPv6 route, i3status shows "no IPv6" in color_bad
    import py3status.i3status.modules.ipv6 as ipv6_module

    Ipv6 = ipv6_module.Py3status

    module = make_module(Ipv6)
    module.post_config_hook()

    result = module.ipv6()

    assert result["full_text"] == "no IPv6"
    assert result["color"] == "#FF0000"


def test_ipv6_with_connectivity(make_module, monkeypatch):
    import py3status.i3status.modules.ipv6 as ipv6_module

    Ipv6 = ipv6_module.Py3status

    module = make_module(Ipv6, format_up="%ip")
    monkeypatch.setattr(ipv6_module, "get_outbound_ipv6_address", lambda: "2001:db8::1")
    module.py3.COLOR_GOOD = "#00FF00"
    module.post_config_hook()

    result = module.ipv6()

    assert result["full_text"] == "2001:db8::1"
    assert result["color"] == "#00FF00"


def test_ipv6_iface_only_looked_up_when_used(make_module, monkeypatch):
    import py3status.i3status.modules.ipv6 as ipv6_module

    Ipv6 = ipv6_module.Py3status

    module = make_module(Ipv6, format_up="%ip")
    monkeypatch.setattr(ipv6_module, "get_outbound_ipv6_address", lambda: "2001:db8::1")
    lookups = []
    monkeypatch.setattr(ipv6_module, "get_ipv6_iface", lambda addr: lookups.append(addr) or "eth0")

    module.post_config_hook()
    module.ipv6()
    assert lookups == []

    module.format_up = "%ip on %iface"
    result = module.ipv6()
    assert lookups == ["2001:db8::1"]
    assert result["full_text"] == "2001:db8::1 on eth0"


def test_ipv6_iface_keeps_the_last_one_found(make_module, monkeypatch):
    # get_iface_addr() writes into a static buffer: "(error)" until an
    # interface is found, then the last one found if a lookup comes up empty
    import py3status.i3status.modules.ipv6 as ipv6_module

    found = ["(none)"]
    monkeypatch.setattr(ipv6_module, "get_outbound_ipv6_address", lambda: "2001:db8::1")
    monkeypatch.setattr(ipv6_module, "get_ipv6_iface", lambda addr: found[0])
    module = make_module(ipv6_module.Py3status, format_up="%iface")
    module.post_config_hook()

    found[0] = None
    assert module.ipv6()["full_text"] == "(error)"
    found[0] = "wlan0"
    assert module.ipv6()["full_text"] == "wlan0"
    found[0] = None
    assert module.ipv6()["full_text"] == "wlan0"
