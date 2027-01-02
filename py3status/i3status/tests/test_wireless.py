"""Tests for the wireless i3status-compatible module."""

import pytest


def test_wireless_nla_pack_parse_roundtrip():
    import py3status.i3status.modules.wireless as wireless_module

    _nla_pack = wireless_module.Py3status._nla_pack
    _nla_parse = wireless_module.Py3status._nla_parse

    packed = _nla_pack(1, b"hello") + _nla_pack(2, struct_pack_u32(42))
    attrs = _nla_parse(packed)

    assert attrs[1] == b"hello"
    assert attrs[2] == struct_pack_u32(42)


def struct_pack_u32(value):
    import struct

    return struct.pack("=I", value)


def test_wireless_find_ssid():
    import py3status.i3status.modules.wireless as wireless_module

    _find_ssid = wireless_module.Py3status._find_ssid

    # IE: eid=0 (SSID), len=8, "TestWifi"
    ies = bytes([0, 8]) + b"TestWifi" + bytes([1, 2, 0xFF, 0xFF])
    assert _find_ssid(ies) == b"TestWifi"


def test_wireless_find_ssid_skips_other_elements_first():
    import py3status.i3status.modules.wireless as wireless_module

    _find_ssid = wireless_module.Py3status._find_ssid

    # IE: eid=1 (not SSID), len=2, then eid=0 (SSID), len=4, "Home"
    ies = bytes([1, 2, 0xAA, 0xBB]) + bytes([0, 4]) + b"Home"
    assert _find_ssid(ies) == b"Home"


def test_wireless_xbm_to_percent_clamps_to_range():
    import py3status.i3status.modules.wireless as wireless_module

    _xbm_to_percent = wireless_module.Py3status._xbm_to_percent

    # -6500 mbm / 100 = -65 dBm; 100 - 70*((-20)-(-65))/((-20)-(-90)) = 55
    assert _xbm_to_percent(-6500, 100) == 55
    # very strong signal clamps to SIGNAL_MAX_DBM (-20) -> 100%
    assert _xbm_to_percent(-1000, 100) == 100
    # very weak signal clamps to NOISE_FLOOR_DBM (-90); the formula bottoms
    # out at 30%, not 0%, by design (inherited from NetworkManager)
    assert _xbm_to_percent(-20000, 100) == 30


def test_wireless_print_bitrate_scales_to_gigabit():
    import py3status.i3status.modules.wireless as wireless_module

    _print_bitrate = wireless_module.Py3status._print_bitrate

    assert _print_bitrate(1225000000, "%g %cb/s") == "1.225 Gb/s"


def test_wireless_print_bitrate_scales_to_megabit():
    import py3status.i3status.modules.wireless as wireless_module

    _print_bitrate = wireless_module.Py3status._print_bitrate

    assert _print_bitrate(54000000, "%g %cb/s") == "54 Mb/s"


@pytest.mark.parametrize(
    ("bitrate", "format_bitrate", "expected"),
    [
        # format_bitrate goes to snprintf() with (double, char): any float
        # conversion works, not just %g (real i3status: "1.3 Gb/s")
        (1300000000, "%.1f %cb/s", "1.3 Gb/s"),
        (866700000, "%6.2f%c", "866.70M"),
        (54000000, "%e %cbit", "5.400000e+01 Mbit"),
        # an unused trailing argument is fine in C
        (54000000, "%g", "54"),
        (54000000, "%%%g", "%54"),
        (0, "%g %cb/s", "0 kb/s"),
        # truncated to the 60-byte buffer, like snprintf(STRING_SIZE)
        (0, "x" * 70, "x" * 59),
    ],
)
def test_wireless_print_bitrate_is_printf(bitrate, format_bitrate, expected):
    _print_bitrate = wireless_module_class()._print_bitrate

    assert _print_bitrate(bitrate, format_bitrate) == expected


def test_wireless_down_when_no_ip(make_module, monkeypatch):
    import py3status.i3status.modules.wireless as wireless_module

    Wireless = wireless_module.Py3status

    monkeypatch.setattr(wireless_module, "get_ipv4_address", lambda i: None)
    monkeypatch.setattr(wireless_module, "get_ipv6_address", lambda i: None)
    module = make_module(Wireless, interface="wlan0")
    monkeypatch.setattr(module, "_is_running", lambda i: False)
    module.post_config_hook()

    result = module.wireless()

    assert result["full_text"] == "W: down"
    assert result["color"] == "#FF0000"


