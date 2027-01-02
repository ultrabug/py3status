"""
Shared network-interface helpers for the native i3status-compatible
modules (ethernet, wireless, ipv6).
"""

import fcntl
import ipaddress
import os
import socket
import struct
import sys

SIOCGIFADDR = 0x8915
SIOCGIFFLAGS = 0x8913
IFF_RUNNING = 0x40
PROBE_ADDRESS = "2001:7fd::1"  # k.root-servers.net anycast address


def get_ipv4_address(interface):
    if interface is None:
        return None
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        ifreq = struct.pack("256s", interface.encode()[:15])
        result = fcntl.ioctl(sock.fileno(), SIOCGIFADDR, ifreq)
        return socket.inet_ntoa(result[20:24])
    except OSError:
        return None
    finally:
        sock.close()


def is_running(interface):
    """Whether the interface has IFF_RUNNING set (False if it doesn't exist)."""
    if interface is None:
        return False
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        ifreq = struct.pack("256s", interface.encode()[:15])
        result = fcntl.ioctl(sock.fileno(), SIOCGIFFLAGS, ifreq)
        return bool(struct.unpack("H", result[16:18])[0] & IFF_RUNNING)
    except OSError:
        return False
    finally:
        sock.close()


RTM_GETADDR = 22
RTM_NEWADDR = 20
NLMSG_DONE = 3
NLMSG_ERROR = 2
NLM_F_REQUEST_DUMP = 0x301  # NLM_F_REQUEST | NLM_F_ROOT | NLM_F_MATCH
IFA_ADDRESS = 1
IFA_LOCAL = 2


def _netlink_inet6():
    """
    Every IPv6 address as (address, interface), in the order the kernel lists
    them, which is the order getifaddrs() (and so i3status) walks them.
    Raises OSError if the netlink dump isn't possible.
    """
    sock = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 0)  # NETLINK_ROUTE
    try:
        sock.settimeout(2)
        # nlmsghdr, then an ifaddrmsg (family AF_INET6, rest zero)
        sock.send(
            struct.pack(
                "=IHHIIBBBBI",
                24,
                RTM_GETADDR,
                NLM_F_REQUEST_DUMP,
                1,
                0,
                socket.AF_INET6,
                0,
                0,
                0,
                0,
            )
        )
        found = []
        while True:
            data = sock.recv(65536)
            offset = 0
            while offset + 16 <= len(data):
                length, msg_type = struct.unpack_from("=IH", data, offset)
                if length < 16:
                    return found
                if msg_type == NLMSG_DONE:
                    return found
                if msg_type == NLMSG_ERROR:
                    raise OSError("netlink error")
                if msg_type == RTM_NEWADDR:
                    index = struct.unpack_from("=I", data, offset + 16 + 4)[0]
                    attrs = {}
                    pos = offset + 16 + 8
                    while pos + 4 <= offset + length:
                        rta_len, rta_type = struct.unpack_from("=HH", data, pos)
                        if rta_len < 4:
                            break
                        attrs[rta_type] = data[pos + 4 : pos + rta_len]
                        pos += (rta_len + 3) & ~3
                    raw = attrs.get(IFA_LOCAL) or attrs.get(IFA_ADDRESS)
                    if raw and len(raw) == 16:
                        found.append(
                            (str(ipaddress.IPv6Address(raw)), socket.if_indextoname(index))
                        )
                offset += (length + 3) & ~3
    finally:
        sock.close()


def _iter_inet6():
    """Yield (address, interface) pairs in getifaddrs() order, or nothing if
    they can't be listed."""
    try:
        yield from _netlink_inet6()
        return
    except OSError:
        pass
    # no netlink (eg a restricted sandbox): /proc lists them in hash order
    try:
        with open("/proc/net/if_inet6") as f:
            for line in f:
                parts = line.split()
                if len(parts) == 6:
                    yield str(ipaddress.IPv6Address(bytes.fromhex(parts[0]))), parts[5]
    except OSError:
        pass


def get_ipv6_address(interface):
    if interface is None:
        return None
    for address, iface in _iter_inet6():
        if iface == interface:
            return address
    return None


def get_ipv6_iface(address):
    """Return the interface a given IPv6 address is assigned to, or None."""
    for candidate, iface in _iter_inet6():
        if candidate == address:
            return iface
    return None


def get_outbound_ipv6_address():
    """
    Return the globally routable IPv6 address this machine would use to
    reach the internet, or None with no IPv6 connectivity.

    Determined by asking the kernel which local address it would use to
    reach a known-global IPv6 address (PROBE_ADDRESS): a UDP "connect"
    that never sends a packet, just makes the kernel pick a
    route. No subprocess, no packets sent.
    """
    sock = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
    try:
        sock.connect((PROBE_ADDRESS, 53))
        return sock.getsockname()[0].split("%")[0]
    except OSError:
        return None
    finally:
        sock.close()


def _iface_net_type(ifname):
    """
    Classify an interface like i3status's iface_type(): 'wireless' for
    DEVTYPE=wlan, 'ethernet' when there is no DEVTYPE at all, and 'other'
    for anything else, including an unreadable uevent file.
    """
    try:
        with open(f"/sys/class/net/{ifname}/uevent") as f:
            devtype = ""
            for line in f:
                if line.startswith("DEVTYPE="):
                    devtype = line.strip().split("=", 1)[1]
                    break
    except OSError:
        return "other"
    if devtype == "wlan":
        return "wireless"
    if not devtype:
        return "ethernet"
    return "other"


def _iface_is_virtual(ifname):
    try:
        target = os.path.realpath(f"/sys/class/net/{ifname}")
    except OSError:
        return False
    return target.startswith("/sys/devices/virtual/")


def _iface_index(ifname):
    try:
        with open(f"/sys/class/net/{ifname}/ifindex") as f:
            return int(f.read())
    except (OSError, ValueError):
        return sys.maxsize


def resolve_first_interface(net_type):
    """
    Find the first non-loopback, non-virtual interface of net_type
    ('wireless' or 'ethernet') that has an IPv4 or IPv6 address.
    Matches i3status's `_first_` special interface name (used the same
    way for both the ethernet and wireless modules).

    i3status walks getifaddrs(), which lists every IPv4 address (in
    interface index order) before any IPv6 one, and skips anything whose
    name starts with "lo" (case-insensitively). An interface with an IPv4
    address therefore wins over an earlier one that only has IPv6.
    """
    try:
        names = sorted(os.listdir("/sys/class/net"), key=lambda name: (_iface_index(name), name))
    except OSError:
        return None

    def matches(name):
        return (
            not name.lower().startswith("lo")
            and _iface_net_type(name) == net_type
            and not _iface_is_virtual(name)
        )

    for name in names:
        if get_ipv4_address(name) is not None and matches(name):
            return name
    # one address dump for every IPv6 candidate, already in getifaddrs()
    # order, not one dump per interface
    for _, name in _iter_inet6():
        if matches(name):
            return name
    return None


def resolve_configured_interface(configured, net_type):
    """
    Resolve a module's 'interface' config value ('ethernet' or
    'wireless') against real interfaces.

    '_first_' (matched case-insensitively, like i3status's
    strcasecmp(title, "_first_")) tracks whichever interface
    resolve_first_interface() currently finds, re-resolved on every
    call, so it follows NICs coming and going. Anything else is returned
    unchanged.

    If nothing currently matches '_first_', the literal configured value
    is returned, matching i3status falling back to the literal
    "_first_", which then matches nothing further downstream.
    """
    if configured is not None and configured.lower() == "_first_":
        return resolve_first_interface(net_type) or configured
    return configured
