"""Tests for the disk i3status-compatible module."""

import os

from py3status.i3status.modules.disk import Py3status as Disk


class FakeStatvfs:
    def __init__(self, f_frsize=4096, f_blocks=1000, f_bfree=500, f_bavail=400, f_bsize=None):
        self.f_frsize = f_frsize
        self.f_bsize = f_frsize if f_bsize is None else f_bsize
        self.f_blocks = f_blocks
        self.f_bfree = f_bfree
        self.f_bavail = f_bavail


def test_disk_default_format(make_module, monkeypatch):
    module = make_module(Disk)
    module.post_config_hook()
    monkeypatch.setattr(os, "statvfs", lambda path: FakeStatvfs())

    result = module.disk()

    # 500 free blocks * 4096 = 2048000 bytes = 1.95 MiB
    assert result["full_text"] == "2.0 MiB"


def test_disk_percentage_placeholders_no_collision(make_module, monkeypatch):
    module = make_module(Disk, format="%percentage_used_of_avail %percentage_used")
    module.post_config_hook()
    monkeypatch.setattr(os, "statvfs", lambda path: FakeStatvfs())

    result = module.disk()

    # used=500/1000=50%, used_of_avail=(1000-400)/1000=60%
    assert result["full_text"] == "60.0% 50.0%"


def test_disk_not_mounted(make_module, monkeypatch):
    module = make_module(Disk, format_not_mounted="NOT MOUNTED")
    module.post_config_hook()

    def raise_enoent(path):
        raise OSError("no such file")

    monkeypatch.setattr(os, "statvfs", raise_enoent)

    result = module.disk()

    assert result["full_text"] == "NOT MOUNTED"


def test_disk_low_threshold_colors_bad(make_module, monkeypatch):
    module = make_module(Disk, low_threshold=50, threshold_type="percentage_avail")
    module.post_config_hook()
    monkeypatch.setattr(os, "statvfs", lambda path: FakeStatvfs(f_bavail=100))

    result = module.disk()

    assert result["color"] == "#FF0000"


def test_disk_path_that_is_not_a_mount_point_is_not_mounted(make_module, monkeypatch):
    # statvfs() works on any path, but i3status only treats mount points as mounted
    module = make_module(Disk, path="/some/dir", format_not_mounted="NOT MOUNTED")
    module.post_config_hook()
    monkeypatch.setattr(os, "statvfs", lambda path: FakeStatvfs())

    assert module.disk()["full_text"] == "NOT MOUNTED"


def test_disk_not_a_mount_point_still_substitutes_placeholders(make_module, monkeypatch):
    # like i3status, a statvfs() that works on a non-mount point still fills
    # format_not_mounted; only a failed one leaves it untouched
    module = make_module(Disk, path="/some/dir", format_not_mounted="NOT MOUNTED: %free")
    module.post_config_hook()
    monkeypatch.setattr(os, "statvfs", lambda path: FakeStatvfs())

    assert module.disk()["full_text"] == "NOT MOUNTED: 2.0 MiB"


def test_disk_is_mount_point_reads_proc_mounts(monkeypatch, tmp_path):
    import builtins

    from py3status.i3status.modules import disk as disk_module

    mounts = "/dev/sda1 / ext4 rw 0 0\n/dev/sdb1 /mnt/my\\040disk ext4 rw 0 0\n"
    real_open = builtins.open

    def fake_open(path, *args, **kwargs):
        if path == "/etc/mtab":
            raise FileNotFoundError(path)
        if path == "/proc/mounts":
            f = tmp_path / "mounts"
            f.write_text(mounts)
            return real_open(f, *args, **kwargs)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", fake_open)

    assert disk_module._is_mount_point("/")
    assert disk_module._is_mount_point("/mnt/my disk/")  # trailing slash dropped
    assert not disk_module._is_mount_point("/mnt")


def test_disk_zero_block_filesystem_does_not_crash(make_module, monkeypatch):
    module = make_module(Disk, format="%percentage_used %percentage_avail", low_threshold=10)
    module.post_config_hook()
    monkeypatch.setattr(os, "statvfs", lambda path: FakeStatvfs(f_blocks=0, f_bfree=0, f_bavail=0))

    result = module.disk()

    assert result["full_text"] == "-nan% -nan%"
    assert "color" not in result


def test_disk_prefixed_byte_threshold_uses_f_bsize(make_module, monkeypatch):
    # f_bsize (not f_frsize) is used for the "<K/M/G/T>bytes_*" thresholds
    module = make_module(Disk, low_threshold=1, threshold_type="Mbytes_avail")
    module.post_config_hook()
    # avail: 400 * 4096 = 1.6 MB by f_frsize, but only 400 * 1024 by f_bsize
    monkeypatch.setattr(os, "statvfs", lambda path: FakeStatvfs(f_bsize=1024))

    assert module.disk()["color"] == "#FF0000"


def _fake_mounts(monkeypatch, tmp_path, mounts):
    import builtins

    real_open = builtins.open
    mounts_file = tmp_path / "mounts"
    mounts_file.write_bytes(mounts)

    def fake_open(path, *args, **kwargs):
        if path == "/etc/mtab":
            raise FileNotFoundError(path)
        if path == "/proc/mounts":
            return real_open(mounts_file, *args, **kwargs)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", fake_open)


def test_disk_mount_point_with_non_utf8_bytes(monkeypatch, tmp_path):
    # mount points are bytes, not necessarily UTF-8
    import os

    from py3status.i3status.modules import disk as disk_module

    _fake_mounts(monkeypatch, tmp_path, b"/dev/sdb1 /mnt/caf\xe9 ext4 rw 0 0\n")

    assert disk_module._is_mount_point(os.fsdecode(b"/mnt/caf\xe9"))
    assert not disk_module._is_mount_point("/mnt/café")  # that's b"caf\xc3\xa9"


def test_disk_mount_entries_decode_like_getmntent(monkeypatch, tmp_path):
    # glibc decodes only \040 \011 \012 \134 and \\, skips comment and
    # blank lines, and splits fields on spaces and tabs
    from py3status.i3status.modules import disk as disk_module

    _fake_mounts(
        monkeypatch,
        tmp_path,
        b"# /dev/sdz /commented ext4\n"
        b"\n"
        b"  /dev/sda1\t/a\\011b  ext4 rw 0 0\n"
        b"/dev/sdb1 /c\\134d\\\\e ext4 rw 0 0\n"
        b"/dev/sdc1 /f\\101g ext4 rw 0 0\n",
    )

    assert not disk_module._is_mount_point("/commented")
    assert disk_module._is_mount_point("/a\tb")
    assert disk_module._is_mount_point("/c\\d\\e")
    assert disk_module._is_mount_point("/f\\101g")  # not an escape glibc knows
    assert not disk_module._is_mount_point("/fAg")


def test_disk_zero_blocks_percentages_are_c_doubles():
    # 0/0 is "-nan"; a non-zero count over 0 blocks is "inf"
    from py3status.i3status.modules.disk import _percentage

    assert _percentage(0, 0) == "-nan%"
    assert _percentage(5, 0) == "inf%"