def test_wireless_up_with_full_info(make_module, monkeypatch):
    import py3status.i3status.modules.wireless as wireless_module

    Wireless = wireless_module.Py3status

    monkeypatch.setattr(wireless_module, "get_ipv4_address", lambda i: "192.168.1.5")
    monkeypatch.setattr(wireless_module, "get_ipv6_address", lambda i: None)
    module = make_module(Wireless, interface="wlan0")
    monkeypatch.setattr(module, "_is_running", lambda i: True)
    monkeypatch.setattr(
        module,
        "_get_wireless_info",
        lambda i: {
            "quality": 66,
            "signal": -65,
            "essid": "Frederick 5G",
            "frequency": 5.18e9,
            "bitrate": 1225000000,
        },
    )
    module.py3.COLOR_GOOD = "#00FF00"
    module.post_config_hook()

    result = module.wireless()

    assert result["full_text"] == "W: ( 66% at Frederick 5G, 1.225 Gb/s) 192.168.1.5"
    assert result["color"] == "#00FF00"


def test_wireless_up_but_not_associated_uses_format_up_with_unknowns(make_module, monkeypatch):
    # no associated BSS still counts as success in get_wireless_info(): format_up
    # with "?" fields and a 0 bitrate, since wireless_info_t is memset to 0
    import py3status.i3status.modules.wireless as wireless_module

    Wireless = wireless_module.Py3status

    monkeypatch.setattr(wireless_module, "get_ipv4_address", lambda i: "192.168.1.5")
    monkeypatch.setattr(wireless_module, "get_ipv6_address", lambda i: None)
    module = make_module(Wireless, interface="wlan0")
    monkeypatch.setattr(module, "_is_running", lambda i: True)
    monkeypatch.setattr(module, "_get_wireless_info", lambda i: {})
    module.py3.COLOR_GOOD = "#00FF00"
    module.post_config_hook()

    result = module.wireless()

    assert result["full_text"] == "W: (? at ?, 0 kb/s) 192.168.1.5"
    assert result["color"] == "#00FF00"


def test_wireless_netlink_setup_failure_uses_format_down(make_module, monkeypatch):
    # eg no nl80211 support at all: i3status's get_wireless_info() returns
    # 0 (failure) only for a socket/family-resolution/ifindex failure
    import py3status.i3status.modules.wireless as wireless_module

    Wireless = wireless_module.Py3status

    monkeypatch.setattr(wireless_module, "get_ipv4_address", lambda i: "192.168.1.5")
    monkeypatch.setattr(wireless_module, "get_ipv6_address", lambda i: None)
    module = make_module(Wireless, interface="wlan0")
    monkeypatch.setattr(module, "_is_running", lambda i: True)
    monkeypatch.setattr(module, "_get_wireless_info", lambda i: None)
    module.post_config_hook()

    result = module.wireless()

    assert result["full_text"] == "W: down"
    assert result["color"] == "#FF0000"


def test_wireless_netlink_failure_still_expands_format_down(make_module, monkeypatch):
    # format_down is raw only when the interface has no address; a get_wireless_info()
    # failure renders it like format_up ("?" fields, the IP, a 0 bitrate)
    import py3status.i3status.modules.wireless as wireless_module

    monkeypatch.setattr(wireless_module, "get_ipv4_address", lambda i: "192.168.1.5")
    monkeypatch.setattr(wireless_module, "get_ipv6_address", lambda i: None)
    module = make_module(
        wireless_module.Py3status,
        interface="wlan0",
        format_down="DOWN %quality|%signal|%essid|%frequency|%bitrate|%ip",
    )
    monkeypatch.setattr(module, "_is_running", lambda i: True)
    monkeypatch.setattr(module, "_get_wireless_info", lambda i: None)
    module.post_config_hook()

    result = module.wireless()

    assert result["full_text"] == "DOWN ?|?|?|?|0 kb/s|192.168.1.5"
    assert result["color"] == "#FF0000"


