# Installation

## Alpine Linux
```bash
$ apk add py3status
```

## Arch Linux
```bash
$ pacman -S py3status
```
```bash
# Real-time updates from master branch
$ yay -S py3status-git
```

## Debian & Ubuntu
```bash
$ apt-get install py3status
```

## Fedora
```bash
$ dnf install py3status
```

## Gentoo Linux
```bash
# Check available USE flags if you need them.
$ emerge -a py3status
```

## NixOS
To install py3status system-wide, add it to your NixOS configuration as
a Python 3 package. With [i3wm](https://i3wm.org/), a section in your
`/etc/nixos/configuration.nix` could look like this:
```nix
{
  services.xserver.windowManager.i3 = {
    enable = true;
    extraPackages = with pkgs; [
      dmenu
      i3status
      i3lock
      python3Packages.py3status
    ];
  };
}
```

`extraPackages` replaces i3's default packages, so keep dmenu, i3status
and i3lock in the list if you still want them. Command line tools that
a module requires go in the same list.

Python libraries that a module requires must be added to py3status'
own inputs instead. Put this in place of `python3Packages.py3status` in
the list, eg for the `dbus` extra:
```nix
(python3Packages.py3status.overrideAttrs (oldAttrs: {
  propagatedBuildInputs = with python3Packages; [ dbus-python pygobject3 ] ++ oldAttrs.propagatedBuildInputs;
}))
```

To install it for your user only:
```bash
$ nix-env -iA nixpkgs.python3Packages.py3status
```

## PyPI
```bash
$ pip install py3status
```

Optional extras:
```bash
{{ install_extras() }}
```

## Void Linux
```bash
$ xbps-install -S py3status
```
