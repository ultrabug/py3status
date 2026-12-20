# Writing py3status modules

Writing custom modules for py3status is as easy as declaring a Python class.

## Importing custom modules

py3status looks for custom modules in several configuration directories, including
the standard XDG configuration directory and locations used by i3 and i3status:
```text
{{ module_search_paths() }}
```
You can include custom module path too with
`py3status -i` in your config.


## Example 1: The basics - Hello World!

Now let's start by looking at a simple example.

Here we start with the most basic module that just outputs a static
string to the status bar.

```python
"""
Example module that says 'Hello World!'

This demonstrates how to produce a simple custom module.
"""


class Py3status:

    def hello_world(self):
        return {
            'full_text': 'Hello World!',
            'cached_until': self.py3.CACHE_FOREVER
        }
```

### Running the example

Save the file as `hello_world.py` in one of the
[module search paths](#importing-custom-modules).

You need to tell py3status about your new module, so in your config
add:

```py3status
order += "hello_world"
```

Then restart i3 by pressing `Mod` + `Shift` + `R`. Your new module
should now show up in the status bar.

### How does it work?

The `Py3status` class tells py3status that this is a module. The module
gets loaded. py3status then calls the public method that the class
contains to get a response. In our example, it is `hello_world()`.
Read more here: [module methods](#module-methods).

### The response

The response that a method returns must be a python `dict`. This
example uses two keys; see [outputs](#outputs) for all of them.

#### full_text

This is the text that will be displayed in the status bar.

#### cached_until

This tells py3status how long your response stays valid before it
re-runs the method. Our response never needs updating, so we use the
special `self.py3.CACHE_FOREVER` constant.

#### self.py3

This is a special object that gets injected into py3status modules. It
helps provide functionality for the module, such as the `CACHE_FOREVER`
constant. Read more about the [py3](py3-reference.md).

## Example 2: Configuration parameters

Allow users to supply configuration to a module.

```python
"""
Example module that says 'Hello World!' that can be customised.

This demonstrates how to use configuration parameters.

Configuration parameters:
    format: Display format (default 'Hello World!')
"""


class Py3status:

    format = 'Hello World!'

    def hello_world(self):
        return {
            'full_text': self.format,
            'cached_until': self.py3.CACHE_FOREVER
        }
```

This module still outputs `'Hello World!'` as before but now you can
customise the output in your config, for example to show the text in
French.

```py3status
hello_world {
    format = 'Bonjour tout le monde!'
}
```

In your module `self.format` will have been set to the value supplied in
the config.

## Example 3: Click events

Catch click events and perform an action.

```python
"""
Example module that handles events

This demonstrates how to use events.
"""


class Py3status:

    def post_config_hook(self):
        self.full_text = 'Click me'

    def click_info(self):
        return {
            'full_text': self.full_text,
            'cached_until': self.py3.CACHE_FOREVER
        }

    def on_click(self, event):
        """
        event will be a dict like
        {'y': 13, 'x': 1737, 'button': 1, 'name': 'example', 'instance': 'first'}
        """
        button = event['button']
        # update our output (self.full_text)
        format_string = 'You pressed button {button}'
        data = {'button': button}
        self.full_text = self.py3.safe_format(format_string, data)
        # Our module's update method will get called automatically.
```

The `on_click` method of a module is special and will get called when
the module is clicked on. Its `event` is i3bar's click event, eg the
`button`, the click position and any `modifiers`, plus the `index` of
the part clicked in a [composite](#composites). A module only gets
events for its own clicks, so generally we only care about the button.

`post_config_hook()` runs once the config parameters are set, before the
first update, so it's the place to set up a module's state.

We use the `safe_format()` method of `py3` for formatting. Read more about the [py3](py3-reference.md).

## Example 4: Status string placeholders

Status string placeholders allow us to add information to formats.

```python
"""
Example module that demonstrates status string placeholders

Configuration parameters:
    format: Initial format to use
        (default 'Click me')
    format_clicked: Display format to use when we are clicked
        (default 'You pressed button {button}')

Format placeholders:
    {button} The button that was pressed
"""


class Py3status:
    format = 'Click me'
    format_clicked = 'You pressed button {button}'

    def post_config_hook(self):
        self.button = None

    def click_info(self):
        if self.button:
            data = {'button': self.button}
            full_text = self.py3.safe_format(self.format_clicked, data)
        else:
            full_text = self.format

        return {
            'full_text': full_text,
            'cached_until': self.py3.CACHE_FOREVER
        }

    def on_click(self, event):
        """
        event will be a dict like
        {'y': 13, 'x': 1737, 'button': 1, 'name': 'example', 'instance': 'first'}
        """
        self.button = event['button']
        # Our module's update method will get called automatically.
```

This works just like the previous example but can now be customised.
The following example assumes that our module has been saved as
`click_info.py`.

```py3status
click_info {
    format = "Cliquez ici"
    format_clicked = "Vous avez appuyé sur le bouton {button}"
}
```

## Example 5: Using color constants

`self.py3` in our module has color constants that we can access, these
allow the user to set colors easily in their config.

```python
"""
Example module that uses colors.

We generate a random number between 0 and 9 and color it depending on
its value. Clicking on the module will update it and a new number will be
chosen.

Configuration parameters:
    format: Initial format to use
        (default 'Number {number}')

Format placeholders:
    {number} Our random number

Color options:
    color_high: number is 5 or higher
    color_low: number is less than 5
"""

from random import randint


class Py3status:
    format = 'Number {number}'

    def random(self):
        number = randint(0, 9)
        full_text = self.py3.safe_format(self.format, {'number': number})

        if number < 5:
            color = self.py3.COLOR_LOW
        else:
            color = self.py3.COLOR_HIGH

        return {
            'full_text': full_text,
            'color': color,
            'cached_until': self.py3.CACHE_FOREVER
        }

    def on_click(self, event):
        # by defining on_click pressing any mouse button will refresh the
        # module.
        pass
```

The colors can be set in the config in the module or its container or in
the general section. The following example assumes that our module has
been saved as `number.py`. Although the constants are capitalized, they
are defined in the config in lower case.

```py3status
number {
    color_high = '#FF0000'
    color_low = '#00FF00'
}
```

## Module methods

py3status will call a method in a module to provide output to the i3bar.
Methods that have names starting with an underscore will not be used in
this way. Any methods defined as static methods will also not be used.
A module must have only one such update method.

### Outputs

The update method should return a response dict:

```python
{
    'full_text': "This text will be displayed",
    'cached_until': self.py3.time_in(60),  # update again in 60 seconds
}
```

| Key | What it does |
|-----|--------------|
| `full_text` | the text shown on the bar |
| `composite` | several parts instead of `full_text`, see [composites](#composites) |
| `cached_until` | when to run the update method again, as a `time.monotonic()` value |
| `color` | the color of the text |
| `index` | identifies a composite part in click events |
| `separator` | `False` to draw no separator after the module |
| `urgent` | `True` to show the module as urgent |

Use `self.py3.time_in()` to compute `cached_until`, or
`self.py3.CACHE_FOREVER` to never expire. If it is omitted, the output
is cached for `cache_timeout` seconds (default
`{{ cache_timeout_default() }}`, set with the `-t, --timeout` option when
running py3status).

### Special methods

| Method | When py3status calls it |
|--------|-------------------------|
| `post_config_hook()` | once, after the config parameters are set and before the first update |
| `on_click(event)` | when the module is clicked |
| `kill()` | just before the module is destroyed |

### Method order

Modules submitted to py3status should define methods in this order: optional
`post_config_hook()`, optional private helper methods, required module method named
after the file, optional `kill()`, and optional `on_click()`.

For example, a module named `my_module.py` that defines every optional method
should use this layout:

```python
class Py3status:
    def post_config_hook(self):
        ...

    def _get_data(self):
        ...

    def my_module(self):
        ...

    def kill(self):
        ...

    def on_click(self, event):
        ...
```

## Composites

Whilst most modules return a simple response eg:

```python
{
    'full_text': <some text>,
    'cached_until': <cache time>,
}
```

Sometimes it is useful to provide a more complex, composite response. A
composite is made up of more than one simple response which allows for
example a response that has multiple colors. Different parts of the
response can also be differentiated between when a click event occurs
and so allow clicking on different parts of the response to have
different outcomes. The different parts of the composite will not have
separators between them in the output so they will appear as a single
module to the user.

The format of a composite is as follows:

```python
{
    'cached_until': <cache time>,
    'composite': [
        {
            'full_text': <some text>,
        },
        {
            'full_text': <some more text>,
            'index': <some index>
        },
    ]
}
```

The `index` key in the response is used to identify the individual block
and when the modules `on_click()` method is called the event will
include this. Supplied index values should be strings. If no index is
given then it will have an integer value indicating its position in the
composite.

## Module data storage

py3status allows modules to maintain state through the use of the
storage functions of the Py3 helper.

Currently bool, int, float, None, strings, dicts, lists, datetimes etc
are supported. Basically anything that can be pickled. We do our best to
ensure that the resulting pickles remain readable across py3status
updates where practical. The storage functions return `None` when
storage isn't available; see the `storage_*` methods in the
[Py3 API reference](py3-reference.md).

Example:

```python
def module_function(self):
    # set some storage
    self.py3.storage_set('my_key', value)
    # get the value or None if key not present
    value = self.py3.storage_get('my_key')
```

## Module documentation

All contributed modules should have correct documentation. A module's
docstring is used to generate its entry on the
[available modules](modules.md) page, and `py3-cmd list --full`.

It starts with a single line summary, a blank line, and a longer
description. Then come these sections, in this order, each one only if
the module needs it:

| Section | What it lists |
|---------|---------------|
| `Configuration parameters:` | every user-settable parameter, alphabetically, with its default in parentheses, eg `(default 7)` |
| `Control placeholders:` | boolean placeholders meant for `\?if=` conditions |
| `Format placeholders:` | every placeholder and what it shows, alphabetically |
| `Color options:` | every color option the module uses, alphabetically |
| `Color thresholds:` | placeholders that can be colored by [thresholds](configuration.md#configuring-thresholds) |
| `Requires:` | command line tools, Python libraries etc the module needs |
| `Notes:`, `Warnings:`, `Tips:`, ... | plural headers of admonition types, shown as a box |
| `Examples:` | example configs, in a ` ```py3status ` fence |
| `@author`, `@license`, `@source` | who wrote it, its license, where it came from |
| `SAMPLE OUTPUT` | output to draw the module's screenshots from (not shown as text) |

Here is an example of a docstring.

````python
"""
Single line summary

Longer description of the module.  This should help users understand the
modules purpose.

Configuration parameters:
    parameter: Explanation of this parameter (default <value>)
    parameter_other: This parameter has a longer explanation that continues
        onto a second line so it is indented.
        (default <value>)

Format placeholders:
    {info} Description of the placeholder

Color options:
    color_meaning: what this signifies, defaults to color_good
    color_meaning2: what this signifies

Requires:
    program: Information about the program
    python_lib: Information on the library

Examples:
```py3status
module {
    parameter = "Example"
    parameter_other = 7
}
```

@author <author>
@license <license>

SAMPLE OUTPUT
{'full_text': 'Example output'}
"""
````

## Deprecation of configuration parameters

Sometimes it is necessary to deprecate configuration parameters. Modules
are able to specify information about deprecation so that it can be done
automatically. Deprecation information is specified in the Meta class of
a py3status module using the deprecated attribute. The following types
of deprecation are supported.

The deprecation types will be performed in the order here.

**rename**

The parameter has been renamed. We will update the configuration to use
the new name.

```python
class Py3status:

    class Meta:

        deprecated = {
            'rename': [
                {
                    'param': 'format_available',  # parameter name to be renamed
                    'new': 'icon_available',   # the parameter that will get the value
                    'msg': 'obsolete parameter use `icon_available`',  # message
                },
            ],
        }
```

**format_fix_unnamed_param**

Some formats used `{}` as a placeholder this needs to be updated to a
named placeholder eg `{value}`.

```python
class Py3status:

    class Meta:

        deprecated = {
            'format_fix_unnamed_param': [
                {
                    'param': 'format',  # parameter to be changed
                    'placeholder': 'percent',  # the place holder to use
                    'msg': '{} should not be used in format use `{percent}`',  # message
                },
            ],
        }
```

**rename_placeholder**

We can use this to rename placeholders in format strings

```python
class Py3status:

    class Meta:

        deprecated = {
            'rename_placeholder': [
                {
                    'placeholder': 'cpu',  # old placeholder name
                    'new': 'cpu_usage',  # new placeholder name
                    'format_strings': ['format'],  # config settings to update
                },
            ],
        }
```

**update_placeholder_format**

This allows us to update the format of a placeholder in format strings.
The key value pairs {placeholder: format} can be supplied as a dict in
`placeholder_formats` or the dict can be provided by `function` the
function will be called with the current config and must return a dict.
If both are supplied then `placeholder_formats` will be updated using
the dict supplied by the function.

```python
class Py3status:

    class Meta:

        deprecated = {
            'update_placeholder_format': [
                {
                    'function': update_placeholder_format,  # function returning dict
                    'placeholder_formats': {   # dict of placeholder:format
                        'cpu_usage': ':.2f',
                    },
                    'format_strings': ['format'],  # config settings to update
                }
            ],
        }
```

**substitute_by_value**

This allows one configuration parameter to set the value of another.

```python
class Py3status:

    class Meta:

        deprecated = {
            'substitute_by_value': [
                {
                    'param': 'mode',  # parameter to be checked for substitution
                    'value': 'ascii_bar',  # value that will trigger the substitution
                    'substitute': {
                        'param': 'format',  # parameter to be updated
                        'value': '{ascii_bar}',  # the value that will be set
                    },
                    'msg': 'obsolete parameter use `format = "{ascii_bar}"`',  #message
                },
            ],
        }
```

**function**

For more complex substitutions a function can be defined that will be
called with the config as a parameter. This function must return a dict
of key value pairs of parameters to update

```python
class Py3status:

    class Meta:

        # Create a function to be called
        def deprecate_function(config):
            # This function must return a dict
            return {'thresholds': [
                        (0, 'bad'),
                        (config.get('threshold_bad', 20), 'degraded'),
                        (config.get('threshold_degraded', 50), 'good'),
                    ],
            }

        deprecated = {
            'function': [
                {
                    'function': deprecate_function,  # function to be called
                },
            ],
        }
```

**remove**

The parameters will be removed.

```python
class Py3status:

    class Meta:

        deprecated = {
            'remove': [
                {
                    'param': 'threshold_bad',  # name of parameter to remove
                    'msg': 'obsolete set using thresholds parameter',  #message
                },
            ],
        }
```

## Updating of configuration parameters

Sometimes it is necessary to update configuration parameters. Modules
are able to specify information about updates so that it can be done
automatically. Config updating information is specified in the Meta
class of a py3status module using the update_config attribute. The
following types of updates are supported.

**update_placeholder_format**

This allows us to update the format of a placeholder in format strings.
The key value pairs {placeholder: format} can be supplied as a dict in
`placeholder_formats` or the dict can be provided by `function` the
function will be called with the current config and must return a dict.
If both are supplied then `placeholder_formats` will be updated using
the dict supplied by the function.

This is similar to the deprecation method but is to allow default
formatting of placeholders to be set.

In a module like sysdata we have placeholders eg `{cpu_usage}` this ends
up having a value something like `20.542317173377157` which is strange
as the value to use but gives the user the ability to have as much
precision as they want. A module writer may decide that they want this
displayed as `20.54` so `{cpu_usage:.2f}` would do this. Having a
default format containing that just looks long/silly and the user
setting a custom format just wants to do `format = 'CPU: {cpu_usage}%'`
and get expected results ie not the full precision. If they don't like
the default formatting of the number they could still do format = 'CPU:
{cpu_usage:d}%' etc.

So using this allows sensible defaults formatting and allows simple
placeholders for user configurations.
```python
class Py3status:

    class Meta:

        update_config = {
            'update_placeholder_format': [
                {
                    'placeholder_formats': {   # dict of placeholder:format
                        'cpu_usage': ':.2f',
                    },
                    'format_strings': ['format'],  # config settings to update
                }
            ],
        }
```

## Module testing

Each module should be able to run independently for testing purposes.
This is simply done by adding the following code to the bottom of your
module.
```python
if __name__ == "__main__":
    """
    Run module in test mode.
    """
    from py3status.module_test import module_test
    module_test(Py3status)
```

If a specific config should be provided for the module test, this can be
done as follows.
```python
if __name__ == "__main__":
    """
    Run module in test mode.
    """
    config = {
        'always_show': True,
    }
    from py3status.module_test import module_test
    module_test(Py3status, config=config)
```

Such modules can then be tested independently by running
`python /path/to/module.py`.
```bash
$ python loadavg.py
[{'full_text': 'Loadavg ', 'separator': False,
'separator_block_width': 0, 'cached_until': 1538755796.0},
{'full_text': '1.87 1.73 1.87', 'color': '#9DD7FB'}]
^C
```

We also can produce an output similar to i3bar output in terminal with
`python /path/to/module.py --term`.
```bash
$ python loadavg.py --term
Loadavg 1.41 1.61 1.82
Loadavg 1.41 1.61 1.82
Loadavg 1.41 1.61 1.82
^C
```

## Logging

Log from a module with `self.py3.log()`. Messages go to the module's own
logger, `py3status.modules.<name>`:

```python
self.py3.log("token expired, asking for a new one")
self.py3.log(f"got {len(items)} items", level="debug")
```

Users see `info` and above in syslog by default, and `debug` with
`--debug`. To debug one module without the noise of the others, see
[logging](configuration.md#logging).

## Publishing custom modules on PyPI

You can share your custom modules and make them available for py3status
users even if they are not directly part of py3status main project!

All you have to do is to package your module and publish it to PyPI.

py3status finds custom modules installed in the same Python environment
through the `py3status` entry point group. Declare one in your package's
`pyproject.toml`:

```toml
[project.entry-points.py3status]
module_name = "package_name.py3status_module_name"
```

The entry point's name, `module_name` here, is the name you use for the
module in your py3status config. Older packages that still use `setup.py`
declare the same thing there:

```python
setup(
    entry_points={"py3status": ["module_name = package_name.py3status_module_name"]},
)
```

The pewpew module is a small example of a packaged module:
<https://github.com/obestwalter/py3status-pewpew>

We will gladly add an optional dependency (an "extra") to py3status
pointing to your module, so that users can install it along with
py3status. Just open an issue to request this or propose a PR.

/// note
To clearly identify your py3status package and for others to discover it easily,
it is recommended to name the PyPI package `py3status-<your module name>`.
///
