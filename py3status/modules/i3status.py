r"""
Run i3status modules and display its outputs in py3status.

Configuration parameters:
    format: display format for this module (default '{format_module}')
    format_module_separator: show separators between items;
        booleans control native separators (default ' ')
    general: specify settings for i3status general section (default {})
    modules: specify a list of i3status modules and settings,
        optionally with `format_module` using `{output}` placeholder,
        `interval` caching, `on_click <button>` commands (eg 1-19), and
        the universal `min_length`/`position`/`background`/`border`/
        `border_top`/`border_right`/`border_bottom`/`border_left`/
        `markup`/`resources` options (default [])

Format placeholders:
    {format_module} format for i3status modules

Examples:
```
# add i3status options
# See `man i3status` for a full list of i3status configuration options.
# Not all of i3status configuration options will be supported or usable.
i3status {
    general = {
        'interval': 1   # update interval for i3status
        'colors': True  # enable/disable colors
    }
    format_module_separator = True # native separator
}

# add i3status modules
i3status {
    general = {'interval': 4}
    format_module_separator = "\?color=darkorange \|"
    modules = [
        {
            "name": "ipv6",
            "format_up": "%ip",
            "format_down": "",
            "format_module": "\?if=output [\?color=darkgrey&show IPv6] {output}",
        },
        {
            "name": "wireless _first_",
            "format_up": "%quality at %essid, %ip",
            "format_down": "",
            "format_quality": "%d%s",
            "format_module": "\?if=output [\?color=darkgrey&show Wireless] {output}",
            "interval": 12
        },
        {
            "name": "ethernet _first_",
            "format_up": "%ip",
            "format_down": "",
            "format_module": "\?if=output [\?color=darkgrey&show Ethernet] {output}",
        },
        {
            "name": "battery all",
            "format": "%status",
            "format_down": "",
            "status_bat": "",
            "format_module": "\?if=output [\?color=darkgrey&show Battery] {output}",
        },
        {
            "name": "disk /",
            "format": "%avail",
            "format_module": "[\?color=darkgrey&show Disk] {output}",
            "interval": 60
        },
        {
            "name": "load",
            "format": "%1min",
            "format_module": "[\?color=darkgrey&show Load] {output}",
            "on_click 1": "exec notify-send 'load clicked'",
        },
        {
            "name": "memory",
            "format": "%percentage_used",
            "format_module": "[\?color=darkgrey&show Memory] {output}",
        },
        {
            "name": "tztime local",
            "format": "%Y-%m-%d %H:%M:%S",
            "format_module": "[\?color=darkgrey&show Time] {output}",
             # "format": "%Y-%m-%d %H:%M",
             # "interval": 60
        },
        {
            "name": "cpu_temperature 0",
            "format": "%degrees°C",
            "format_module": "[\?color=darkgrey&show CPU Temp] {output}",
            "interval": 10
        }
    ]
    # Not all i3status modules are added here. See `man i3status` for more.
}
```

@author lasers

SAMPLE OUTPUT
[
    {'full_text': 'W: ( 86% at WiFi 5G)', 'color': '#00ff00'},
    {'full_text': ' | ', 'color': '#666'},
    {'full_text': 'E: down', 'color': '#ff0000'},
]

disk_tztime
[
    {'full_text': '1.2 TiB'},
    {'full_text': ' | ', 'color': '#666'},
    {'full_text': '2026-01-02 07:40:51 CST'},
]
"""

import json
from contextlib import suppress
from pathlib import Path
from subprocess import PIPE, STDOUT, Popen, TimeoutExpired
from tempfile import NamedTemporaryFile
from threading import Thread
from time import monotonic

from py3status.i3status.helpers import (
    apply_module_options,
    dispatch_click,
    needs_composite,
    parse_module_options,
)