def test_wireless_not_running_prints_format_down_raw(make_module, monkeypatch):
    # real i3status, interface with no address at all:
    # "DOWN %quality|%essid|%bitrate|%ip", placeholders untouched
    import py3status.i3status.modules.wireless as wireless_module

    module = make_module(
        wireless_module.Py3status, interface="wlan0", format_down="DOWN %quality|%bitrate|%ip"
    )
    monkeypatch.setattr(module, "_is_running", lambda i: False)
    module.post_config_hook()

    assert module.wireless()["full_text"] == "DOWN %quality|%bitrate|%ip"


def _nlmsg(msg_type, payload):
    import struct

    return struct.pack("=IHHII", 16 + len(payload), msg_type, 0, 0, 0) + payload


class _FakeNetlinkSocket:
    def __init__(self, *chunks):
        self._chunks = list(chunks)

    def recv(self, size):
        return self._chunks.pop(0)


def test_wireless_recv_dump_raises_on_netlink_error():
    # libnl's nl_send_sync() fails on an NLMSG_ERROR carrying an errno,
    # which get_wireless_info() turns into "down"; it isn't end-of-dump
    import errno
    import struct

    import py3status.i3status.modules.wireless as wireless_module

    error = _nlmsg(wireless_module.NLMSG_ERROR, struct.pack("=i", -errno.EOPNOTSUPP) + b"\0" * 16)
    sock = _FakeNetlinkSocket(error)

    with pytest.raises(OSError) as exc:
        list(wireless_module.Py3status._recv_dump(sock))
    assert exc.value.errno == errno.EOPNOTSUPP


def test_wireless_recv_dump_ack_and_done_end_the_dump():
    import struct

    import py3status.i3status.modules.wireless as wireless_module

    message = _nlmsg(0x1C, b"\x01\x01\x00\x00payload!")
    ack = _nlmsg(wireless_module.NLMSG_ERROR, struct.pack("=i", 0) + b"\0" * 16)
    done = _nlmsg(wireless_module.NLMSG_DONE, struct.pack("=i", 0))

    assert list(wireless_module.Py3status._recv_dump(_FakeNetlinkSocket(message + done))) == [
        b"\x01\x01\x00\x00payload!"
    ]
    assert list(wireless_module.Py3status._recv_dump(_FakeNetlinkSocket(ack))) == []


def _fake_nl80211(monkeypatch, module, scan, station=None, fail_station=False, requests=None):
    """Run _get_wireless_info() against canned GET_SCAN/GET_STATION dumps."""
    import socket as socket_module

    import py3status.i3status.modules.wireless as wireless_module

    class _Socket:
        def bind(self, address):
            pass

        def close(self):
            pass

    dumps = [scan, station or []]

    def recv_dump(sock):
        if len(dumps) == 1 and fail_station:
            raise OSError(95, "Operation not supported")
        yield from dumps.pop(0)

    monkeypatch.setattr(wireless_module.socket, "socket", lambda *a: _Socket())
    monkeypatch.setattr(socket_module, "if_nametoindex", lambda name: 3)
    monkeypatch.setattr(module, "_resolve_nl80211_family", lambda sock: 123)
    monkeypatch.setattr(
        module, "_genl_request", lambda *a: requests.append(a) if requests is not None else None
    )
    monkeypatch.setattr(module, "_recv_dump", recv_dump)
    return module._get_wireless_info("wlan0")


def _genl(*attrs):
    # a genl message payload: genlmsghdr, then the attributes
    return b"\0" * 4 + b"".join(attrs)


def _associated_bss(mbm):
    import struct

    m = wireless_module_class()
    return _genl(
        m._nla_pack(
            wireless_module().NL80211_ATTR_BSS,
            m._nla_pack(wireless_module().NL80211_BSS_BSSID, b"\xaa" * 6)
            + m._nla_pack(
                wireless_module().NL80211_BSS_STATUS,
                struct.pack("=I", wireless_module().NL80211_BSS_STATUS_ASSOCIATED),
            )
            + m._nla_pack(wireless_module().NL80211_BSS_SIGNAL_MBM, struct.pack("=i", mbm)),
        )
    )


