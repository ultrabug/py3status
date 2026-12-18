# Configuration

py3status comes with a wide range of built-in modules and provides 100% compatibility
with i3status modules (see [i3status compatibility](#i3status-compatibility) below).
py3status modules use the same configuration format as i3status, so you can use your
existing `i3status.conf` or a dedicated `py3status.conf`.

py3status will try to find its configuration file in the following
locations:

```text
{{ config_search_paths() }}
```

Or you can specify your config file with
`py3status -c <path to config file>`.

## i3status compatibility

py3status ships a native Python reimplementation of every module
i3status provides: `battery`, `cpu_temperature`, `cpu_usage`, `ddate`,
`disk`, `ethernet`, `ipv6`, `load`, `memory`, `path_exists`, `read_file`,
`run_watch`, `time`, `tztime`, `volume` and `wireless`.

List one with `order +=` in your config, as you would in
`i3status.conf`. The i3status binary isn't needed.

### Why

py3status used to get these 16 modules by running the i3status
binary as a subprocess. `-u`/`--i3status PATH` picked which
binary, `-s`/`--standalone` ran without one. The Python
reimplementation is now the only one, so both flags are accepted and
ignored.

### Behavior

Each module is written against i3status's own C source, for the same
output format, defaults, formatting quirks and edge cases (truncation,
locale handling, parsing of malformed input). It differs in a few
places where copying C would reproduce an overflow or undefined
behavior: `memory` shows a negative used value where i3status wraps
around to a huge one, and a `%d` given inf or NaN prints 0.

If you relied on `-u`/`--i3status` or `-s`/`--standalone`, drop them:
they no longer do anything.

## Loading and ordering modules

Load and order py3status modules like i3status ones: add an `order +=`
line where you want the module to be displayed.

For example you could insert and load the `imap` module like this:

```py3status
order += "disk /home"
order += "disk /"
order += "imap"
order += "time"
```

## Configuring a module

Your py3status modules are configured the exact same way as i3status
modules, directly from your own configuration file, like this:
```py3status
# configure the py3status imap module
# and run thunderbird when I left click on it
imap {
    cache_timeout = 60
    imap_server = 'imap.myprovider.com'
    mailbox = 'INBOX'
    password = 'coconut'
    port = '993'
    user = 'mylogin'
    on_click 1 = "exec thunderbird"
}
```

To run the same module more than once, give each one its own instance
name after the module name, eg `imap work` and `imap home`, and use that
full name in `order +=`.

## Config file syntax

On top of what i3status understands, py3status config values can be:

| Value | Example |
|-------|---------|
| string, in single or double quotes | `'INBOX'`, `"MPD: {title}"` |
| integer or float | `60`, `-1`, `0.5` |
| boolean or none | `true`, `false`, `none` (any case) |
| list | `[1, 2, 3]` |
| tuple | `(20, "degraded")` |
| dict | `{'key': 'value'}` |
| function | `env(...)`, `shell(...)`, `hide(...)`, `base64(...)` |

Lists, tuples and dicts can span several lines, and `#` starts a comment.

### Concatenated strings

Adjacent strings inside parentheses are joined into one string, so a
long format can be split over several lines, with comments in between:
```py3status
static_string {
    format = (
        # the name, in light blue
        "[\?color=lightblue&show py3status ]"
        "is "
        # the rest, in orange
        "[\?color=darkorange&show so cool]"
    )
}
```

Without any string inside, parentheses make a tuple.

## Module dependencies

py3status itself **does not** handle the possible dependencies of the
modules you use. Each module's documentation has a dedicated `Requires`
section allowing you to know which libraries or binaries they depend
on. It's up to you to install them on your system.

## The py3status section

The `py3status { }` section holds settings for py3status itself, and
defaults for every module.

### Setting defaults for many modules

Colors, the [options every module has](#options-for-every-module),
[`allow_urgent`](#marking-modules-as-urgent) and
[`on_error`](#controlling-error-behavior) are looked up in this order,
and the first one found is used:

1. the module's own section
2. the container it's in, eg a `group` or `frame`
3. the `py3status` section
4. the `general` section

So one of these set in the `py3status` section is a default for every
module, and a module's own section overrides it. Other settings, eg
`format`, only come from the module's own section.

### stop_signal

i3bar pauses py3status with a signal while the bar is hidden, eg behind
a fullscreen window, and resumes it when the bar shows again. This sets
the signal number (default `SIGTSTP`); `0` tells i3bar not to pause
py3status at all.

```py3status
# prevent i3bar from stopping py3status when hidden/fullscreen
py3status {
    stop_signal = 0
}
```

### nagbar_font

Specify a font for `i3-nagbar -f <font>`.

```py3status
py3status {
    nagbar_font = 'pango:Ubuntu Mono 12'
}
```

### storage

Set where modules keep their data between restarts. A name or a relative
path goes under `$XDG_CACHE_HOME` (default `~/.cache`).

```py3status
# default behavior
py3status {
    storage = 'py3status_cache.data'
}
```

Give each config its own storage, so two bars don't share module data:

```py3status
# first config
py3status {
    storage = 'py3status_top.data'
}
```

```py3status
# second config
py3status {
    storage = '~/.config/py3status/cache_bottom.data'
}
```

### logging

py3status logs to syslog at `INFO` level by default; `--log-file` adds a
log file and `--debug` lowers the level to `DEBUG`. Each module logs
as `py3status.modules.<name>`.

To change this, add a `logging` dict following Python's
[logging configuration schema](https://docs.python.org/3/library/logging.config.html#logging-config-dictschema).
It is merged into py3status' own logging setup. For example, to debug
one module without the others filling the log:
```py3status
py3status {
    logging = {
        'loggers': {
            'py3status.modules.imap': {'level': 'DEBUG'},
        },
    }
}
```

### resources

Import values from X resources (`xrdb`), eg your terminal's colors, as a
list of `(option, resource, fallback)` 3-tuples. `fallback` is used when
the resource isn't set.

```py3status
# import resources - colors and font
py3status {
   resources = [
       ('color_bad', '*color9', 'lightcoral'),
       ('color_good', '*color10', 'lightgreen'),
       ('color_degraded', '*color11', 'khaki'),
       ('nagbar_font', 'py3status.font', 'pango:Ubuntu Mono 12'),
   ]
}
```
```py3status
# import resources - 16 colors
py3status {
   resources = [
       ('color_color0', '*color0', 'black'),
       ('color_color1', '*color1', 'black'),
       ('color_color2', '*color2', 'black'),
       ('color_color3', '*color3', 'black'),
       ('color_color4', '*color4', 'black'),
       ('color_color5', '*color5', 'black'),
       ('color_color6', '*color6', 'black'),
       ('color_color7', '*color7', 'black'),
       ('color_color8', '*color8', 'black'),
       ('color_color9', '*color9', 'black'),
       ('color_color10', '*color10', 'black'),
       ('color_color11', '*color11', 'black'),
       ('color_color12', '*color12', 'black'),
       ('color_color13', '*color13', 'black'),
       ('color_color14', '*color14', 'black'),
       ('color_color15', '*color15', 'black'),
   ]
}

# apply specific colors
coin_market {
    thresholds = [(-100, "color9"), (0, "color10")]
}
```

## Options for every module

These options work on any module. Set them in a module's section, or in
the `py3status` section as a default for all modules.

### i3bar options

py3status passes these on to i3bar (or swaybar) as they are.

| Option | Value | What it does |
|--------|-------|--------------|
| `min_width` | pixels, or a string | minimum width; a string means the width of that text |
| `align` | {{ align_positions() }} | where the text sits when shorter than `min_width` |
| `separator` | boolean | draw a separator line after the module |
| `separator_block_width` | pixels | gap after the module |
| `markup` | `pango` or `none` | how i3bar parses the text; also used by py3status |
| `background` | color | background color |
| `border` | color | border color |
| `border_top`, `border_right`, `border_bottom`, `border_left` | pixels | border widths (default `1` when `border` is set) |

### py3status options

py3status handles these itself: it pads the text, or swaps in the urgent
colors, before the output goes to the bar.

| Option | Value | What it does |
|--------|-------|--------------|
| `min_length` | characters | pad the text with spaces up to this length |
| `position` | {{ align_positions() }} | where the text sits when shorter than `min_length` |
| `urgent_foreground` | color | text color while the module is urgent |
| `urgent_background` | color | background color while the module is urgent |
| `urgent_border` | color | border color while the module is urgent |
| `urgent_border_top`, `urgent_border_right`, `urgent_border_bottom`, `urgent_border_left` | pixels | urgent border widths (default `1` when `urgent_border` is set) |

/// note
Once any `urgent_*` option is set, py3status draws urgent modules with
those colors and no longer passes the urgent flag on. i3bar's own urgent
look is gone then, and so is urgency in containers like `frame` and
`group`, which use that flag.
///

```py3status
py3status {
  # settings
   align = 'left'
   markup = 'pango'
   min_width = 20
   separator = True
   separator_block_width = 9

  # customize theme
   background = '#285577'
   border = '#4c7899'
   border_bottom = 1
   border_left = 1
   border_right = 1
   border_top = 1

  # customize urgent
   urgent_background  = 'blue'
   urgent_foreground = 'white'
   urgent_border = 'red'
   urgent_border_bottom = 1
   urgent_border_left = 1
   urgent_border_right = 1
   urgent_border_top = 1
}
```

```py3status
# pad text to 15 characters, aligned right
py3status {
   markup = 'pango'
   min_length = 15
   position = 'right'
}
```

## Hiding sensitive values

py3status can keep individual configuration values out of log files,
user notifications and the bar.

To hide a value, wrap it in `hide()`. The module can still use it, but it
won't show it as a format placeholder or in the logs.
```py3status
imap {
    imap_server = 'imap.myprovider.com'
    password = hide('hunter22')
    user = 'mylogin'
}
```

To also keep it from being read at a glance in the config file, write it
base64 encoded and wrap it in `base64()`, which hides it the same way.
```py3status
imap {
    imap_server = 'imap.myprovider.com'
    password = base64('Y29jb251dA==')
    user = 'mylogin'
}
```

/// warning
Base64 encoding is very simple and should not be considered secure in
any way.
///

The older form adds `:hide` or `:base64` to the parameter name instead.
It only works on strings in py3status modules, so prefer the functions.
```py3status
imap {
    password:hide = 'hunter22'
    api_key:base64 = 'Y29jb251dA=='
}
```

To keep secrets out of the config file altogether, read them with
[`env()`](#environment-variables) or [`shell()`](#inline-shell-code).

## Configuring colors

Colors can be set in the general section of your `py3status.conf` or in
an individual module's configuration. If a color is not in a module's
configuration then the values from the general section will be used.

If a module does not specify colors but it is in a container, then the
colors of the container will be used if they are set, before using ones
defined in the general section.

Generally colors can be specified using hex values eg `#FF00FF` or `#F0F`.
It is also possible to use css3 color names eg `red` `hotpink`
([reference, with swatches](https://drafts.csswg.org/css-color/#named-colors)).
```py3status
general {
    # These will be used if not supplied by a module
    color = '#FFFFFF'
    color_good = '#00FF00'
    color_bad = '#FF0000'
    color_degraded = '#FFFF00'
}

time {
    color = '#FF00FF'
    format = "%H:%M"
}

battery_level {
    color_good = '#00AA00'
    color_bad = '#AA0000'
    color_degraded = '#AAAA00'
    color_charging = '#FFFF00'
}
```

The `general` section's own defaults, used whenever a module doesn't
override them:
```py3status
{{ general_defaults() }}
```

## Configuring thresholds

Some modules allow you to define thresholds in a module. These are used
to determine which color to use when displaying the module. Thresholds
are defined in the config as a list of tuples. With each tuple
containing a value and a color. The color can either be a named color eg
`good` referring to `color_good` or a hex value.
```py3status
volume_status {
    thresholds = [
        (0, "#FF0000"),
        (20, "degraded"),
        (50, "bad"),
    ]
}
```

If the value checked against the threshold is equal to or more than a
threshold then that color supplied will be used.

In the above example the logic would be
```text
if 0 <= value < 20 use #FF0000
else if 20 <= value < 50 use color_degraded
else if 50 <= value use color_bad
```

Some modules may allow more than one threshold to be defined. If all the
thresholds are the same they can be defined as above but if you wish to
specify them separately you can by giving a dict of lists.
```py3status
my_module {
    thresholds = {
        'threshold_1': [
            (0, "#FF0000"),
            (20, "degraded"),
            (50, "bad"),
        ],
        'threshold_2': [
            (0, "good"),
            (30, "bad"),
        ],
    }
}
```

You can specify `hidden` color to hide a block.
```py3status
# hide the 1min block while 1avg (eg 12.4) is less than 20 percent
loadavg {
    format = "[\?color=1avg [\?color=darkgray&show 1min] {1min}]"
    thresholds = [
        (0, "hidden"),
        (20, "good"),
        (40, "degraded"),
        (60, "#ffa500"),
        (80, "bad"),
    ]
}

# hide the cpu block while cpu_used_percent is less than 50 percent
# hide the mem block while mem_used_percent is less than 50 percent
sysdata {
    thresholds = [
        (50, "hidden"),
        (75, "bad"),
    ]
}
```

## Format strings

Every module's output is set by its `format` option. Each module's
documentation lists its formats and placeholders.

### Text and placeholders

Plain text is shown as it is. A `{placeholder}` is replaced by data from
the module; placeholders that are empty or `None` are removed, and
unknown ones are shown as text. Use a backslash to show a special
character as it is, eg `\[` for `[`.
```py3status
mpd_status {
   format = "MPD: {state} {artist} {title}"
}
```

Python format specs can be added to a placeholder, eg `{number:03.2f}`.

### Optional blocks

Text inside `[ ]` is shown only if a placeholder in it has a value. This
shows `artist - title`, or only `title` when there is no artist:
```py3status
mpd_status {
   format = "MPD: {state} [[{artist} - ]{title}]"
}
```

Inside a block, divide alternatives with `|` to show the first one that
has a value. This shows the file name when there is neither artist nor
title:
```py3status
mpd_status {
   format = "MPD: {state} [[[{artist} - ]{title}]|{file}]"
}
```

### Block commands

A block can start with commands, written as `\?` followed by
`name=value` pairs joined with `&`, then a space:
```py3status
my_module {
   format = "[\?color=#FF00FF&show blue]"
}
```

| Command | What it does |
|---------|--------------|
| `if=<condition>` | show the block only if the condition holds, see [conditions](#conditions) |
| `color=<color>` | color the block: a hex value, a color name, `good`/`degraded`/`bad`, or a placeholder name to color by its [thresholds](#configuring-thresholds) |
| `show` | show the block even when it has no placeholder with a value |
| `not_zero` | treat placeholders whose value is `0` as empty |
| `max_length=<n>` | cut the block's text to `n` characters |
| `min_length=<n>` | pad the block's text with spaces to `n` characters |
| `soft` | show the block only between two other visible parts, eg a separator |

`color`, `show` and `not_zero` also apply to blocks inside the block.

A soft block keeps a separator from showing at either end. `[\?soft ]`
on its own is a soft space:
```py3status
my_module {
   # "A - B", "A" or "B", never "A - " or " - B"
   format = "{a}[\?soft  - ]{b}"
}
```

### Conditions

| Condition | True when |
|-----------|-----------|
| `\?if=online` | the `online` placeholder has a value |
| `\?if=!online` | it has no value; `!` negates any condition |
| `\?if=state=play` | `state` equals `play` |
| `\?if=volume>50` | `volume` is more than `50` |
| `\?if=volume<10` | `volume` is less than `10` |

A block whose condition is false is hidden, and with `|` the next block
is shown instead, eg `[\?if=online green|red]`.

Putting it together, for a player module whose `state` is `play`,
`pause` or `stop`:
```py3status
my_module {
  format = "{state}[\?if=!state=stop  [[{artist} - ]{title}|{file}]]"
}
```

This shows `stop` while stopped. Otherwise it shows `play artist - title`,
`play title` without an artist, or `play file` without a title.

## Marking modules as urgent

Some modules use i3bar's urgent feature to indicate that something
important has occurred. The `allow_urgent` configuration parameter can
be used to allow/prevent a module from setting itself as urgent.
```py3status
# prevent modules showing as urgent, except github
py3status {
    allow_urgent = false
}

github {
    allow_urgent = true
}
```

## Controlling error behavior

When a module has an error, it is reported on the bar. The `on_error`
option sets what to do instead:

- `show` (default): report the error on the bar (click to view).
- `hide`: hide the module on the bar (still reported in the logs).

```py3status
# hide errors on all modules by default
py3status {
    on_error = "hide"
}

# but still show them for battery_level, since a hidden error there
# could mean you don't notice you're about to run out of power
battery_level {
    on_error = "show"
}

# hide errors on non-NVIDIA hardware
nvidia_smi {
    on_error = "hide"
}

# hide errors on sway where xrandr does not work
xrandr {
    on_error = "hide"
}
```

## Grouping modules

### group

The module `group` allows you to group several modules together.
Only one of the modules are displayed at a time. The displayed module
can either be cycled through automatically or by user action (the
default, on mouse scroll).

This module is very powerful and allows you to save a lot of space on
your bar.
```py3status
order += "group tz"

# cycle through different timezone hours every 10s
group tz {
    cycle = 10
    format = "{output}"

    tztime la {
        format = "LA %H:%M"
        timezone = "America/Los_Angeles"
    }

    tztime ny {
        format = "NY %H:%M"
        timezone = "America/New_York"
    }

    tztime du {
        format = "DU %H:%M"
        timezone = "Asia/Dubai"
    }
}
```

### frame

The module `frame` also allows you to group several modules together,
however in a frame module, all the modules are shown. This allows you
to have more than one module shown in a group.
```py3status
order += "group frames"

# group showing disk space or times
# using button to change what is shown.
group frames {
    click_mode = "button"

    frame time {
        tztime la {
            format = "LA %H:%M"
            timezone = "America/Los_Angeles"
        }

        tztime ny {
            format = "NY %H:%M"
            timezone = "America/New_York"
        }

        tztime du {
            format = "DU %H:%M"
            timezone = "Asia/Dubai"
        }
    }

    frame disks {
        disk "/" {
            format = "/ %avail"
        }

        disk "/home" {
            format = "/home %avail"
        }
    }
}
```

Frames can also have a toggle button to hide/show the content.
```py3status
# A frame showing times in different cities.
# We also have a button to hide/show the content

frame time {
    format = '{output}{button}'
    format_separator = ' '  # have space instead of usual i3bar separator

    tztime la {
        format = "LA %H:%M"
        timezone = "America/Los_Angeles"
    }

    tztime ny {
        format = "NY %H:%M"
        timezone = "America/New_York"
    }

    tztime du {
        format = "DU %H:%M"
        timezone = "Asia/Dubai"
    }
}
```

## Click events

Add `on_click <button number>` to any module, i3status or py3status, to
run an i3 command (with `i3-msg`) when that button is clicked, eg to
start a program with `exec`. Every click also refreshes the module.
```text
# button numbers
{{ button_numbers() }}
```
```py3status
# reload the i3 config when I left click on the i3status time module
# and restart i3 when I middle click on it
time {
    on_click 1 = "reload"
    on_click 2 = "restart"
}

# control the volume with your mouse
# launch alsamixer when I left click
# kill it when I right click
# toggle mute/unmute when I middle click
# increase the volume when I scroll the mouse wheel up
# decrease the volume when I scroll the mouse wheel down
volume master {
    format = "♪: %volume"
    device = "default"
    mixer = "Master"
    mixer_idx = 0
    on_click 1 = "exec i3-sensible-terminal -e alsamixer"
    on_click 2 = "exec amixer set Master toggle"
    on_click 3 = "exec killall alsamixer"
    on_click 4 = "exec amixer set Master 1+"
    on_click 5 = "exec amixer set Master 1-"
}

# run wicd-gtk GUI when I left click on the i3status ethernet module
# and kill it when I right click on it
ethernet eth0 {
    # if you use %speed, i3status requires root privileges
    format_up = "E: %ip"
    format_down = ""
    on_click 1 = "exec wicd-gtk"
    on_click 3 = "exec killall wicd-gtk"
}

# run thunar when I left click on the / disk info module
disk "/" {
    format = "/ %free"
    on_click 1 = "exec thunar /"
}

# this is a py3status module configuration
# open the forecast in a browser when I left click on the weather_owm module
weather_owm {
    on_click 1 = "exec xdg-open https://openweathermap.org"
}
```

### refresh and refresh_all

Two `on_click` commands are handled by py3status itself:

- `refresh`: refresh the clicked module. This also works for the
  i3status modules.
- `refresh_all`: refresh every module on the bar, like sending
  `SIGUSR1` to py3status.

### Using module output in commands

`$OUTPUT` in an `on_click` command is replaced by the module's text
output when the command runs. In a composite, `$OUTPUT_PART` is the
text of the part that was clicked.
```py3status
# copy module output to the clipboard using xclip
my_module {
    on_click 1 = 'exec echo $OUTPUT | xclip -i'
}
```

## Environment variables

You may use the value of an environment variable in your configuration
with the `env(...)` directive. These values are captured at startup and
may be converted to the needed datatype (only {{ conversion_types() }}
are currently supported).

Note, the `auto` conversion will try to guess the type of the contents
and automatically convert to that type. Without an explicit conversion
function, it defaults to `auto`.

This is primarily designed to obfuscate sensitive information when
sharing your configuration file, such as usernames, passwords, API keys,
etc.

The `env(...)` expression can be used anywhere a normal constant would
be used. Note, you cannot use the directive in place of a dictionary
key, i.e `{..., env(KEY): 'val', ...}`.
```py3status
order += "my_module"
order += env(ORDER_MODULE)

module {
    normal_parameter = 'some value'
    env_parameter = env(SOME_ENVIRONMENT_PARAM)
    sensitive_api_key = env(API_KEY)

    complex_parameter = {
      'key': env(VAL)
    }

    equivalent1 = env(MY_VAL)
    equivalent2 = env(MY_VAL, auto)

    list_of_tuples = [
      (env(APPLE_NUM, int), 'apple'),
      (2, env(ORANGE))
    ]

    float_param = env(MY_NUM, float)
}
```

## Inline shell code

You can use the standard output of a shell script in your configuration
with the `shell(...)` directive. These values are captured at startup
and may be converted to the needed datatype (only {{ conversion_types() }}
are currently supported).

The shell script executed must return a single line of text on stdout
and then terminate. If the type is explicitly declared `bool`, the exit
status of the script is respected (a non-zero exit status being
interpreted falsey). In any other case if the script exits with a
non-zero exit status an error will be thrown.

The `shell(...)` expression can be used anywhere a constant or an
`env(...)` directive can be used. See [Environment variables](#environment-variables).
```py3status
my_module {
    password = shell(pass show myPasswd | head -n1)
    some_string = shell(/opt/mydaemon/get_api_key.sh, str)
    pid = shell(cat /var/run/mydaemon/pidfile, int)
    my_bool = shell(pgrep thttpd, bool)
}
```

Due to the way the config is parsed you need to escape any closing
parenthesis `)` using a backslash `\)`.
```py3status
static_string {
    # note we need to explicitly cast the result to str
    # because we are using it as the format which must be a
    # string
    format = shell(echo $((6 + 2\)\), str)
}
```

## Refreshing modules on udev events

Set `on_udev_<subsystem>` on a module to refresh it when udev reports an
event on that subsystem, eg `on_udev_drm` for monitors or
`on_udev_block` for disks:

- `refresh`: refresh the module on each event, and keep updating it as
  usual.
- `refresh_and_freeze`: refresh the module **only** on these events.

```py3status
# refresh xrandr only when udev 'drm' events are triggered
xrandr {
    on_udev_drm = "refresh_and_freeze"
}
```

Bursts of events are throttled: each subsystem and action, eg `drm`
`change`, refreshes at most 5 times in 10 seconds.

/// note
This feature will only activate when `pyudev` is installed on the system.
This is an optional dependency of py3status and is therefore not
enforced by all package managers.
///

## HTTP request settings

These settings apply to modules that fetch URLs. To find out if your
module supports them, look for `self.py3.request` in its code.

### Timeouts

Set `request_timeout` in the module configuration to change how long to
wait for a response (default `{{ request_timeout_default() }}` seconds).
```py3status
# stop waiting for a response after 10 seconds
exchange_rate {
    request_timeout = 10
}
```

### Retries

Requests failing due to network unavailability or remote server timeouts
are retried automatically `request_retry_times` times (default `{{ request_retry_times_default() }}`) at a
`request_retry_wait` (default `{{ request_retry_wait_default() }}`) seconds interval.

This keeps an error off the bar while the network is still coming up
at login, or during short network drops.
```py3status
# try to contact the OWM API 10 times every 5 seconds before giving up
# that is equivalent to 50 seconds of retrying before an error occurs
weather_owm {
    request_retry_times = 10
    request_retry_wait = 5
}
```

## Running py3status outside i3bar

Want py3status in your beloved tmux? Sure!

While py3status uses the `i3bar` output format by default, you can change
the `output_format` in the `general` section of the configuration file to
get your favorite status bar in the following programs:
```text
{{ output_formats() }}
```
