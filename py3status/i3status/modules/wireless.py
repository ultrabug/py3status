r"""
Native reimplementation of i3status's `wireless` module.

Gets the link quality, frequency and ESSID of the given wireless
network interface.

Configuration parameters:
    cache_timeout: refresh interval for this module (default None)
    format_bitrate: printf-style format for %bitrate, given the scaled
        rate (a float) then its k/M/G prefix (a char), eg '%.1f %cb/s'
        (default '%g %cb/s')
    format_down: format used when there is no association
        (default 'W: down')
    format_module: display format for this module (default '{output}')
    format_noise: printf-style format for %noise (default '%3d%s')
    format_quality: printf-style format for %quality (default '%3d%s')
    format_signal: printf-style format for %signal (default '%3d%s')
    format_up: see placeholders below
        (default 'W: (%quality at %essid, %bitrate) %ip')
    interface: wireless interface to query; the special value
        '_first_' (case-insensitive) picks the first non-virtual,
        non-loopback wireless interface that already has an IPv4 or
        IPv6 address (default '_first_')

Format placeholders:
    %quality signal quality, 0-100, or '?' if unavailable
    %signal signal strength in dBm, or '?' if unavailable
    %noise always '?' (see Notes below)
    %essid the associated network's name
    %frequency the channel frequency, eg '5.2 GHz'
    %ip the interface's IPv4 address, or IPv6 if it has none
    %bitrate the current receive bitrate, eg '866.7 Mb/s'

format_module placeholders:
    {output} the i3status module's output

Color options:
    color_good: quality is at/above 50 (the same fixed "average"
        i3status hardcodes)
    color_degraded: quality is below 50, or there's an IP but no
        quality information
    color_bad: down (no association)

Type: Instance (supports multiple sections via an instance/title)

Notes:
    Real i3status has no 'interface' config key: it comes from the
    section's title instead (eg `wireless wlan0 { }` gives
    interface="wlan0"), with '_first_' special-cased the same way as
    this module's own default. This module exposes 'interface' as an
    ordinary config key instead, so it works with zero config.

    Talks to the kernel's nl80211 generic-netlink interface directly
    (the same interface i3status uses via libnl), with no subprocess and
    no iw/iwconfig.

    %noise is always '?': nl80211 doesn't expose a noise level on
    Linux, matching i3status.

    quality_max is always 100 on Linux, so %quality always uses
    format_quality. %noise never has a maximum, so format_noise is
    unreachable. %signal only has one (100) when the BSS reports the
    older SIGNAL_UNSPEC value, and then it goes through format_signal as
    a percentage; otherwise it uses a hardcoded format ('%d dBm' or '?').

@author claude

SAMPLE OUTPUT
{'color': '#00FF00', 'full_text': 'W: ( 57% at Frederick 5G, 1.3 Gb/s) 192.168.50.199'}
"""

import os
import socket
import struct

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    c_idiv,
    c_printf,
    escape_markup,
    f32,
    format_module_output,
    format_pct,
    format_placeholders,
    markup_is_pango,
    resolve_cache_timeout,
)
from py3status.i3status.network import (
    get_ipv4_address,
    get_ipv6_address,
    is_running,
    resolve_configured_interface,
)

NETLINK_GENERIC = 16
GENL_ID_CTRL = 16
CTRL_CMD_GETFAMILY = 3
CTRL_ATTR_FAMILY_ID = 1
CTRL_ATTR_FAMILY_NAME = 2

NLA_ALIGNTO = 4
NLMSG_ERROR = 2
NLMSG_DONE = 3
NLM_F_REQUEST = 0x1
NLM_F_DUMP = 0x300

NL80211_CMD_GET_SCAN = 32
NL80211_CMD_GET_STATION = 17
NL80211_ATTR_IFINDEX = 3
NL80211_ATTR_MAC = 6
NL80211_ATTR_BSS = 47
NL80211_ATTR_STA_INFO = 21

NL80211_BSS_BSSID = 1
NL80211_BSS_FREQUENCY = 2
NL80211_BSS_INFORMATION_ELEMENTS = 6
NL80211_BSS_SIGNAL_MBM = 7
NL80211_BSS_SIGNAL_UNSPEC = 8
NL80211_BSS_STATUS = 9
NL80211_BSS_STATUS_ASSOCIATED = 1
NL80211_BSS_STATUS_IBSS_JOINED = 2

NL80211_STA_INFO_SIGNAL = 7
NL80211_STA_INFO_RX_BITRATE = 14
NL80211_RATE_INFO_BITRATE = 1

WLAN_EID_SSID = 0

NOISE_FLOOR_DBM = -90
SIGNAL_MAX_DBM = -20

