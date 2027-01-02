"""
The universal module options (min_width, align, separator, background,
border*, urgent_*, min_length, position, markup, allow_urgent), parsed from
any source of settings and applied onto a module's rendered blocks.

Module uses this for every module; the i3status module uses it to give
each entry of its `modules` list the very same options.
"""

from fnmatch import fnmatch
from random import randint

from py3status.constants import MARKUP_LANGUAGES, POSITIONS

BORDER_SIDES = ("top", "right", "bottom", "left")


def make_quotes(options):
    x = [f"`{x}`" for x in options]
    if len(x) > 2:
        x = [", ".join(x[:-1]), x[-1]]
    return " or ".join(x)


def resolve_resources(resources, xresources):
    """
    Resolve a `resources` list of (key, xrdb_pattern, fallback) 3-tuples
    against the Xresources settings, giving {key: value}.
    """
    if not isinstance(resources, list) or not all(
        isinstance(resource, tuple) and len(resource) == 3 for resource in resources
    ):
        raise TypeError("Invalid `resources` attribute, should be a list of 3-tuples. ")

    resolved = {}
    for key, pattern, value in resources:
        for setting in xresources:
            if fnmatch(setting, pattern):
                value = xresources[setting]
                break
        resolved[key] = value
    return resolved


class ModuleOptions:
    """
    get(name) returns a setting's value, or an object with a `none_setting`
    attribute when it is not set.
    """

    def __init__(self, get, py3):
        self.i3bar = {}
        self.gaps = {}
        self.gaps_urgent = {}
        self.py3status = {}
        self.random_int = 0

        def unset(value):
            return hasattr(value, "none_setting")

        def color(name):
            value = get(name)
            if unset(value):
                return None
            result = py3._get_color(value)
            if not result:
                raise ValueError(f"Invalid `{name}` attribute, should be a color. Got `{value}`.")
            return result

        def width(name):
            value = get(name)
            if unset(value):
                return 1
            if not isinstance(value, int):
                raise TypeError(f"Invalid `{name}` attribute, should be an int. Got `{value}`.")
            return value

        # i3bar
        min_width = get("min_width")
        if not unset(min_width):
            if not isinstance(min_width, (int, str)):
                err = "Invalid `min_width` attribute, should be an int or string. "
                err += f"Got `{min_width}`."
                raise TypeError(err)
            self.i3bar["min_width"] = min_width

            align = get("align")
            if not unset(align):
                if align not in POSITIONS:
                    err = "Invalid `align` attribute, should be "
                    err += make_quotes(POSITIONS)
                    err += f". Got `{align}`."
                    raise ValueError(err)
                self.i3bar["align"] = align

        separator = get("separator")
        # separator is a string in the general section, a boolean here
        if isinstance(separator, bool):
            self.i3bar["separator"] = separator

        separator_block_width = get("separator_block_width")
        if not unset(separator_block_width):
            if not isinstance(separator_block_width, int):
                err = "Invalid `separator_block_width` attribute, should be an int. "
                err += f"Got `{separator_block_width}`."
                raise TypeError(err)
            self.i3bar["separator_block_width"] = separator_block_width

        # i3bar_gaps
        background = color("background")
        if background:
            self.gaps["background"] = background

        border = color("border")
        if border:
            self.gaps["border"] = border
            for side in BORDER_SIDES:
                self.gaps[f"border_{side}"] = width(f"border_{side}")

        # py3status
        min_length = get("min_length")
        if not unset(min_length):
            if not isinstance(min_length, int):
                err = "Invalid `min_length` attribute, should be an int. "
                err += f"Got `{min_length}`."
                raise TypeError(err)
            self.py3status["min_length"] = min_length
            self.random_int = randint(0, 1)

            position = get("position")
            if not unset(position):
                if position not in POSITIONS:
                    err = "Invalid `position` attribute, should be "
                    err += make_quotes(POSITIONS)
                    err += f". Got `{position}`."
                    raise ValueError(err)
                self.py3status["position"] = position

        # i3bar, py3status
        markup = get("markup")
        if not unset(markup):
            if markup not in MARKUP_LANGUAGES:
                err = "Invalid `markup` attribute, should be "
                err += make_quotes(MARKUP_LANGUAGES)
                err += f". Got `{markup}`."
                raise ValueError(err)
            self.i3bar["markup"] = markup
            self.py3status["markup"] = markup

        # urgent
        allow_urgent = get("allow_urgent")
        self.allow_urgent = True if unset(allow_urgent) else allow_urgent

        urgent_background = color("urgent_background")
        if urgent_background:
            self.gaps_urgent["background"] = urgent_background

        urgent_foreground = color("urgent_foreground")
        if urgent_foreground:
            self.gaps_urgent["foreground"] = urgent_foreground

        urgent_border = color("urgent_border")
        if urgent_border:
            self.gaps_urgent["border"] = urgent_border
            for side in BORDER_SIDES:
                self.gaps_urgent[f"border_{side}"] = width(f"urgent_border_{side}")

    def process_simple(self, result):
        """
        Apply onto a single (non composite) response.
        """
        if not self.allow_urgent and "urgent" in result:
            del result["urgent"]
        result.update(self.i3bar)

    def process_composite(self, composite, color=None, urgent=False, name=None):
        """
        Apply onto the list of blocks of a composite response.
        name(index, item) gives a block its name/instance if it has none.
        """
        # set markup
        if "markup" in self.py3status:
            for item in composite:
                item["markup"] = self.py3status["markup"]

        # set universal options on last component
        composite[-1].update(self.i3bar)
        composite_length = len(composite) - 1
        for index, item in enumerate(composite):
            # validate the response
            if "full_text" not in item:
                raise KeyError('missing "full_text" key in response')
            if name and "name" not in item:
                name(index, item)
            # hide separator for all inner components unless existing
            if index != composite_length:
                if "separator" not in item:
                    item["separator"] = False
                    item["separator_block_width"] = 0
            # If a color was supplied for the composite and a composite
            # part does not supply a color, use the composite color.
            if color and "color" not in item:
                item["color"] = color
            # Remove any none color from our output
            if hasattr(item.get("color"), "none_setting"):
                del item["color"]

            # set background and border colors. set left/right border widths
            # only on first/last composites and no border width for inner
            # composites or we will see border lines between composites.
            for key, value in self.gaps.items():
                if (key == "border_left" and index != 0) or (
                    key == "border_right" and index != composite_length
                ):
                    item[key] = 0
                else:
                    item[key] = value

            # set urgent based on available user-defined settings
            if not self.allow_urgent:
                if "urgent" in item:
                    del item["urgent"]
            elif urgent:
                if self.gaps_urgent:
                    for key, value in self.gaps_urgent.items():
                        if (key == "border_left" and index != 0) or (
                            key == "border_right" and index != composite_length
                        ):
                            item[key] = 0
                        elif key == "foreground":
                            item["color"] = value
                        else:
                            item[key] = value
                    if "urgent" in item:
                        del item["urgent"]
                else:
                    item["urgent"] = urgent

        # set min_length
        if "min_length" in self.py3status:
            min_length = self.py3status["min_length"]

            # get length, skip if length exceeds min_length
            length = sum(len(x["full_text"]) for x in composite)
            if length >= min_length:
                return

            # sometimes we go under min_length to pad both side evenly,
            # we will add extra space on either side to honor min_length
            padding = min_length // 2 - length // 2
            offset = min_length - ((padding * 2) + length)

            # set position
            position = self.py3status.get("position", "left")
            if position == "center":
                left = right = " " * padding
                if self.random_int:
                    left += " " * offset
                else:
                    right += " " * offset
            elif position == "left":
                left, right = "", " " * (padding * 2 + offset)
            elif position == "right":
                right, left = "", " " * (padding * 2 + offset)

            # padding
            if left:
                composite[0]["full_text"] = left + composite[0]["full_text"]
            if right:
                composite[-1]["full_text"] += right