class Py3status:
    """ """

    # available configuration parameters
    format = "{format_module}"
    format_module_separator = " "
    general = {}
    modules = []

    def post_config_hook(self):
        if not self.py3.check_commands("i3status"):
            raise Exception("not installed")
        if not self.modules:
            raise Exception("missing modules")
        if not isinstance(self.modules, list):
            raise Exception("modules: expected a list")

        self.general = dict(self.general)
        interval = self.general.get("interval", 1)
        module_options = {}
        for index, module in enumerate(self.modules, start=1):
            if not isinstance(module, dict):
                raise Exception(f"module {index}: expected a dict")
            if not module.get("name"):
                raise Exception(f"module {index}: missing name")

            module.setdefault("format_module", "{output}")
            module.setdefault("interval", None)

            options = parse_module_options(module, self.py3)
            if options:
                module_options[module["name"]] = options

            if interval and module["interval"] and module["interval"] < interval:
                raise Exception(
                    f"module '{module['name']}' (interval={module['interval']}) "
                    f"cannot be lower than i3status (interval={interval})"
                )

        self._write_i3status_config()
        self.i3status_command = ["i3status", "-c", self.tmpfile.name]
        self.error = None
        self.process = None
        self.running = True
        self.output = []
        self.line = ""

        self.runtime = {
            "cache": {},
            "clicks": {},
            "module_options": module_options,
            "name": {"disk_info": "disk"},
        }
        self.t = Thread(target=self._start_loop)
        self.t.daemon = True
        self.t.start()

    def _write_i3status_config(self):
        def _quote(value):
            escaped = str(value).replace("\\", "\\\\").replace('"', '\\"')
            return f'"{escaped}"'

        def _format(value):
            if isinstance(value, bool):
                return f"{value}".lower()
            if isinstance(value, (int, float)):
                return f"{value}"
            return _quote(value)

        for name in ("bad", "degraded", "good"):
            color = getattr(self.py3, f"COLOR_{name.upper()}")
            if self.py3.is_color(color):
                self.general.setdefault(f"color_{name}", color)

        markup = self.py3.get_config("module.markup")
        if markup:
            self.general.setdefault("markup", markup)

        lines = []
        excluded = ("name", "format_module", "interval")
        self.general.update({"output_format": "i3bar"})

        lines.append("general {\n")
        for k, v in self.general.items():
            lines.append(f"    {k} = {_format(v)}\n")
        lines.append("}\n\n")
        for module in self.modules:
            lines.append(f"order += {_quote(module['name'])}\n")
            settings = {k: v for k, v in module.items() if k not in excluded}
            if not settings:
                continue
            lines.append(f'{module["name"]} {{\n')
            for k, v in settings.items():
                lines.append(f"    {k} = {_format(v)}\n")
            lines.append("}\n\n")

        # fmt: off
        try:
            # python 3.12+
            self.tmpfile = NamedTemporaryFile(mode="w", encoding="utf-8", prefix="py3status-i3status_",
                suffix=".conf", delete_on_close=False)
        except TypeError:
            self.tmpfile = NamedTemporaryFile(mode="w", encoding="utf-8", prefix="py3status-i3status_",
                suffix=".conf", delete=False)
        # fmt: on
        self.tmpfile.write("".join(lines))
        self.tmpfile.close()

    def _start_loop(self):
        try:
            self.process = Popen(
                self.i3status_command,
                stdout=PIPE,
                stderr=STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.py3.log(f"config file: {self.tmpfile.name}")
            while self.running:
                line = self.process.stdout.readline()
                # check eof before stripping so i3bar protocol
                # lines do not look like process exit
                if not line:
                    with suppress(TimeoutExpired):
                        self.process.wait(timeout=0.1)
                    if self.running:
                        self._set_error(self.line)
                    break
                # i3status emits i3bar JSON updates
                # with ',' after the opening '['
                line = line.strip("\n,")
                if line in ["", "[", "]"]:
                    continue
                try:
                    items = json.loads(line)
                except ValueError:
                    self.line = line
                    continue
                if not isinstance(items, list):
                    continue
                self.line = ""
                # refresh when i3status changes
                changed = self.output != items
                if changed:
                    self.output = items
                    self.py3.update()
        except Exception as err:
            if self.running:
                self._set_error(err)
        finally:
            self._cleanup()

    def _find_module(self, item):
        key = (
            self.runtime["name"].get(item.get("name"), item.get("name")),
            item.get("instance"),
        )
        try:
            return self.runtime["cache"][key]
        except KeyError:
            pass

        matches = []
        runtime_name, runtime_instance = key
        runtime = {"key": key, "time": 0, "output": None}

        for module in self.modules:
            name, _, instance = module["name"].partition(" ")
            instance = instance or None  # i3status omits 'instance' entirely when unset
            name = self.runtime["name"].get(name, name)
            if name != runtime_name:
                continue
            if instance == runtime_instance:
                runtime["module"] = module
                self.runtime["cache"][key] = runtime
                return runtime
            matches.append(module)

        if len(matches) == 1:
            runtime["module"] = matches[0]
            self.runtime["cache"][key] = runtime
            return runtime

        module_name = " ".join(filter(None, key))
        message = f"unable to match module '{module_name}'"
        self._set_error(message)
        return None

    def _format_modules(self):
        now = monotonic()
        new_modules = []

        for item in self.output:
            if not item.get("full_text"):
                continue
            runtime = self._find_module(item)
            if not runtime:
                continue

            module = runtime["module"]
            interval = module["interval"]

            if runtime["output"] is None or interval is None or now - runtime["time"] >= interval:
                if interval and runtime["output"] is not None:
                    module_name = " ".join(filter(None, runtime["key"]))
                    message = f"refreshing '{module_name}' (interval={interval})"
                    self.py3.log(message)

                item = item.copy()
                item.pop("name")
                item.pop("instance", None)

                options = self.runtime["module_options"].get(module["name"])
                output = self.py3.safe_format(
                    module["format_module"],
                    {"output": item},
                    force_composite=needs_composite(options),
                )
                apply_module_options(output, options, module["name"], self.runtime["clicks"])
                runtime["output"] = output
                runtime["time"] = now

            new_modules.append(runtime["output"])

        return new_modules

    def _set_error(self, error):
        error = str(error).strip().removeprefix("i3status").strip(" .:")
        if not error:
            error = "stopped unexpectedly"
        self.error = error
        self.py3.log(self.error, self.py3.LOG_ERROR)

    def _cleanup(self):
        self.running = False
        if self.process and self.process.poll() is None:
            self.process.terminate()
        with suppress(FileNotFoundError):
            Path(self.tmpfile.name).unlink()
        self.py3.update()

    def i3status(self):
        if self.error:
            self.py3.error(self.error, self.py3.CACHE_FOREVER)

        format_module = self.py3.safe_join(self.format_module_separator, self._format_modules())

        return {
            "cached_until": self.py3.CACHE_FOREVER,
            "full_text": self.py3.safe_format(self.format, {"format_module": format_module}),
        }

    def kill(self):
        self._cleanup()

    def on_click(self, event):
        dispatch_click(self.py3, self.runtime["clicks"], event)


if __name__ == "__main__":
    """
    Run module in test mode.
    """
    from py3status.module_test import module_test

    config = {
        "modules": [
            {"name": "ipv6", "format_up": "IPv6 %ip", "format_down": ""},
            {"name": "wireless _first_", "format_up": "WIFI %ip", "format_down": ""},
            {"name": "ethernet _first_", "format_up": "ETH %ip", "format_down": ""},
            {"name": "disk /", "format": "USED_DISK %used"},
            {"name": "memory", "format": "USED_MEM %used"},
            {"name": "battery all", "format": "BAT %status", "format_down": "", "status_bat": ""},
            {"name": "load", "format": "LOAD %1min"},
            {"name": "tztime local", "format": "TIME %T"},
            {"name": "cpu_temperature 0", "format": "CPU_TEMP %degrees°C"},
        ],
        "format_module_separator": r"\?color=#666&show \|",
    }
    module_test(Py3status, config=config)
