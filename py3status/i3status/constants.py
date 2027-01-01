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

# types of the options that a module's own defaults don't tell, None to leave
# the value as it is. See option_type().
I3S_OPTION_TYPES = {
    "cache_timeout": None,
    "colors": bool,
    "format_module": None,
    "integer_battery_capacity": bool,
    "interval": int,
    "min_width": int,
    "path": str,
    "separator": bool,
    "separator_block_width": int,
}

# what libconfuse, i3status's config parser, takes as a bool
I3S_BOOLS = {"true": True, "on": True, "yes": True, "false": False, "off": False, "no": False}

# format_module when the user set none: the module's own output, unchanged
DEFAULT_FORMAT_MODULE = "{output}"

# general.interval when the user never set one explicitly
DEFAULT_GENERAL_INTERVAL = 5