def _station(signal_dbm, bitrate_100kbit=None):
    import struct

    m = wireless_module_class()
    rate = b""
    if bitrate_100kbit is not None:
        rate = m._nla_pack(
            wireless_module().NL80211_RATE_INFO_BITRATE, struct.pack("=H", bitrate_100kbit)
        )
    return _genl(
        m._nla_pack(
            wireless_module().NL80211_ATTR_STA_INFO,
            m._nla_pack(wireless_module().NL80211_STA_INFO_RX_BITRATE, rate)
            + m._nla_pack(wireless_module().NL80211_STA_INFO_SIGNAL, struct.pack("=b", signal_dbm)),
        )
    )


def wireless_module():
    import py3status.i3status.modules.wireless as wireless_module

    return wireless_module


def test_wireless_station_signal_replaces_the_scans(make_module, monkeypatch):
    module = make_module(wireless_module_class(), interface="wlan0")

    info = _fake_nl80211(monkeypatch, module, [_associated_bss(-7000)], [_station(-50, 8667)])

    assert info["signal"] == -50
    assert info["bitrate"] == 866700000


def test_wireless_station_without_bitrate_keeps_the_scans_signal(make_module, monkeypatch):
    # gwi_sta_cb() returns NL_SKIP when RATE_INFO_BITRATE is missing,
    # before it ever reads STA_INFO_SIGNAL
    module = make_module(wireless_module_class(), interface="wlan0")

    info = _fake_nl80211(monkeypatch, module, [_associated_bss(-7000)], [_station(-50)])

    assert info["signal"] == -70
    assert "bitrate" not in info


def test_wireless_failed_request_is_down_not_partial(make_module, monkeypatch):
    # i3status's `goto error1` discards whatever the scan collected
    module = make_module(wireless_module_class(), interface="wlan0")

    info = _fake_nl80211(monkeypatch, module, [_associated_bss(-7000)], fail_station=True)

    assert info is None


def test_wireless_get_wireless_info_none_when_interface_vanishes(make_module, monkeypatch):
    # like i3status's if_nametoindex() == 0 check, an unresolvable interface is a
    # failure (None), not a scan that found nothing ({})
    import socket as socket_module

    import py3status.i3status.modules.wireless as wireless_module

    Wireless = wireless_module.Py3status
    module = make_module(Wireless, interface="wlan0")
    module.post_config_hook()

    monkeypatch.setattr(module, "_resolve_nl80211_family", lambda sock: 123)

    def raise_if_nametoindex(name):
        raise OSError("No such device")

    monkeypatch.setattr(socket_module, "if_nametoindex", raise_if_nametoindex)

    assert module._get_wireless_info("wlan0") is None


def test_wireless_first_resolves_interface(make_module, monkeypatch):
    import py3status.i3status.modules.wireless as wireless_module
    import py3status.i3status.network as network_module

    Wireless = wireless_module.Py3status

    monkeypatch.setattr(network_module, "resolve_first_interface", lambda net_type: "wlan7")
    module = make_module(Wireless, interface="_first_")
    module.post_config_hook()

    assert module._resolve_interface() == "wlan7"


def test_wireless_first_is_case_insensitive(make_module, monkeypatch):
    # matches i3status: strcasecmp(title, "_first_"); the
    # special value is recognized regardless of case
    import py3status.i3status.modules.wireless as wireless_module
    import py3status.i3status.network as network_module

    Wireless = wireless_module.Py3status

    monkeypatch.setattr(network_module, "resolve_first_interface", lambda net_type: "wlan7")
    module = make_module(Wireless, interface="_FIRST_")
    module.post_config_hook()

    assert module._resolve_interface() == "wlan7"


def test_wireless_handles_no_interface_configured(make_module):
    # interface explicitly set to None (not the "_first_" default) and no
    # wireless interface resolvable at all
    import py3status.i3status.modules.wireless as wireless_module

    Wireless = wireless_module.Py3status

    module = make_module(Wireless, interface=None)
    module.post_config_hook()

    result = module.wireless()

    assert result["full_text"] == "W: down"
    assert result["color"] == "#FF0000"


