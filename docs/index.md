# Introduction

Using py3status, you can take control of your i3bar easily by:

- using one of the [available modules](modules.md) shipped with py3status
- [grouping multiple modules](configuration.md#grouping-modules) and
  cycling their display automatically or manually
- [writing your own modules](writing-modules.md) and having their output
  displayed on your bar
- [handling click events](configuration.md#click-events) on your i3bar
- seeing your clock tick every second whatever your i3status interval

No extra configuration file needed, just install & enjoy!

## Why py3status

You will love py3status if you're using [i3wm](https://i3wm.org) or
[sway](https://swaywm.org) and are frustrated by the i3status
limitations on your i3bar such as:

- you cannot hack into it easily
- you want more than the built-in modules and their limited configuration
- you cannot pipe the result of one or more scripts or commands in your
  bar easily

## Philosophy

- use the standard `i3status.conf`
- rely on i3status' strengths and its existing configuration as much as
  possible
- be extensible: adding your own output must be as easy as writing a
  simple Python class, which is loaded and run dynamically
- make it easy to interact with the i3bar
- add some built-in enhancement/transformation of basic i3status modules
  output

We apply the [Zen of py3status](contributing.md#zen-of-py3status) to improve this project and encourage everyone to read it!

## Need help?

Ask for help, report bugs, or share ideas and feedback:

### GitHub

- [Issues](https://github.com/ultrabug/py3status/issues)
- [Pull requests](https://github.com/ultrabug/py3status/pulls)

### Live IRC chat

Join us in `#py3status` on [OFTC](https://www.oftc.net), in your
browser with [OFTC webchat](https://webchat.oftc.net/?channels=py3status),
or with an IRC client:
```text
/connect irc.oftc.net
/join #py3status
```
