"""
Give entries in the i3status wrapper module's `modules` list
(py3status/modules/i3status.py) the same universal module options a real
top-level module gets for free from Module.set_module_options()/
process_composite() - on_click, min_length/position, background/border*,
markup, resources, color, urgent_*/allow_urgent, min_width, align,
separator/separator_block_width.

A wrapped entry is just a dict inside another module's `modules` list,
not a module the core module-loading machinery ever sees directly, so it
can't pick these options up on its own; this mirrors that logic, scoped
per entry instead of per top-level module.
"""

from fnmatch import fnmatch
from random import randint

from py3status.constants import MARKUP_LANGUAGES

POSITIONS = ("left", "center", "right")
BORDER_SIDES = ("top", "right", "bottom", "left")


def resolve_resources(module, py3):
    """
    Pop a 'resources' key (a list of (key, xrdb_pattern, fallback)
    3-tuples, same shape as core's own top-level `resources` option) and
    resolve each against the running Xresources database, setting the
    resolved (or fallback) value directly on the module dict - before
    any other key is parsed, since a resource can target any of them.
    """
    resources = module.pop("resources", None)
    if not resources:
        return

    valid = isinstance(resources, list) and all(
        isinstance(entry, (list, tuple)) and len(entry) == 3 for entry in resources
    )
    if not valid:
        raise Exception(f"module '{module['name']}': resources must be a list of 3-tuples")

    xresources = py3._py3_wrapper.config.get("resources") or {}
    for key, pattern, fallback in resources:
        value = fallback
        for setting, resolved in xresources.items():
            if fnmatch(setting, pattern):
                value = resolved
                break
        module[key] = value


def parse_module_options(module, py3):
    """
    Pop and validate on_click/min_length/position/background/border*/
    markup keys from a module config dict. Returns a dict of parsed
    options, or None if none were configured for this module.
    """
    resolve_resources(module, py3)
    options = {}

    clicks = {}
    # list(module) since we pop matched keys below while iterating
    for key in list(module):
        if not key.startswith("on_click"):
            continue
        try:
            button = key.split()[1]
            if int(button) not in range(1, 20):
                raise ValueError
        except (IndexError, ValueError):
            raise Exception(f"module '{module['name']}': invalid '{key}', button not in range 1-19")
        clicks[button] = module.pop(key)
    if clicks:
        options["clicks"] = clicks

    min_length = module.pop("min_length", None)
    position = module.pop("position", "left")
    if min_length is not None:
        if not isinstance(min_length, int):
            raise Exception(f"module '{module['name']}': min_length must be an int")
        if position not in POSITIONS:
            raise Exception(f"module '{module['name']}': position must be one of {POSITIONS}")
        options["min_length"] = min_length
        options["position"] = position
        options["random"] = randint(0, 1)

    background = module.pop("background", None)
    if background is not None:
        color = py3._get_color(background)
        if not color:
            raise Exception(f"module '{module['name']}': invalid background color")
        options["background"] = color

    border = module.pop("border", None)
    border_sides = {side: module.pop(f"border_{side}", None) for side in BORDER_SIDES}
    if border is not None:
        color = py3._get_color(border)
        if not color:
            raise Exception(f"module '{module['name']}': invalid border color")
        options["border"] = color
        # default width of 1, matching i3bar-gaps' own default
        for side, value in border_sides.items():
            options[f"border_{side}"] = 1 if value is None else value
    elif any(value is not None for value in border_sides.values()):
        raise Exception(f"module '{module['name']}': border_<side> set without border")

    markup = module.pop("markup", None)
    if markup is not None:
        if markup not in MARKUP_LANGUAGES:
            raise Exception(f"module '{module['name']}': markup must be one of {MARKUP_LANGUAGES}")
        options["markup"] = markup

    color = module.pop("color", None)
    if color is not None:
        resolved = py3._get_color(color)
        if not resolved:
            raise Exception(f"module '{module['name']}': invalid color")
        options["color"] = resolved

    allow_urgent = module.pop("allow_urgent", True)
    if not allow_urgent:
        options["allow_urgent"] = False

    urgent_background = module.pop("urgent_background", None)
    urgent_border = module.pop("urgent_border", None)
    urgent_border_sides = {side: module.pop(f"urgent_border_{side}", None) for side in BORDER_SIDES}
    urgent_foreground = module.pop("urgent_foreground", None)
    if urgent_background is not None:
        resolved = py3._get_color(urgent_background)
        if not resolved:
            raise Exception(f"module '{module['name']}': invalid urgent_background color")
        options["urgent_background"] = resolved
    if urgent_border is not None:
        resolved = py3._get_color(urgent_border)
        if not resolved:
            raise Exception(f"module '{module['name']}': invalid urgent_border color")
        options["urgent_border"] = resolved
        for side, value in urgent_border_sides.items():
            options[f"urgent_border_{side}"] = 1 if value is None else value
    elif any(value is not None for value in urgent_border_sides.values()):
        raise Exception(
            f"module '{module['name']}': urgent_border_<side> set without urgent_border"
        )
    if urgent_foreground is not None:
        resolved = py3._get_color(urgent_foreground)
        if not resolved:
            raise Exception(f"module '{module['name']}': invalid urgent_foreground color")
        options["urgent_foreground"] = resolved

    for name in ("min_width", "align", "separator", "separator_block_width"):
        value = module.pop(name, None)
        if value is not None:
            options[name] = value

    return options or None


