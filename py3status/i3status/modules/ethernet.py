r"""
Native reimplementation of i3status's `ethernet` module.

Gets the IP address and (if possible) the link speed of the given
ethernet interface. If no IPv4 address is available and an IPv6
address is, it will be displayed.

Configuration parameters:
    cache_timeout: refresh interval for this module (default None)
    format_down: format used when interface has no address
        (default 'E: down')
    format_module: display format for this module (default '{output}')
    format_up: see placeholders below (default 'E: %ip (%speed)')
    interface: network interface to display; the special value
        '_first_' (case-insensitive) picks the first non-virtual,
        non-loopback ethernet interface that already has an IPv4 or
        IPv6 address (default '_first_')

Format placeholders:
    %interface the configured interface
    %ip the interface's IPv4 address, or IPv6 if it has none, or
        'no IP' if the interface is up but has no address
    %speed the negotiated link speed (eg '1 Gbit/s'), or '?' if it
        can't be determined

format_module placeholders:
    {output} the i3status module's output

Color options:
    color_good: a usable IP address was found
    color_degraded: interface is up but has no address ('no IP')
    color_bad: interface has no address in either family

Type: Instance (supports multiple sections via an instance/title)

Notes:
    Real i3status has no 'interface' config key: it comes from the
    section's title instead (eg `ethernet eth0 { }` gives
    interface="eth0"), with '_first_' special-cased the same way as
    this module's own default. This module exposes 'interface' as an
    ordinary config key instead, so it works with zero config.

    The link speed is read via the same ETHTOOL_GSET ioctl as the real
    i3status (ethtool.h), not by shelling out to the ethtool CLI.

@author claude

SAMPLE OUTPUT
{'color': '#00FF00', 'full_text': 'E: 192.168.1.10 (1 Gbit/s)'}
"""

import ctypes
import fcntl
import socket
import struct

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    format_module_output,
    format_placeholders,
    resolve_cache_timeout,
)
from py3status.i3status.network import (
    get_ipv4_address,
    get_ipv6_address,
    is_running,
    resolve_configured_interface,
)

SIOCGIFFLAGS = 0x8913
SIOCETHTOOL = 0x8946
ETHTOOL_GSET = 0x00000001
IFF_RUNNING = 0x40


class _EthtoolCmd(ctypes.Structure):
    _fields_ = [
        ("cmd", ctypes.c_uint32),
        ("supported", ctypes.c_uint32),
        ("advertising", ctypes.c_uint32),
        ("speed", ctypes.c_uint16),
        ("duplex", ctypes.c_uint8),
        ("port", ctypes.c_uint8),
        ("phy_address", ctypes.c_uint8),
        ("transceiver", ctypes.c_uint8),
        ("autoneg", ctypes.c_uint8),
        ("mdio_support", ctypes.c_uint8),
        ("maxtxpkt", ctypes.c_uint32),
        ("maxrxpkt", ctypes.c_uint32),
        ("speed_hi", ctypes.c_uint16),
        ("eth_tp_mdix", ctypes.c_uint8),
        ("eth_tp_mdix_ctrl", ctypes.c_uint8),
        ("lp_advertising", ctypes.c_uint32),
        ("reserved", ctypes.c_uint32 * 2),
    ]


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    format_down = "E: down"
    format_module = DEFAULT_FORMAT_MODULE
    format_up = "E: %ip (%speed)"
    interface = "_first_"

    def post_config_hook(self):
        self.cache_timeout = resolve_cache_timeout(self.py3, self.cache_timeout)

    def _resolve_interface(self):
        return resolve_configured_interface(self.interface, "ethernet")

    @staticmethod
    def _is_running(interface):
        return is_running(interface)

    @staticmethod
    def _get_speed(interface):
        if interface is None:
            return "?"
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            ecmd = _EthtoolCmd(cmd=ETHTOOL_GSET)
            ifreq = struct.pack("16sP", interface.encode()[:15], ctypes.addressof(ecmd))
            fcntl.ioctl(sock.fileno(), SIOCETHTOOL, ifreq)
        except OSError:
            return "?"
        finally:
            sock.close()

        # ethtool_cmd_speed(), except that i3status shows the 0xFFFF
        # "unknown" marker as 0
        speed = 0 if ecmd.speed == 0xFFFF else (ecmd.speed_hi << 16) | ecmd.speed
        if speed == 2500:
            return "2.5 Gbit/s"
        if speed > 1000:
            return f"{speed // 1000} Gbit/s"
        return f"{speed} Mbit/s"

    @format_module_output
    def ethernet(self):
        interface = self._resolve_interface()

        # i3status's get_ip_addr() checks IFF_RUNNING before addresses, so a down NIC
        # that still has one is shown as down
        if not self._is_running(interface):
            return {
                "cached_until": self.py3.time_in(self.cache_timeout),
                "full_text": self.format_down,
                "color": self.py3.COLOR_BAD,
            }

        ipv4 = get_ipv4_address(interface)
        ipv6 = get_ipv6_address(interface)
        if ipv4 is not None:
            ip_address = ipv4
        elif ipv6 is not None:
            ip_address = ipv6
        else:
            # running without an address: shown as "no IP" (degraded)
            ip_address = "no IP"

        color = self.py3.COLOR_DEGRADED if ip_address == "no IP" else self.py3.COLOR_GOOD
        # the C code copies %ip and %interface into 20-byte buffers, so anything
        # longer than 19 characters (eg most global IPv6 addresses) is cut off
        full_text = format_placeholders(
            self.format_up,
            [
                ("%ip", ip_address[:19]),
                ("%speed", self._get_speed(interface)),
                ("%interface", (interface or "")[:19]),
            ],
        )
        return {
            "cached_until": self.py3.time_in(self.cache_timeout),
            "full_text": full_text,
            "color": color,
        }


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