def test_wireless_default_interface_is_first(make_module, monkeypatch):
    # "_first_" is the class default, so an unconfigured module should
    # auto-resolve to whatever resolve_first_interface() finds
    import py3status.i3status.modules.wireless as wireless_module
    import py3status.i3status.network as network_module

    Wireless = wireless_module.Py3status

    monkeypatch.setattr(network_module, "resolve_first_interface", lambda net_type: "wlan9")
    module = make_module(Wireless)
    module.post_config_hook()

    assert module._resolve_interface() == "wlan9"


def test_wireless_running_without_ip_is_degraded_no_ip(make_module, monkeypatch):
    # associated but no address yet (eg DHCP in flight): i3status keeps the
    # up format with "no IP", degraded when there's no quality reading
    import py3status.i3status.modules.wireless as wireless_module

    monkeypatch.setattr(wireless_module, "get_ipv4_address", lambda i: None)
    monkeypatch.setattr(wireless_module, "get_ipv6_address", lambda i: None)
    module = make_module(wireless_module.Py3status, interface="wlan0", format_up="%essid %ip")
    monkeypatch.setattr(module, "_is_running", lambda i: True)
    monkeypatch.setattr(module, "_get_wireless_info", lambda i: {"essid": "Home"})
    module.py3.COLOR_DEGRADED = "#FFFF00"
    module.post_config_hook()

    result = module.wireless()

    assert result["full_text"] == "Home no IP"
    assert result["color"] == "#FFFF00"


def test_wireless_configured_but_not_running_is_down(make_module, monkeypatch):
    import py3status.i3status.modules.wireless as wireless_module

    monkeypatch.setattr(wireless_module, "get_ipv4_address", lambda i: "192.168.1.5")
    monkeypatch.setattr(wireless_module, "get_ipv6_address", lambda i: None)
    module = make_module(wireless_module.Py3status, interface="wlan0")
    monkeypatch.setattr(module, "_is_running", lambda i: False)
    module.post_config_hook()

    assert module.wireless()["full_text"] == "W: down"


def test_wireless_first_is_looked_up_on_every_update(make_module, monkeypatch):
    import py3status.i3status.modules.wireless as wireless_module
    import py3status.i3status.network as network_module

    found = [None]
    monkeypatch.setattr(network_module, "resolve_first_interface", lambda net_type: found[0])
    monkeypatch.setattr(wireless_module, "get_ipv4_address", lambda i: "192.168.1.5")
    monkeypatch.setattr(wireless_module, "get_ipv6_address", lambda i: None)
    module = make_module(wireless_module.Py3status, format_up="%essid")
    monkeypatch.setattr(module, "_is_running", lambda i: i == "wlan0")
    monkeypatch.setattr(module, "_get_wireless_info", lambda i: {"essid": "Home"})
    module.post_config_hook()

    assert module.wireless()["full_text"] == "W: down"
    found[0] = "wlan0"
    assert module.wireless()["full_text"] == "Home"


def test_wireless_signal_is_a_percentage_when_bss_signal_is_unspec(make_module, monkeypatch):
    # NL80211_BSS_SIGNAL_UNSPEC sets signal_level_max, so %signal goes through
    # format_signal with PERCENT_VALUE() instead of printing dBm
    import py3status.i3status.modules.wireless as wireless_module

    monkeypatch.setattr(wireless_module, "get_ipv4_address", lambda i: "192.168.1.5")
    monkeypatch.setattr(wireless_module, "get_ipv6_address", lambda i: None)
    module = make_module(wireless_module.Py3status, interface="wlan0", format_up="%signal")
    monkeypatch.setattr(module, "_is_running", lambda i: True)
    monkeypatch.setattr(
        module, "_get_wireless_info", lambda i: {"signal": 77, "signal_max": 100, "quality": 77}
    )
    module.post_config_hook()

    assert module.wireless()["full_text"] == " 77%"


def test_wireless_xbm_to_percent_matches_c_float_truncation():
    # values taken from compiling nl80211_xbm_to_percent() from i3status
    xbm_to_percent = wireless_module_class()._xbm_to_percent

    assert xbm_to_percent(-56, 1) == 63  # not 64: single precision, truncated
    assert xbm_to_percent(-6950, 100) == 51  # -69 dBm: the division truncates toward zero
    assert xbm_to_percent(-90, 1) == 30
    assert xbm_to_percent(-20, 1) == 100


def wireless_module_class():
    import py3status.i3status.modules.wireless as wireless_module

    return wireless_module.Py3status


