# Getting Started

[Install py3status](installation.md), then set `status_command` to
`py3status` in the `bar { }` block of your i3 or sway config:
```text
status_command py3status
```

To run more than one bar, give each one its own py3status config:
```text
status_command py3status -c ~/.config/py3status/top.conf
status_command py3status -c ~/.config/py3status/bottom.conf
```

## Find modules

Browse the [available modules](modules.md), or list them from the CLI:
```bash
$ py3-cmd list --all
```

## Add and configure modules

See [Configuration](configuration.md) to add, order and configure
modules.

## Command line options

```bash
{{ cli_help() }}
```

## Next steps

- [Configuration](configuration.md): format strings, colors, click
  events and grouping modules
- [Remote control](remote-control.md): click and refresh modules from
  i3 key bindings with `py3-cmd`
- [Writing modules](writing-modules.md): add your own output to the bar
