# module name classification
I3S_INSTANCE_MODULES = [
    "battery",
    "cpu_temperature",
    "disk",
    "ethernet",
    "path_exists",
    "read_file",
    "run_watch",
    "tztime",
    "volume",
    "wireless",
]

I3S_SINGLE_NAMES = ["cpu_usage", "ddate", "ipv6", "load", "memory", "time"]

I3S_MODULE_NAMES = I3S_SINGLE_NAMES + I3S_INSTANCE_MODULES

# options i3status reads as a bool or a number, quoted or not
I3S_BOOL_OPTIONS = [
    "colors",
    "hide_if_equals_localtime",
    "hide_seconds",
    "integer_battery_capacity",
    "last_full_capacity",
    "separator",
]

I3S_NUMBER_OPTIONS = [
    "decimals",
    "degraded_threshold",
    "interval",
    "low_threshold",
    "max_characters",
    "max_threshold",
    "min_width",
    "mixer_idx",
    "separator_block_width",
]

# what libconfuse, i3status's config parser, takes as a bool
I3S_BOOLS = {"true": True, "on": True, "yes": True, "false": False, "off": False, "no": False}

# format_module when the user set none: the module's own output, unchanged
DEFAULT_FORMAT_MODULE = "{output}"

# general.interval when the user never set one explicitly
DEFAULT_GENERAL_INTERVAL = 5
