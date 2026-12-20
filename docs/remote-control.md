# Controlling py3status remotely

## Forcing an update

Just like i3status, you can force an update of your i3bar by sending a
`SIGUSR1` signal to py3status. Note that this will also send the same signal
to i3status.
```bash
$ killall -USR1 py3status
```

## The `py3-cmd` CLI

py3status can be controlled remotely via the `py3-cmd` cli utility.
It talks to the running py3status process over a Unix domain socket at
`{{ command_socket_path() }}`, or in `/tmp` without a runtime directory.

This utility allows you to click, list, or refresh matching modules.

### click

Send a click event to matching modules. The button numbers are:
```text
{{ button_numbers() }}
```

Usage:
```bash
{{ command_help('click') }}
```

### list

Print a list of matching modules or module docstrings.
```bash
{{ command_help('list') }}
```

### refresh

Refresh the matching modules.
```bash
{{ command_help('refresh') }}
```

## Key bindings

`py3-cmd` can be bound to keys in your i3 or sway configuration file.

To send a click event to the whatismyip module when `Mod+x` is pressed
```text
bindsym $mod+x exec py3-cmd click whatismyip
```

This example shows how volume control keys can be bound to change the
volume and then cause the `volume_status` module to be updated.
```text
bindsym XF86AudioRaiseVolume  exec "amixer -q sset Master 5%+ unmute; py3-cmd refresh volume_status"
bindsym XF86AudioLowerVolume  exec "amixer -q sset Master 5%- unmute; py3-cmd refresh volume_status"
bindsym XF86AudioMute         exec "amixer -q sset Master toggle; py3-cmd refresh volume_status"
```
