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

# format_module when the user set none: the module's own output, unchanged
DEFAULT_FORMAT_MODULE = "{output}"

# general.interval when the user never set one explicitly
DEFAULT_GENERAL_INTERVAL = 5
