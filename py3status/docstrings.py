import ast
import re
import warnings
from fnmatch import fnmatch
from pathlib import Path


def modules_directory():
    """
    Get the core modules directory.
    """
    return Path(__file__).resolve().parent / "modules"


def bundled_module_files():
    """
    Every module file py3status ships (the core modules and the bundled
    i3status ones), sorted together by name.
    """
    directories = [modules_directory(), Path(__file__).resolve().parent / "i3status" / "modules"]
    return sorted(
        (f for d in directories for f in d.iterdir() if f.suffix == ".py" and f.stem != "__init__"),
        key=lambda f: f.name,
    )


def core_module_docstrings(include_core=True, include_user=False, config=None, name_filter=None):
    """
    Get docstrings for all core modules (including the bundled i3status ones)
    and user ones if requested
    returns a dict of {<module_name>: <docstring>}

    `name_filter`, if given, is a list of fnmatch patterns: a module whose
    name matches none of them is skipped entirely (not even parsed), so a
    caller like show_modules() asking for one or two specific modules
    doesn't pay to parse and convert every module's docstring.
    """
    paths = {}
    docstrings = {}
    if include_core:
        for file in bundled_module_files():
            paths[file.stem] = (file, "core")

    if include_user:
        # include user modules
        for include_path in sorted(config["include_paths"]):
            for file in sorted(include_path.iterdir()):
                if file.suffix != ".py":
                    continue
                paths[file.stem] = (file, "user")

    if name_filter is not None:
        paths = {
            name: p for name, p in paths.items() if any(fnmatch(name, pat) for pat in name_filter)
        }

    for name in paths:
        path, module_type = paths[name]
        with path.open() as f:
            try:
                # suppress harmless SyntaxWarning from a module's `\?` syntax
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", SyntaxWarning)
                    module = ast.parse(f.read())
            except SyntaxError:
                # there is a syntax error so ignore module
                continue
            raw_docstring = ast.get_docstring(module)

            # prevent issue when no docstring exists
            if raw_docstring is None:
                continue

            # remove any sample outputs
            parts = re.split("^SAMPLE OUTPUT$", raw_docstring, flags=re.M)
            docstring = parts[0]

            docstring = [d for d in _docstring_to_markdown(str(docstring).strip().split("\n"))]

            docstrings[name] = docstring + ["\n"]
    return docstrings


re_listing = re.compile(r"^\w.*:$")

# name can contain spaces (eg "swaymsg (extra):", "format, format_forecast:");
# lazy .*? stops at the first colon+boundary so it won't over-match into the
# description's own trailing colon (eg "...refresh interval ... the site:")
re_from_param = re.compile(r"^    ([a-z<].*?):(\Z|[ \t])(.*)$")
re_from_status = re.compile(r"^\s+({\S+})(\Z|[ \t])(.*)$")
re_from_item = re.compile(r"^\s+-(?=\s)")
re_from_data = re.compile("^@(author|license|source)(\\Z|[ \t])")
re_from_tag = re.compile("((`[^`]*`)|[<>&])")
re_from_defaults = re.compile(r"(\(default.*\))\s*$")


def _reformat_docstring(doc, format_fn, code_newline=""):
    """
    Go through lines of file and reformat using format_fn
    """
    out = []
    status = {"listing": False, "add_line": False, "eat_line": False}
    code = False
    for line in doc:
        if status["add_line"]:
            out.append("\n")
        status["add_line"] = False
        if status["eat_line"]:
            status["eat_line"] = False
            if line.strip() == "":
                continue
        # check for start/end of code block
        if line.strip().startswith("```"):
            code = not code
            out.append(line + code_newline)
            continue
        if not code:
            # if we are in a block listing a blank line ends it
            if line.rstrip() == "":
                status["listing"] = False
            # format the line
            line = format_fn(line, status)
            # see if block start
            if re_listing.match(line):
                status["listing"] = True
        out.append(line.rstrip() + "\n")
    return out


def _docstring_to_markdown(doc):
    """
    format from docstring to Markdown
    """

    def format_fn(line, status):
        """format function"""

        def fix_tags(line):
            # In markdown we need to escape < > and & for display
            # but we don't want to do this is the value is quoted
            # by backticks ``

            def fn(match):
                # swap matched chars
                found = match.group(1)
                if found == "<":
                    return "&lt;"
                if found == ">":
                    return "&gt;"
                if found == "&":
                    return "&amp;"
                return match.group(0)

            return re_from_tag.sub(fn, line)

        if re_from_data.match(line):
            line = re_from_data.sub(r"**\1** ", line)
            status["add_line"] = True
        line = re_from_defaults.sub(r"*\1*", line)
        if status["listing"]:
            # parameters
            if re_from_param.match(line):
                m = re_from_param.match(line)
                line = "\n- `{}` {}".format(m.group(1), fix_tags(m.group(3)))
            # status items
            elif re_from_status.match(line):
                m = re_from_status.match(line)
                line = "\n- `{}` {}".format(m.group(1), fix_tags(m.group(3)))
            # bullets
            elif re_from_item.match(line):
                line = re_from_item.sub(r"  -", fix_tags(line))
            # is continuation line
            else:
                line = fix_tags(line)
                line = " " * 4 + line.lstrip()
        else:
            line = fix_tags(line)
        return line

    return _reformat_docstring(doc, format_fn, code_newline="\n")


def show_modules(config, modules_list):
    """
    List modules available.
    """
    core_mods = not config["user"]
    user_mods = not config["core"]

    modules = core_module_docstrings(
        include_core=core_mods,
        include_user=user_mods,
        config=config,
        name_filter=modules_list or None,
    )

    new_modules = []
    if modules_list:
        for _filter in modules_list:
            for name in modules:
                if fnmatch(name, _filter):
                    if name not in new_modules:
                        new_modules.append(name)
    else:
        new_modules = list(modules)

    for name in sorted(new_modules):
        # undo the HTML-escaping markdown display needed, for plain-text output
        desc = modules[name][0].rstrip("\n")
        for entity, char in (("&lt;", "<"), ("&gt;", ">"), ("&amp;", "&")):
            desc = desc.replace(entity, char)
        print(f"{name:<22} {desc}")