def test_wireless_essid_is_escaped_only_with_pango_markup(make_module, monkeypatch):
    import py3status.i3status.modules.wireless as wireless_module

    monkeypatch.setattr(wireless_module, "get_ipv4_address", lambda i: "192.168.1.5")
    monkeypatch.setattr(wireless_module, "get_ipv6_address", lambda i: None)

    def render(markup):
        module = make_module(wireless_module.Py3status, interface="wlan0", format_up="%essid")
        module.py3._get_config_setting = lambda name, default=None: markup
        monkeypatch.setattr(module, "_is_running", lambda i: True)
        monkeypatch.setattr(module, "_get_wireless_info", lambda i: {"essid": "Tom & <Jerry>"})
        module.post_config_hook()
        return module.wireless()["full_text"]

    assert render("pango") == "Tom &amp; &lt;Jerry&gt;"
    assert render("none") == "Tom & <Jerry>"


def _bss(*attrs):
    m = wireless_module_class()
    return _genl(m._nla_pack(wireless_module().NL80211_ATTR_BSS, b"".join(attrs)))


def _bss_attr(attr, data):
    return wireless_module_class()._nla_pack(getattr(wireless_module(), attr), data)


def test_wireless_associated_bss_without_bssid_is_skipped(make_module, monkeypatch):
    # gwi_scan_cb() returns NL_SKIP for it before reading frequency/signal/SSID
    import struct

    module = make_module(wireless_module_class(), interface="wlan0")
    requests = []
    scan = [
        _bss(
            _bss_attr(
                "NL80211_BSS_STATUS",
                struct.pack("=I", wireless_module().NL80211_BSS_STATUS_ASSOCIATED),
            ),
            _bss_attr("NL80211_BSS_FREQUENCY", struct.pack("=I", 5180)),
            _bss_attr("NL80211_BSS_SIGNAL_MBM", struct.pack("=i", -6000)),
        )
    ]

    info = _fake_nl80211(monkeypatch, module, scan, requests=requests)

    assert info == {}
    # and, as in C, the station request still goes out, for the zero MAC
    station_payload = requests[-1][-1]
    assert station_payload.endswith(wireless_module_class()._nla_pack(6, b"\0" * 6))


def test_wireless_every_station_message_is_applied(make_module, monkeypatch):
    # gwi_sta_cb() runs for each message in the dump; the last one wins
    module = make_module(wireless_module_class(), interface="wlan0")

    info = _fake_nl80211(
        monkeypatch,
        module,
        [_associated_bss(-7000)],
        [_station(-50, 8667), _station(-60, 540)],
    )

    assert info["signal"] == -60
    assert info["bitrate"] == 54000000


def test_wireless_find_ssid_rejects_a_truncated_element():
    find_ssid = wireless_module_class()._find_ssid

    assert find_ssid(b"\x00\x08short") is None


def test_wireless_essid_stops_at_an_embedded_nul(make_module, monkeypatch):
    import struct

    module = make_module(wireless_module_class(), interface="wlan0")
    scan = [
        _bss(
            _bss_attr(
                "NL80211_BSS_STATUS",
                struct.pack("=I", wireless_module().NL80211_BSS_STATUS_ASSOCIATED),
            ),
            _bss_attr("NL80211_BSS_BSSID", b"\xaa" * 6),
            _bss_attr("NL80211_BSS_INFORMATION_ELEMENTS", b"\x00\x07Home\x00ab"),
        )
    ]

    assert _fake_nl80211(monkeypatch, module, scan)["essid"] == "Home"


@pytest.mark.parametrize(
    ("essid", "expected"),
    [
        # every expected value is a compiled copy of maybe_escape_markup()
        ("a&b<c>d", "a&amp;b&lt;c&gt;d"),
        ("\x01ok'q'", "&#x1;ok&apos;q&apos;"),
        ('"' * 10, "&quot;" * 9 + "&quo"),  # cut mid-entity at 59 bytes
        ("x" * 40 + "&" * 5, "x" * 40 + "&amp;" * 3 + "&am"),
    ],
)
def test_wireless_essid_escaping_matches_c_buffer(essid, expected):
    assert wireless_module_class()._escape_essid(essid) == expected
