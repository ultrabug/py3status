r"""
Display AMD information currently exhibiting in the AMD GPUs.

amdsmi, short for AMD System Management Interface, is a cross platform
tool that supports all standard AMD driver-supported Linux distros.

Configuration parameters:
    cache_timeout: refresh interval for this module (default 10)
    format: display format for this module (default '{format_gpu}')
    format_gpu: display format for AMD GPUs
        *(default '[{market_name} ][\?color=temperature_edge '
        '{temperature_edge}°C] [\?color=gfx_activity {gfx_activity}%'
        '|\?color=gpu_busy_percent {gpu_busy_percent}%]')*
    format_gpu_separator: show separators between items;
        booleans control native separators (default ' ')
    memory_unit: specify memory unit, eg 'KiB', 'MiB', 'GiB', otherwise auto,
        or None to leave values/units as-is (default 'B')
    thresholds: specify color thresholds to use
        (default [(0, 'good'), (65, 'degraded'), (75, 'orange'), (85, 'bad')])

Format placeholders:
    {format_gpu} format for AMD GPUs

format_gpu placeholders:
    {market_name}       official product name
    {temperature_edge}  core GPU temperature
    {gfx_activity}      GPU usage percentage, not on every GPU
    {gpu_busy_percent}  GPU usage percentage, not on every GPU
    {vram_used}         VRAM used
    {vram_used_unit}    VRAM used unit
    {vram_used_percent} VRAM used percentage
    {vram_total}        total VRAM
    {vram_total_unit}   total VRAM unit
    {gtt_used}          GTT used, system memory used by the GPU
    {gtt_used_unit}     GTT used unit
    {gtt_used_percent}  GTT used percentage
    {gtt_total}         total GTT
    {gtt_total_unit}    total GTT unit

    Run `python /path/to/amd_smi.py --list-fields` for a full list of
    supported field names. Not all supported field names will be usable.

Color thresholds:
    format_gpu:
        `xxx`: print a color based on the value of AMD `xxx` field

Requires:
    amdsmi: python library to query AMD devices

Examples:
```py3status
# display used/total VRAM on dedicated GPUs
amd_smi {
    format_gpu = '{market_name} [\?color=temperature_edge '
    format_gpu += '{temperature_edge}°C] '
    format_gpu += '[\?color=vram_used_percent {vram_used_percent:.1f}%] '
    format_gpu += '[{vram_used} {vram_used_unit}/{vram_total} {vram_total_unit}]'
}

# display used/total shared memory on integrated GPUs, their VRAM is small
amd_smi {
    format_gpu = '{market_name} [\?color=temperature_edge '
    format_gpu += '{temperature_edge}°C] '
    format_gpu += '[\?color=gtt_used_percent {gtt_used_percent:.1f}%] '
    format_gpu += '[{gtt_used} {gtt_used_unit}/{gtt_total} {gtt_total_unit}]'
}
```

@author lasers

SAMPLE OUTPUT
[
    {'full_text': 'AMD Radeon 780M Graphics '},
    {'color': '#00ff00', 'full_text': '51°C 4%'},
]

raw_vram
[
    {'full_text': 'AMD Radeon 780M Graphics '},
    {'color': '#00ff00', 'full_text': '51°C 54.3% '},
    {'full_text': '2.173 GiB/4.0 GiB'},
]

raw_gtt
[
    {'full_text': 'AMD Radeon 780M Graphics '},
    {'color': '#00ff00', 'full_text': '51°C 0.9% '},
    {'full_text': '264.8 MiB/29.25 GiB'},
]
"""

import inspect
import warnings
from ast import literal_eval
from threading import Lock

try:
    import amdsmi
except ImportError:
    amdsmi = None

# instances starting together can get no GPUs, so set up one at a time
INIT_LOCK = Lock()
STRING_NO_GPU = "gpu not found"
STRING_NOT_INSTALLED = "not installed"

