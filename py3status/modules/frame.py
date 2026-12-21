"""
Group modules and treat them as a single one.

This can be useful for example when adding modules to a group and you wish two
modules to be shown at the same time.

By adding the `{button}` placeholder in the format you can enable a toggle
button to hide or show the content.

Configuration parameters:
    button_toggle: Button used to toggle if one in format.
        Setting to None disables (default 1)
    format: Display format to use (default '{output}')
    format_button_closed: Format for the button when frame open (default '+')
    format_button_open: Format for the button when frame closed (default '-')
    format_module: display format for each module (default '{output}')
    format_module_separator: show separator if more than one (default True)
    open: If button then the frame can be set to be open or close
        (default True)

Format placeholders:
    {button} If used a button will be used that can be clicked to hide/show
        the contents of the frame.
    {output} The output of the modules in the frame, each formatted with
        format_module

format_module placeholders:
    {name} The module name, eg tztime
    {instance} The module instance, eg la
    {output} The output of the module

Examples:
```
# A frame showing times in different cities.
# We also have a button to hide/show the content
frame time {
    format = '{output}{button}'
    format_module_separator = ' '  # have space instead of usual i3bar separator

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

# Label each module with its instance
frame time {
    format_module = '[\\?color=darkgray {instance} ]{output}'

    tztime la {
        format = "%H:%M"
        timezone = "America/Los_Angeles"
    }
    tztime ny {
        format = "%H:%M"
        timezone = "America/New_York"
    }
}

# Define a group which shows volume and battery info or the current time.
# The frame, volume_status and battery_level modules are named to prevent
# them clashing with any other defined modules of the same type.
group {
    frame {
        volume_status {}
        battery_level {}
    }
    time {}
}
```

@author tobes

SAMPLE OUTPUT
[
    {'full_text': u'module 1', 'separator': True},
    {'full_text': u'module 2', 'separator': True},
    {'full_text': u'module 3', 'separator': True},
    {'full_text': u'-', 'separator': True}
]

closed
{'full_text': u'+'}

"""


class Py3status:
    """ """

    # available configuration parameters
    button_toggle = 1
    format = "{output}"
    format_button_closed = "+"
    format_button_open = "-"
    format_module = "{output}"
    format_module_separator = True
    open = True

    class Meta:
        container = True
        deprecated = {
            "rename": [
                {
                    "param": "format_separator",
                    "new": "format_module_separator",
                    "msg": "obsolete parameter use `format_module_separator`",
                }
            ]
        }

    def post_config_hook(self):
        # migrate separator config
        if self.format_module_separator is None:
            self.format_module_separator = True
        self.urgent = False
        if not self.py3.format_contains(self.format, "button"):
            self.open = True
        self.py3.register_function("urgent_function", self._urgent_function)

    def _urgent_function(self, module_list):
        self.urgent = True

    def frame(self):
        if not self.items:
            return {"full_text": "", "cached_until": self.py3.CACHE_FOREVER}

        # get the child modules output.
        new_output = []
        for item in self.items:
            name, _, instance = item.partition(" ")
            output = self.py3.composite_create(self.py3.get_output(item))
            module = {"name": name, "instance": instance, "output": output}
            new_output.append(self.py3.safe_format(self.format_module, module))
        output = self.py3.safe_join(self.format_module_separator, new_output)
        if self.open:
            urgent = False
        else:
            urgent = self.urgent

        if self.py3.format_contains(self.format, "button"):
            if self.open:
                format_control = self.format_button_open
            else:
                format_control = self.format_button_closed

            button = {"full_text": format_control, "index": "button"}
        else:
            button = None

        composites = {
            "output": self.py3.composite_create(output if self.open else []),
            "button": self.py3.composite_create(button),
        }
        response = {
            "cached_until": self.py3.CACHE_FOREVER,
            "full_text": self.py3.safe_format(self.format, composites),
        }

        if urgent:
            response["urgent"] = urgent

        return response

    def on_click(self, event):
        """
        Switch the displayed module or pass the event on to the active module
        """
        if event["button"] == self.button_toggle:
            # we only toggle if button was used
            if event.get("index") == "button" and self.py3.is_my_event(event):
                self.urgent = False
                self.open = not self.open


if __name__ == "__main__":
    """
    Run module in test mode.
    """
    from py3status.module_test import module_test

    module_test(Py3status)