STRING_SIZE = 60  # print_wireless_info.c's per-placeholder buffer


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    format_bitrate = "%g %cb/s"
    format_down = "W: down"
    format_module = DEFAULT_FORMAT_MODULE
    format_noise = "%3d%s"
    format_quality = "%3d%s"
    format_signal = "%3d%s"
    format_up = "W: (%quality at %essid, %bitrate) %ip"
    interface = "_first_"

    def post_config_hook(self):
        self.cache_timeout = resolve_cache_timeout(self.py3, self.cache_timeout)
        self._pango = markup_is_pango(self.py3)

    def _resolve_interface(self):
        return resolve_configured_interface(self.interface, "wireless")

    @staticmethod
    def _is_running(interface):
        return is_running(interface)

    @staticmethod
    def _nla_pack(attr_type, data):
        header = struct.pack("=HH", 4 + len(data), attr_type)
        payload = header + data
        return payload + b"\x00" * ((-len(payload)) % NLA_ALIGNTO)

    @staticmethod
    def _nla_parse(data):
        attrs = {}
        offset = 0
        while offset + 4 <= len(data):
            attr_len, attr_type = struct.unpack_from("=HH", data, offset)
            if attr_len < 4:
                break
            attrs[attr_type & 0x3FFF] = data[offset + 4 : offset + attr_len]
            offset += attr_len + ((-attr_len) % NLA_ALIGNTO)
        return attrs

    @staticmethod
    def _nlmsg_pack(nlmsg_type, flags, seq, payload):
        return struct.pack("=IHHII", 16 + len(payload), nlmsg_type, flags, seq, 0) + payload

    def _genl_request(self, sock, family_id, cmd, seq, attrs_payload):
        genlhdr = struct.pack("=BBH", cmd, 1, 0)
        sock.send(
            self._nlmsg_pack(family_id, NLM_F_REQUEST | NLM_F_DUMP, seq, genlhdr + attrs_payload)
        )

    @staticmethod
    def _recv_dump(sock):
        """Yield each genl message payload (past the genlmsghdr) in a dump response."""
        while True:
            buf = sock.recv(65536)
            offset = 0
            while offset < len(buf):
                msg_len, msg_type = struct.unpack_from("=IH", buf, offset)
                if msg_type == NLMSG_DONE:
                    return
                if msg_type == NLMSG_ERROR:
                    # nlmsgerr.error is a negative errno, 0 for a plain ACK;
                    # libnl's nl_send_sync() fails on the former
                    error = struct.unpack_from("=i", buf, offset + 16)[0]
                    if error:
                        raise OSError(-error, os.strerror(-error))
                    return
                yield buf[offset + 16 : offset + msg_len]
                offset += msg_len + ((-msg_len) % 4)

    def _resolve_nl80211_family(self, sock):
        genlhdr = struct.pack("=BBH", CTRL_CMD_GETFAMILY, 1, 0)
        attr = self._nla_pack(CTRL_ATTR_FAMILY_NAME, b"nl80211\x00")
        sock.send(self._nlmsg_pack(GENL_ID_CTRL, NLM_F_REQUEST, 1, genlhdr + attr))
        buf = sock.recv(65536)
        msg_len = struct.unpack_from("=I", buf, 0)[0]
        attrs = self._nla_parse(buf[20:msg_len])
        if CTRL_ATTR_FAMILY_ID not in attrs:
            return None
        return struct.unpack_from("=H", attrs[CTRL_ATTR_FAMILY_ID])[0]

    @staticmethod
    def _find_ssid(ies):
        offset = 0
        while offset + 2 <= len(ies):
            eid = ies[offset]
            elen = ies[offset + 1]
            if eid == WLAN_EID_SSID:
                # find_ssid() gives up on an element cut short by the end
                if offset + 2 + elen > len(ies):
                    return None
                return ies[offset + 2 : offset + 2 + elen]
            offset += 2 + elen
        return None

    @staticmethod
    def _xbm_to_percent(xbm, divisor):
        # nl80211_xbm_to_percent(): single-precision maths, divisions truncating toward
        # zero, result truncated to an int (eg -56 dBm is 63%, not 64%)
        xbm = int(xbm / divisor)
        xbm = max(NOISE_FLOOR_DBM, min(SIGNAL_MAX_DBM, xbm))
        ratio = f32(f32(SIGNAL_MAX_DBM - xbm) / f32(SIGNAL_MAX_DBM - NOISE_FLOOR_DBM))
        return int(f32(100 - f32(70 * ratio)))

    @staticmethod
    def _escape_essid(essid):
        """
        maybe_escape_markup() into the 60-byte string_essid, byte for byte:
        it stops once 59 bytes are written, and an entity that doesn't fit
        is cut short by snprintf(); only an ESSID full of markup
        characters gets anywhere near that.
        """
        size = STRING_SIZE - 1  # size-- for the NUL
        out = bytearray()
        i = 0
        for byte in essid.encode():
            if i >= size:
                break
            piece = escape_markup(chr(byte)).encode() if byte < 0x80 else bytes([byte])
            if len(piece) == 1:
                out += piece
                i += 1
            else:
                # snprintf(&buffer[i], size - i, ...) writes at most
                # size - i - 1 bytes but returns the full length
                out += piece[: size - i - 1]
                i += len(piece)
        return out.decode(errors="replace")

    @staticmethod
    def _print_bitrate(bitrate, format_bitrate):
        rate = float(bitrate)
        if rate >= 1e9:
            scale, divisor = "G", 1e9
        elif rate >= 1e6:
            scale, divisor = "M", 1e6
        else:
            scale, divisor = "k", 1e3
        # snprintf(buffer, STRING_SIZE, format_bitrate, rate / divisor, scale)
        return c_printf(format_bitrate, rate / divisor, scale)[: STRING_SIZE - 1]

    def _get_wireless_info(self, interface):
        """
        Return a dict of whatever fields could be determined, {} if the
        scan/station exchange completed but found nothing (eg not
        associated to any network), or None if the netlink exchange
        itself couldn't even be set up.

        Matches i3status's own get_wireless_info(): it returns 0 (down)
        for a socket/family-resolution/interface-index failure, or for a
        scan/station request the kernel rejects (nl_send_sync() < 0, eg
        nl80211 on a wired interface), but not for a scan that
        finds no associated BSS; that's still a successful exchange,
        shown through format_up with '?' fields.
        """
        info = {}
        try:
            sock = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, NETLINK_GENERIC)
            sock.bind((0, 0))
        except OSError:
            return None

        try:
            family_id = self._resolve_nl80211_family(sock)
            if family_id is None:
                return None

            try:
                # like i3status's if_nametoindex() == 0 check: a vanished
                # interface is a failure, not "associated to nothing"
                ifindex = socket.if_nametoindex(interface)
            except OSError:
                return None

            payload = self._nla_pack(NL80211_ATTR_IFINDEX, struct.pack("=I", ifindex))
            self._genl_request(sock, family_id, NL80211_CMD_GET_SCAN, 2, payload)

            # drain the whole dump even after a match: leftover messages
            # would be read as part of the next request's reply
            # wireless_info_t is memset to 0: with no associated BSS, the
            # station request still goes out, for the all-zero MAC
            bssid = b"\0" * 6
            for msg in self._recv_dump(sock):
                attrs = self._nla_parse(msg[4:])
                if NL80211_ATTR_BSS not in attrs:
                    continue
                bss = self._nla_parse(attrs[NL80211_ATTR_BSS])
                if NL80211_BSS_STATUS not in bss:
                    continue
                status = struct.unpack_from("=I", bss[NL80211_BSS_STATUS])[0]
                if status not in (NL80211_BSS_STATUS_ASSOCIATED, NL80211_BSS_STATUS_IBSS_JOINED):
                    continue

                # gwi_scan_cb() skips an entry without a BSSID before
                # reading anything else from it
                if NL80211_BSS_BSSID not in bss:
                    continue
                bssid = bss[NL80211_BSS_BSSID][:6]
                if NL80211_BSS_FREQUENCY in bss:
                    info["frequency"] = (
                        struct.unpack_from("=I", bss[NL80211_BSS_FREQUENCY])[0] * 1e6
                    )
                if NL80211_BSS_SIGNAL_UNSPEC in bss:
                    info["signal"] = bss[NL80211_BSS_SIGNAL_UNSPEC][0]
                    # i3status then formats %signal as a percentage of 100 (and
                    # keeps doing so even if SIGNAL_MBM overwrites the value)
                    info["signal_max"] = 100
                    info["quality"] = info["signal"]
                if NL80211_BSS_SIGNAL_MBM in bss:
                    mbm = struct.unpack_from("=i", bss[NL80211_BSS_SIGNAL_MBM])[0]
                    # C's (int)nla_get_u32(...) / 100 truncates toward zero where // floors; mbm is
                    # almost always negative, so -6950 must give -69, not -70
                    info["signal"] = c_idiv(mbm, 100)
                    info["quality"] = self._xbm_to_percent(mbm, 100)
                if NL80211_BSS_INFORMATION_ELEMENTS in bss:
                    ssid = self._find_ssid(bss[NL80211_BSS_INFORMATION_ELEMENTS])
                    if ssid:
                        # snprintf("%.*s") stops at an embedded NUL byte
                        info["essid"] = ssid.split(b"\0", 1)[0].decode(errors="replace")

            # a dump ignores NL80211_ATTR_MAC and lists every station (eg an AP's clients);
            # like gwi_sta_cb(), each one overwrites the previous one's fields
            payload = self._nla_pack(
                NL80211_ATTR_IFINDEX, struct.pack("=I", ifindex)
            ) + self._nla_pack(NL80211_ATTR_MAC, bssid)
            self._genl_request(sock, family_id, NL80211_CMD_GET_STATION, 3, payload)

            for msg in self._recv_dump(sock):
                attrs = self._nla_parse(msg[4:])
                if NL80211_ATTR_STA_INFO not in attrs:
                    continue
                sinfo = self._nla_parse(attrs[NL80211_ATTR_STA_INFO])
                if NL80211_STA_INFO_RX_BITRATE not in sinfo:
                    continue
                rinfo = self._nla_parse(sinfo[NL80211_STA_INFO_RX_BITRATE])
                # gwi_sta_cb() returns NL_SKIP here, before reading the
                # station's signal, so the scan's values stand
                if NL80211_RATE_INFO_BITRATE not in rinfo:
                    continue
                bitrate_100kbit = struct.unpack_from("=H", rinfo[NL80211_RATE_INFO_BITRATE])[0]
                info["bitrate"] = bitrate_100kbit * 100 * 1000
                # the station's live signal (dBm) replaces the scan's, which is
                # what makes i3status's quality/signal track the link
                if NL80211_STA_INFO_SIGNAL in sinfo:
                    info["signal"] = struct.unpack_from("=b", sinfo[NL80211_STA_INFO_SIGNAL])[0]
                    info["quality"] = self._xbm_to_percent(info["signal"], 1)
        except OSError:
            # a request failed mid-exchange: i3status's `goto error1`
            # discards whatever was collected and reports down
            return None
        finally:
            sock.close()

        return info

    @format_module_output
    def wireless(self):
        interface = self._resolve_interface()

        def down():
            return {
                "cached_until": self.py3.time_in(self.cache_timeout),
                "full_text": self.format_down,
                "color": self.py3.COLOR_BAD,
            }

        # i3status's get_ip_addr() gives up on an interface that isn't running
        # before it looks at addresses; a running one without any is "no IP"
        if not self._is_running(interface):
            return down()
        ipv4 = get_ipv4_address(interface)
        ipv6 = get_ipv6_address(interface)
        ip_address = ipv4 if ipv4 is not None else ipv6 if ipv6 is not None else "no IP"

        info = self._get_wireless_info(interface) if interface else None
        if info is None:
            # unlike the not-running case above, i3status still expands
            # format_down's placeholders here (all "?", %ip, a 0 bitrate)
            selected_format = self.format_down
            color = self.py3.COLOR_BAD
            info = {}
        else:
            selected_format = self.format_up
            if "quality" in info:
                color = self.py3.COLOR_GOOD if info["quality"] >= 50 else self.py3.COLOR_DEGRADED
            else:
                color = self.py3.COLOR_DEGRADED if ip_address == "no IP" else self.py3.COLOR_GOOD

        def percent_value(value, total):  # PERCENT_VALUE() in i3status
            return int(value * 100 / total + 0.5)

        quality_str = (
            format_pct(self.format_quality, percent_value(info["quality"], 100))
            if "quality" in info
            else "?"
        )
        if "signal" not in info:
            signal_str = "?"
        elif info.get("signal_max"):
            signal_str = format_pct(
                self.format_signal, percent_value(info["signal"], info["signal_max"])
            )
        else:
            signal_str = f"{info['signal']} dBm"
        noise_str = "?"
        essid_str = info.get("essid", "?")
        if self._pango:
            essid_str = self._escape_essid(essid_str)  # like i3status: an ESSID can hold anything
        frequency_str = f"{info['frequency'] / 1e9:1.1f} GHz" if "frequency" in info else "?"
        # wireless_info_t is memset to 0, so a missing bitrate prints as 0
        bitrate_str = self._print_bitrate(info.get("bitrate", 0), self.format_bitrate)

        placeholders = [
            ("%quality", quality_str),
            ("%signal", signal_str),
            ("%noise", noise_str),
            ("%essid", essid_str),
            ("%frequency", frequency_str),
            ("%ip", ip_address),
            ("%bitrate", bitrate_str),
        ]

        return {
            "cached_until": self.py3.time_in(self.cache_timeout),
            "full_text": format_placeholders(selected_format, placeholders),
            "color": color,
        }


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
