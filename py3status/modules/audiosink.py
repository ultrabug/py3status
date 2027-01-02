r"""
Display and toggle default audiosink.

Configuration parameters:
    display_name_mapping: dictionary mapping devices names to display names
        (default {})
    format: display format for this module
        (default '{name}')
    sinks_to_ignore: list of devices names to ignore
        (default [])

Format placeholders:
    {name} sink name, eg Dock

Requires:
    pactl: control a running PulseAudio or PipeWire sound server

Examples:
```
audiosink {
    display_name_mapping = {"Family 17h/19h HD Audio Controller Analog Stereo": "Int", "ThinkPad Dock USB Audio Analog Stereo": "Dock"}
    format = "{name}"
    sinks_to_ignore = ["Renoir Radeon High Definition Audio Controller Digital Stereo (HDMI)"]
}
```

@author Jens Brandt <py3status@brandt-george.de>
@license BSD

SAMPLE OUTPUT
{'full_text': 'Dock'}

int
{'full_text': 'Int'}
"""

import os
import re
from select import select
from subprocess import DEVNULL, PIPE, Popen
from threading import Thread
from time import sleep

STRING_NOT_INSTALLED = "not installed"


class Py3status:
    # available configuration parameters
    display_name_mapping = {}
    format = "{name}"
    sinks_to_ignore = []

    class Meta:
        deprecated = {
            "remove": [
                {"param": "cache_timeout", "msg": "obsolete parameter, updates on changes"},
            ],
            "rename_placeholder": [
                {
                    "placeholder": "audiosink",
                    "new": "name",
                    "format_strings": ["format"],
                }
            ],
        }

    def post_config_hook(self):
        if not self.py3.check_commands("pactl"):
            raise Exception(STRING_NOT_INSTALLED)

        self.killed = False
        self.process = None
        Thread(target=self._monitor, daemon=True).start()

    def _monitor(self):
        env = {**os.environ, "LC_ALL": "C", "LANGUAGE": "C"}
        while not self.killed:
            self.process = Popen(["pactl", "subscribe"], stdout=PIPE, stderr=DEVNULL, env=env)
            # it doesn't say when it is listening, so update once after it
            # started, on the first change or after a second
            select([self.process.stdout], [], [], 1)
            self.py3.update()
            while events := os.read(self.process.stdout.fileno(), 65536):
                # skip other events, running pactl makes new ones too
                if b" on sink #" in events or b" on server #" in events:
                    self.py3.update()
                # changes come in bursts
                sleep(0.1)
            # it stopped, start it again
            sleep(1)

    def _get_display_name(self, name):
        if name in self.display_name_mapping:
            return self.display_name_mapping[name]
        return name

    # returns list of (not ignored) audiosinks
    # each audiosink is given by the dictionary keys:
    # - id: sink name used by pactl
    # - name: device name
    # - display_name: display name as given by display_name_mapping
    # - is_active: boolean, if the device is currently the default output device
    def _get_state(self):
        # not using `pactl --format=json`, it prints names with non-ASCII characters as (null)
        sinks = self.py3.command_output(["pactl", "list", "sinks"])
        default_sink = self.py3.command_output(["pactl", "get-default-sink"]).strip()
        state = [
            {
                "id": sink_id,
                "name": name,
                "display_name": self._get_display_name(name),
                "is_active": sink_id == default_sink,
            }
            for sink_id, name in re.findall(r"^\tName: (.*)\n\tDescription: (.*)$", sinks, re.M)
        ]
        # filter for not ignored (or active) devices
        return [x for x in state if x["is_active"] or x["name"] not in self.sinks_to_ignore]

    def _get_active_name(self, state):
        return next((s["display_name"] for s in state if s["is_active"]), "")

    # activates the next devices following the first currently active device
    def _toggle(self, state):
        for i in range(len(state)):
            if state[i]["is_active"]:
                sink_id = state[(i + 1) % len(state)]["id"]
                self.py3.command_run(["pactl", "set-default-sink", sink_id])
                return

    def audiosink(self):
        name = self._get_active_name(self._get_state())
        return {
            "cached_until": self.py3.CACHE_FOREVER,
            "full_text": self.py3.safe_format(self.format, {"name": name}),
        }

    def kill(self):
        self.killed = True
        self.process.kill()

    def on_click(self, event):
        button = event["button"]
        if button == 1:
            self._toggle(self._get_state())


if __name__ == "__main__":
    """
    Run module in test mode.
    """
    from py3status.module_test import module_test

    module_test(Py3status)