def needs_composite(options):
    """
    True if any parsed option requires per-block output (apply_module_options
    mutates individual blocks), so safe_format() must be forced to return a
    Composite instead of a plain string.
    """
    return bool(options)


def apply_module_options(output, options, index, clicks_registry):
    """
    Apply parsed options onto a module's rendered composite output.
    index identifies this module for on_click dispatch; clicks_registry
    is the runtime dict on_click() looks click commands up in.
    """
    if not output or not options:
        return

    if "markup" in options:
        for block in output:
            block["markup"] = options["markup"]

    if (
        "color" in options
        or "allow_urgent" in options
        or "urgent_background" in options
        or "urgent_border" in options
        or "urgent_foreground" in options
    ):
        last = len(output) - 1
        for block_index, block in enumerate(output):
            if "color" in options:
                block.setdefault("color", options["color"])
            if not options.get("allow_urgent", True):
                block.pop("urgent", None)
                continue
            if not block.get("urgent"):
                continue
            if "urgent_background" in options:
                block["background"] = options["urgent_background"]
            if "urgent_border" in options:
                block["border"] = options["urgent_border"]
                for side in BORDER_SIDES:
                    key = f"urgent_border_{side}"
                    if side == "left" and block_index != 0:
                        block[f"border_{side}"] = 0
                    elif side == "right" and block_index != last:
                        block[f"border_{side}"] = 0
                    else:
                        block[f"border_{side}"] = options[key]
            if "urgent_foreground" in options:
                block["color"] = options["urgent_foreground"]
            block.pop("urgent", None)

    for name in ("min_width", "align", "separator", "separator_block_width"):
        if name in options:
            output[-1][name] = options[name]

    if options.get("clicks"):
        for block_index, block in enumerate(output):
            output_index = index
            if len(output) > 1:
                output_index = f"{index} {block_index}"
            block["index"] = output_index
            clicks_registry[output_index] = options["clicks"]

    if "background" in options or "border" in options:
        last = len(output) - 1
        for block_index, block in enumerate(output):
            if "background" in options:
                block["background"] = options["background"]
            if "border" in options:
                block["border"] = options["border"]
                # only draw the outer edge on the first/last block, or
                # borders would appear between composite parts too
                for side in BORDER_SIDES:
                    key = f"border_{side}"
                    if side == "left" and block_index != 0:
                        block[key] = 0
                    elif side == "right" and block_index != last:
                        block[key] = 0
                    else:
                        block[key] = options[key]

    if "min_length" in options:
        min_length = options["min_length"]
        length = sum(len(block["full_text"]) for block in output)
        if length < min_length:
            padding = min_length // 2 - length // 2
            # can't always split the remainder evenly; when centering,
            # randomize which side gets the extra space
            offset = min_length - (padding * 2 + length)
            position = options["position"]
            if position == "center":
                left = right = " " * padding
                if options["random"]:
                    left += " " * offset
                else:
                    right += " " * offset
            elif position == "left":
                left, right = "", " " * (padding * 2 + offset)
            else:
                right, left = "", " " * (padding * 2 + offset)
            if left:
                output[0]["full_text"] = left + output[0]["full_text"]
            if right:
                output[-1]["full_text"] += right


def dispatch_click(py3, clicks_registry, event):
    """
    Route an on_click event to the wrapped entry's configured command,
    based on which composite block was clicked.
    """
    clicks = clicks_registry.get(event.get("index"), {})
    command = clicks.get(str(event["button"]))
    if command is not None:
        py3._run_config_click(event, command)
    py3.prevent_refresh()