DERIVED_FIELDS = {
    "vram_used_percent": ("vram_used", "vram_total"),
    "vram_used_unit": ("vram_used",),
    "vram_total_unit": ("vram_total",),
    "gtt_used_percent": ("gtt_used", "gtt_total"),
    "gtt_used_unit": ("gtt_used",),
    "gtt_total_unit": ("gtt_total",),
}


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = 10
    format = "{format_gpu}"
    format_gpu = (
        r"[{market_name} ][\?color=temperature_edge "
        r"{temperature_edge}°C] "
        r"[\?color=gfx_activity {gfx_activity}%"
        r"|\?color=gpu_busy_percent {gpu_busy_percent}%]"
    )
    format_gpu_separator = " "
    memory_unit = "B"
    thresholds = [(0, "good"), (65, "degraded"), (75, "orange"), (85, "bad")]

    def post_config_hook(self):
        if not amdsmi:
            raise Exception(STRING_NOT_INSTALLED)
        with INIT_LOCK:
            amdsmi.amdsmi_init()
            self._handles = amdsmi.amdsmi_get_processor_handles()
        if not self._handles:
            raise Exception(STRING_NO_GPU)

        # apply :.1f to *_used_percent placeholders
        placeholders = self.py3.get_placeholders_list(self.format_gpu)
        format_gpu = {x: ":.1f" for x in placeholders if x.endswith("_used_percent")}
        self.format_gpu = self.py3.update_placeholder_formats(self.format_gpu, format_gpu)
        self.thresholds_init = self.py3.get_color_names_list(self.format_gpu)

        # collect every field name format_gpu needs
        needed = set(placeholders) | set(self.thresholds_init)
        for field, sources in DERIVED_FIELDS.items():
            if field in needed:
                needed.update(sources)
        self._need_temperature = any(x.startswith("temperature_") for x in needed)
        self._need_gtt = any(x.startswith("gtt_") for x in needed)

        # narrow every discovered call down to what's actually needed
        # GPUs can support different calls, so keep those any GPU can use
        self._calls = []
        with INIT_LOCK, warnings.catch_warnings():
            # the scan tries every call, deprecated ones too
            warnings.simplefilter("ignore", DeprecationWarning)
            for call in self._discover_calls():
                for handle in self._handles:
                    try:
                        keys = self._call_flat(call, handle)
                    except Exception:
                        # this GPU doesn't support the call
                        continue
                    if needed & keys.keys():
                        self._calls.append(call)
                        break

    @staticmethod
    def _discover_calls():
        calls = []
        for name in dir(amdsmi):
            if not name.startswith("amdsmi_get_"):
                continue
            func = getattr(amdsmi, name)
            try:
                signature = inspect.signature(func)
            except (TypeError, ValueError):
                # no signature to check, so not a call we can make
                continue
            required = [
                p for p in signature.parameters.values() if p.default is inspect.Parameter.empty
            ]
            if len(required) == 1:
                calls.append(func)
        return calls

    @staticmethod
    def _call_flat(call, handle):
        value = call(handle)
        if isinstance(value, dict):
            return Py3status._flatten(value)
        return Py3status._flatten(value, call.__name__.replace("amdsmi_get_", ""))

    @staticmethod
    def _flatten(value, prefix=""):
        # amdsmi_get_cpu_model_name() returns f"{bytes}", eg "b'AMD Ryzen'"
        if isinstance(value, str) and value[:2] in ("b'", 'b"') and value[2:].endswith(value[1]):
            try:
                value = literal_eval(value).decode(errors="replace")
            except (AttributeError, SyntaxError, ValueError):
                # not a bytes literal after all, keep the string
                pass
        if not isinstance(value, (dict, list)):
            if not isinstance(value, (str, int, float, bool, type(None))):
                return {}
            if value == "N/A":
                return {}
            return {prefix: value}
        pairs = value.items() if isinstance(value, dict) else enumerate(value)
        flat = {}
        for key, sub_value in pairs:
            flat.update(Py3status._flatten(sub_value, f"{prefix}_{key}" if prefix else str(key)))
        return flat

    @staticmethod
    def _fetch(calls, handle, need_temperature=True, need_gtt=True):
        entry = {}
        for call in calls:
            try:
                entry.update(Py3status._call_flat(call, handle))
            except Exception:
                # one failing call shouldn't blank the rest, show what we have
                continue
        if need_temperature:
            sensors = {
                "edge": amdsmi.AmdSmiTemperatureType.EDGE,
                "hotspot": amdsmi.AmdSmiTemperatureType.HOTSPOT,
                "vram": amdsmi.AmdSmiTemperatureType.VRAM,
            }
            temperatures = {}
            for name, sensor in sensors.items():
                try:
                    temperatures[name] = amdsmi.amdsmi_get_temp_metric(
                        handle, sensor, amdsmi.AmdSmiTemperatureMetric.CURRENT
                    )
                except Exception:
                    # not every GPU has every sensor, eg no hotspot on an APU
                    continue
            entry.update(Py3status._flatten(temperatures, "temperature"))
        if need_gtt:
            gtt = amdsmi.AmdSmiMemoryType.GTT
            try:
                entry["gtt_used"] = amdsmi.amdsmi_get_gpu_memory_usage(handle, gtt)
                entry["gtt_total"] = amdsmi.amdsmi_get_gpu_memory_total(handle, gtt)
            except Exception:
                # no GTT on this GPU, show the rest
                pass
        return entry

    def amd_smi(self):
        new_gpu = []
        for handle in self._handles:
            gpu = self._fetch(self._calls, handle, self._need_temperature, self._need_gtt)

            for name in ("vram", "gtt"):
                used = gpu.get(f"{name}_used")
                total = gpu.get(f"{name}_total")
                if used is not None and total:
                    gpu[f"{name}_used_percent"] = used / total * 100

            threshold_gpu = gpu.copy()

            # amdsmi gives VRAM in MB and GTT in bytes
            for name, unit, factor in (("vram", "MB", 1024**2), ("gtt", "B", 1)):
                for key in (f"{name}_used", f"{name}_total"):
                    if key not in gpu:
                        continue
                    gpu[f"{key}_unit"] = unit
                    if self.memory_unit:
                        value = gpu[key] * factor
                        gpu[key], gpu[f"{key}_unit"] = self.py3.format_units(
                            value, self.memory_unit
                        )

            for x in self.thresholds_init:
                if x in threshold_gpu:
                    self.py3.threshold_get_color(threshold_gpu[x], x)

            new_gpu.append(self.py3.safe_format(self.format_gpu, gpu))

        format_gpu = self.py3.safe_join(self.format_gpu_separator, new_gpu)

        return {
            "cached_until": self.py3.time_in(self.cache_timeout),
            "full_text": self.py3.safe_format(self.format, {"format_gpu": format_gpu}),
        }

    def kill(self):
        amdsmi.amdsmi_shut_down()


if __name__ == "__main__":
    if "--list-fields" in __import__("sys").argv:
        from json import dumps
        from sys import exit

        warnings.simplefilter("ignore", DeprecationWarning)
        amdsmi.amdsmi_init()
        handles = amdsmi.amdsmi_get_processor_handles()
        calls = Py3status._discover_calls()

        new_gpus = []
        msg = "This GPU contains {} supported fields."
        for handle in handles:
            fields = Py3status._fetch(calls, handle)
            gpu = dict(sorted(fields.items()))
            header = "= " + msg.format(len(fields))
            gpu[header] = ""
            gpu["=" * len(header)] = ""
            new_gpus.append(gpu)

        print(dumps(new_gpus, sort_keys=True, indent=4))
        amdsmi.amdsmi_shut_down()
        exit()
    """
    Run module in test mode.
    """
    from py3status.module_test import module_test

    module_test(Py3status)
