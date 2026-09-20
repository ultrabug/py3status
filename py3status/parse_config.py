import os
import re
from importlib import util
from itertools import count
from pathlib import Path
from string import Template
from subprocess import CalledProcessError, TimeoutExpired, check_output

from py3status.config_types import ModuleDefinition, validate_onclick_button
from py3status.constants import (
    CONFIG_FILE_SPECIAL_SECTIONS,
    ERROR_CONFIG,
    GENERAL_DEFAULTS,
    GENERATED_SLUG,
    MAX_NESTING_LEVELS,
    RETIRED_MODULES,
)
from py3status.helpers import get_instance_name, get_module_name, next_unclaimed_name
from py3status.i3status.helpers import (
    is_i3status_container_name,
    is_i3status_module_name,
    is_i3status_proxy_name,
    is_i3status_single_name,
)
from py3status.i3status.translate import (
    resolve_bare_i3status_modules,
    resolve_configured_i3status_containers,
    strip_i3status_sections,
)
from py3status.private import PrivateBase64, PrivateHide


class ParseException(Exception):
    """
    Exception raised when a parse exception occurs.
    This exception receives information on the error so that helpful error
    messages can be provided to the user.
    """

    def __init__(self, error, line, line_no, position, token):
        self.error = error
        self.line = line
        self.line_no = line_no
        self.position = position
        self.token = token.replace("\n", "\\n")

    def one_line(self, config_path):
        filename = config_path.name
        notif = "CONFIG ERROR: {} saw `{}` at line {} position {} in file {}"
        return notif.format(self.error, self.token, self.line_no, self.position, filename)

    def __str__(self):
        marker = " " * (self.position - 1) + "^"
        return "{}\n\nsaw `{}` at line {} position {}\n\n{}\n{}".format(
            self.error, self.token, self.line_no, self.position, self.line, marker
        )


class ConfigParser:
    """
    A basic top down parser.

    We break the config into a list of tokens and travel through them to build
    up a dict that corresponds to the config.

    The parser allows:

    * containers

        container {
            included_module 1 {}
            included_module 2 {}
        }

    * nesting of containers

        container 1 {
            container 2 {
                included_module 1 {}
            }
            included_module 2 {}
        }

    * many types including lists, dict and tuple values

        my_module {
            my_str = 'hello'
            my_int = 23
            my_bool = true
            my_list = [1, 2, 3]
            my_dict = {'x': 1, 'y': 2}
            my_tuple = (1, 'something')
            my_complex = {
                'list' : [1, 2, 3],
                'dict' : {'x': 1, 'y': 2}
            }
        }

    * environment variable support

        order += env(ORDER_VAR)

        my_module {
            my_guessed_type = env(MY_VAR)
            my_str = env(MY_VAR, str)
            my_int = env(MY_INT_VAR, int)
            my_bool = env(MY_FLAG, bool)
            my_complex = {
                'list' : [1, 2, env(MY_LIST_ENTRY, int)],
                'dict' : {'x': env(MY_DICT_VAL), 'y': 2}
            }
        }

    * execute shell code

        my_module {
            my_guessed_type = shell(pass show git|head -n1)
            my_str = shell(pass show git|head -n1, str)
            my_int = shell(pass show git|head -n1, int)
            my_bool = shell(pass show git|head -n1, bool)
        }

        (shell code may not include any parenthesis!)

    * quality feedback on parse errors.
        details include error description, line number, position.

    """

    CONVERSIONS = "(auto|bool|int|float|str)"
    FUNCTIONS = "(base64|env|hide|shell)"

    TOKENS = [
        "#.*$"  # comments
        "|(?P<function>"  # functions of the form `name(payload[,type])`
        "" + FUNCTIONS + r"\(\s*(([^)\\]|\\.)*?)"  # nasty '' but flake8
        r"(\s*,\s*" + CONVERSIONS + r")?\s*\))"
        r"|(?P<operator>[()[\]{},:]|\+?=)"  # operators
        "|(?P<literal>"
        r'("(?:[^"\\]|\\.)*")'  # double quoted string
        r"|('(?:[^'\\]|\\.)*')"  # single quoted string
        r"|([a-z_][a-z0-9_\-]*(:[a-z0-9_]+)?)"  # token
        r"|(-?\d+\.\d*)|(-?\.\d+)"  # float
        r"|(-?\d+)"  # int
        ")"
        r"|(?P<newline>\n)"  # newline
        r"|(?P<unknown>\S+)"  # unknown token
    ]

    def __init__(self, config, py3_wrapper):
        self.tokenize(config)
        self.config = {}
        self.level = 0
        self.module_level = 0
        self.current_module = []
        self.current_token = 0
        self.line = 0
        self.line_start = 0
        self.py3_wrapper = py3_wrapper
        self.raw = config.split("\n")
        self.container_modules = []
        self.anon_count = 0

    def notify_user(self, error):
        if self.py3_wrapper:
            self.py3_wrapper.notify_user(error)
        else:
            print(error)

    class ParseEnd(Exception):
        """
        Used to signify the end of a dict, list, tuple, or module
        definition.
        """

        pass

    def check_child_friendly(self, name):
        """
        Check if a module is a container and so can have children
        """
        name = get_module_name(name)
        if name in self.container_modules:
            return
        root = Path(__file__).resolve().parent
        module_path = root / "modules"
        info = util.find_spec(name, [module_path])
        if not info:
            return
        py_mod = util.exec_module(info)
        try:
            container = py_mod.Py3status.Meta.container
        except AttributeError:
            container = False
        # delete the module
        del py_mod
        if container:
            self.container_modules.append(name)
        else:
            self.error(f"Module `{name}` cannot contain others")

    def check_module_name(self, name, offset=0):
        """
        Some i3status modules cannot have an instance name, and no module
        name, i3status or not, can have more than one.
        """
        if name == "general":
            return
        split_name = name.split()
        # i3status-specific: some types (eg "time") can never take an instance
        if len(split_name) > 1 and is_i3status_single_name(name):
            self.current_token -= len(split_name) - 1 - offset
            self.error("Invalid name cannot have 2 tokens")
        # generic: no module name, i3status or not, can exceed "type instance"
        if len(split_name) > 2:
            self.current_token -= len(split_name) - 2 - offset
            self.error("Invalid name cannot have more than 2 tokens")

    def error(self, msg, previous=False):
        """
        Raise a ParseException.
        We provide information to help locate the error in the config to allow
        easy config debugging for users.  previous indicates that the error
        actually occurred at the end of the previous line.
        """
        token = self.tokens[self.current_token - 1]
        line_no = self.line
        if previous:
            line_no -= 1
        line = self.raw[line_no]
        position = token["start"] - self.line_start
        if previous:
            position = len(line) + 2
        raise ParseException(msg, line, line_no + 1, position, token["value"])

    def tokenize(self, config):
        """
        Break the config into a series of tokens
        """
        tokens = []
        reg_ex = re.compile(self.TOKENS[0], re.M | re.I)

        for token in re.finditer(reg_ex, config):
            value = token.group(0)
            if token.group("operator"):
                t_type = "operator"
            elif token.group("literal"):
                t_type = "literal"
            elif token.group("newline"):
                t_type = "newline"
            elif token.group("function"):
                t_type = "function"
            elif token.group("unknown"):
                t_type = "unknown"
            else:
                continue
            tokens.append({"type": t_type, "value": value, "match": token, "start": token.start()})
        self.tokens = tokens

    def next(self):
        """
        Return the next token.  Keep track of our current position in the
        config for nice errors.
        """
        if self.current_token == len(self.tokens):
            return None
        token = self.tokens[self.current_token]
        if token["type"] == "newline":
            self.line += 1
            self.line_start = token["start"]
        self.current_token += 1
        if token["type"] == "unknown":
            self.error("Unknown token")
        return token

    def remove_quotes(self, value):
        """
        Remove any surrounding quotes from a value and unescape any contained
        quotes of that type.
        """
        # beware the empty string
        if not value:
            return value

        if value[0] == value[-1] == '"':
            return value[1:-1].replace('\\"', '"')
        if value[0] == value[-1] == "'":
            return value[1:-1].replace("\\'", "'")
        return value

    def escape_sequence_fix(self, value):
        """
        It is possible to define Unicode characters in the config either as the
        actual UTF-8 character or using escape sequences. The following all will
        show the Greek delta character.
        Δ \N{GREEK CAPITAL LETTER DELTA} \U00000394  \u0394
        """

        def fix_fn(match):
            # we don't escape an escaped backslash
            if match.group(0) == r"\\":
                return r"\\"
            return match.group(0).encode("utf-8").decode("unicode-escape")

        return re.sub(r"\\\\|\\u\w{4}|\\U\w{8}|\\N{([^}\\]|\\.)+}", fix_fn, value)

    def make_value(self, value):
        """
        Converts to actual value, or remains as string.
        """
        # ensure any escape sequences are converted to text
        value = self.escape_sequence_fix(value)

        if value and value[0] in ['"', "'"]:
            return self.remove_quotes(value)

        try:
            return int(value)
        except ValueError:
            pass
        try:
            return float(value)
        except ValueError:
            pass
        if value.lower() == "true":
            return True
        if value.lower() == "false":
            return False
        if value.lower() == "none":
            return None
        return value

    def config_function(self, token):
        """
        Process a config function from a token
        """
        match = token["match"]
        function = match.group(2).lower()
        param = match.group(3) or ""
        value_type = match.group(6) or "auto"

        # fix any escaped closing parenthesis
        param = param.replace(r"\)", ")")

        CONFIG_FUNCTIONS = {
            "base64": self.make_function_value_private,
            "env": self.make_value_from_env,
            "hide": self.make_function_value_private,
            "shell": self.make_value_from_shell,
        }

        return CONFIG_FUNCTIONS[function](param, value_type, function)

    def value_convert(self, value, value_type):
        """
        convert string into type used by `config functions`
        """
        CONVERSION_OPTIONS = {
            "str": str,
            "int": int,
            "float": float,
            # Treat booleans specially
            "bool": (lambda val: val.lower() in ("true", "1")),
            # Auto-guess the type
            "auto": self.make_value,
        }

        try:
            return CONVERSION_OPTIONS[value_type](value)
        except (TypeError, ValueError):
            self.notify_user("Bad type conversion")
            return None

    def make_value_from_env(self, param, value_type, function):
        """
        get environment variable
        """
        value = os.getenv(param)
        if value is None:
            self.notify_user(f"Environment variable `{param}` undefined" % param)
        return self.value_convert(value, value_type)

    def make_value_from_shell(self, param, value_type, function):
        """
        run command in the shell
        """
        try:
            value = check_output(param, shell=True).rstrip()
        except CalledProcessError:
            # for value_type of 'bool' we return False on error code
            if value_type == "bool":
                value = False
            else:
                if self.py3_wrapper:
                    self.py3_wrapper.report_exception(msg=f"shell: called with command `{param}`")
                self.notify_user("shell script exited with an error")
                value = None
        else:
            # if the value_type is 'bool' then we return True for success
            if value_type == "bool":
                value = True
            else:
                # convert bytes to text
                value = value.decode("utf-8")
                value = self.value_convert(value, value_type)
        return value

    def make_function_value_private(self, value, value_type, function):
        """
        Wraps converted value so that it is hidden in logs etc.
        Note this is not secure just reduces leaking info

        Allows base 64 encode stuff using base64() or plain hide() in the
        config
        """
        # check we are in a module definition etc
        if not self.current_module:
            self.notify_user(f"{function}(..) used outside of module or section")
            return None

        module = get_module_name(self.current_module[-1])
        if module in CONFIG_FILE_SPECIAL_SECTIONS or is_i3status_module_name(module):
            self.notify_user(
                f"{function}(..) cannot be used outside of py3status module configuration"
            )
            return None

        # remove quotes
        value = self.remove_quotes(value)

        if function == "base64":
            try:
                import base64

                value = base64.b64decode(value).decode("utf-8")
            except TypeError as e:
                self.notify_user(f"base64(..) error {e}")

        value = self.value_convert(value, value_type)
        module_name = self.current_module[-1]
        return PrivateHide(value, module_name)

    def separator(self, separator=",", end_token=None):
        """
        Read through tokens till the required separator is found.  We ignore
        newlines.  If an end token is supplied raise a ParseEnd exception if it
        is found.
        """
        while True:
            token = self.next()
            t_value = token["value"]
            if end_token and t_value == end_token:
                raise self.ParseEnd()
            if t_value == separator:
                return
            if t_value == "\n":
                continue
            self.error("Unexpected character")

    def make_list(self, end_token="]"):
        """
        We are in a list so get values until the end token.  This can also
        used to get tuples.
        """
        out = []
        while True:
            try:
                value = self.value_assign(end_token=end_token)
                out.append(value)
                self.separator(end_token=end_token)
            except self.ParseEnd:
                return out

    def dict_key(self):
        """
        Find the next key in a dict.  We skip any newlines and check for if the
        dict has ended.
        """
        while True:
            token = self.next()
            t_value = token["value"]
            if t_value == "\n":
                continue
            if t_value == "}":
                raise self.ParseEnd()
            if token["type"] == "literal":
                return self.make_value(t_value)
            self.error("Invalid Key")

    def make_dict(self):
        """
        We are in a dict so get key value pairs until the end token.
        """
        out = {}
        while True:
            try:
                key = self.dict_key()
                self.separator(separator=":")
                value = self.value_assign(end_token="]")
                out[key] = value
                self.separator(end_token="}")
            except self.ParseEnd:
                return out

    def make_parenthesized_value(self):
        """
        Concatenate adjacent quoted strings, otherwise parse a tuple.
        """
        start = self.current_token
        has_string = False
        for token in self.tokens[start:]:
            value = token["value"]
            if value == ")":
                break
            if value == "\n":
                continue
            if token["type"] != "literal" or value[0] not in ['"', "'"]:
                return tuple(self.make_list(end_token=")"))
            has_string = True

        if not has_string:
            return tuple(self.make_list(end_token=")"))

        parts = []
        while True:
            token = self.next()
            if token["value"] == ")":
                return "".join(parts)
            if token["value"] != "\n":
                parts.append(self.make_value(token["value"]))

    def value_assign(self, end_token=None):
        """
        We are expecting a value (literal, list, dict, tuple).
        If end_token then we are inside a list, dict or tuple so we are allow
        newlines and also check for the end token.
        """
        while True:
            token = self.next()
            t_value = token["value"]
            if end_token:
                if t_value == end_token:
                    raise self.ParseEnd()
                elif t_value == "\n":
                    continue
            if token["type"] == "literal":
                return self.make_value(t_value)
            if token["type"] == "function":
                return self.config_function(token)
            elif t_value == "[":
                return self.make_list()
            elif t_value == "{":
                return self.make_dict()
            elif t_value == "(":
                return self.make_parenthesized_value()
            else:
                self.error("Value expected", previous=not end_token)

    def module_def(self):
        """
        This is a module definition so parse content till end.
        """
        if self.module_level == MAX_NESTING_LEVELS:
            self.error("Module nested too deep")
        self.module_level += 1
        module = ModuleDefinition()
        self.parse(module, end_token="}")
        self.module_level -= 1
        self.current_module.pop()
        return module

    def assignment(self, token):
        """
        We need to find a value to return.  If the token is `=` or `+=` we want
        a value.  If the token is `{` then we need to return a module
        definition.
        """
        if token["value"] in ["=", "+="]:
            return self.value_assign()
        elif token["value"] in ["{"]:
            return self.module_def()

    def process_value(self, name, value, module_name):
        """
        This method allow any encodings to be dealt with.
        Currently only base64 is supported.

        Note: If other encodings are added then this should be split so that
        there is a method for each encoding.
        """
        # if we have a colon in the name of a setting then it
        # indicates that it has been encoded.
        if ":" in name:
            if is_i3status_module_name(module_name) or module_name == "general":
                self.error("Only py3status modules can use obfuscated")

            if not isinstance(value, str):
                self.error("Only strings can be obfuscated")

            name, scheme = name.split(":")
            if scheme == "base64":
                value = PrivateBase64(value, module_name)
            elif scheme == "hide":
                value = PrivateHide(value, module_name)
            else:
                self.error(f"Unknown scheme {scheme} for data")

        return name, value

    def parse(self, dictionary=None, end_token=None):
        """
        Parse through the tokens. Finding names and values.
        This is called at the start of parsing the config but is
        also called to parse module definitions.
        """
        self.level += 1
        name = []
        if dictionary is None:
            dictionary = self.config
        while True:
            token = self.next()
            if token is None:
                # we have got to the end of the config
                break
            t_type = token["type"]
            t_value = token["value"]
            if t_type == "newline":
                continue
            elif t_value == end_token:
                self.level -= 1
                return
            elif t_type == "literal":
                value = self.remove_quotes(t_value)
                if not name and not re.match("[a-zA-Z_]", value):
                    self.error("Invalid name")
                name.append(value)
            elif t_type == "function":
                self.error("Name expected")
            elif t_type == "operator":
                name = " ".join(name)
                if not name:
                    self.error("Name expected")
                elif t_value == "+=" and name not in dictionary:
                    # deal with encoded names
                    if name.split(":")[0] not in dictionary:
                        # order is treated specially
                        if not (self.level == 1 and name == "order"):
                            self.error(f"{name} does not exist")
                if t_value in ["{"]:
                    if self.current_module:
                        self.check_child_friendly(self.current_module[-1])
                    self.check_module_name(name)
                    self.current_module.append(name)
                value = self.assignment(token)
                # order is treated specially to create a list
                if self.level == 1 and name == "order":
                    if not value:
                        self.error("Invalid module")
                    self.check_module_name(value, offset=1)
                    dictionary.setdefault(name, []).append(value)
                # assignment of  module definition
                elif t_value == "{":
                    # If this is an py3status module and in a container and has
                    # no instance name then give it an anon one.  This allows
                    # us to have multiple non-instance named modules defined
                    # without them clashing.
                    if (
                        self.level > 1
                        and " " not in name
                        and not is_i3status_module_name(name)
                        and name not in CONFIG_FILE_SPECIAL_SECTIONS
                    ):
                        # a user-typed "name _anon_module_N" could otherwise
                        # collide with (and silently clobber) this one
                        name = next_unclaimed_name(
                            (f"{name} _anon_module_{n}" for n in count(self.anon_count)),
                            dictionary,
                        )
                        self.anon_count = int(name.rsplit("_", 1)[-1]) + 1
                    dictionary[name] = value
                # assignment of value
                elif t_value == "=":
                    try:
                        name, value = self.process_value(name, value, self.current_module[-1])
                    except IndexError:
                        self.error("Missing {", previous=True)
                    dictionary[name] = value
                # appending to existing values
                elif t_value == "+=":
                    dictionary[name] += value
                else:
                    self.error("Unexpected character")
                name = []


def wipe_generated_instance_names(config_info):
    """
    No module may keep an instance starting with the reserved
    GENERATED_SLUG marker - strips it and disambiguates per module
    type against the whole tree, not just local siblings.
    """
    claimed = {}

    def collect(node):
        for name, value in node.items():
            if not isinstance(value, ModuleDefinition):
                continue
            claimed.setdefault(get_module_name(name), set()).add(name)
            collect(value)

    collect(config_info)

    def wipe(node):
        for name in list(node.keys()):
            value = node[name]
            if not isinstance(value, ModuleDefinition):
                continue
            wipe(value)

            instance = get_instance_name(name)
            if not instance.startswith(GENERATED_SLUG):
                continue

            module_type = get_module_name(name)
            type_claimed = claimed[module_type]
            # extremely unlikely, but don't let a stripped name silently collide -
            # try the bare stripped instance first, then "_2", "_3", ...
            stripped_instance = instance[len(GENERATED_SLUG) :]

            def candidate(index):
                suffix = f"_{index + 1}" if index else ""
                return f"{module_type} {stripped_instance}{suffix}".rstrip()

            new_name = next_unclaimed_name((candidate(i) for i in count()), type_claimed)

            type_claimed.discard(name)
            type_claimed.add(new_name)
            node[new_name] = node.pop(name)
            order = node.get("order")
            if order:
                node["order"] = [new_name if n == name else n for n in order]

    wipe(config_info)


def process_config(config_path, py3_wrapper=None):
    """
    Parse i3status.conf so we can adapt our code to the i3status config.
    """

    def notify_user(error, level="error"):
        if py3_wrapper:
            py3_wrapper.notify_user(error, level=level)
        else:
            print(error)

    def parse_config(config):
        """
        Parse text or file as a py3status config file.
        """

        if hasattr(config, "readlines"):
            config = "".join(config.readlines())
        parser = ConfigParser(config, py3_wrapper)
        parser.parse()
        parsed = parser.config
        del parser
        return parsed

    def parse_config_error(e, config_path):
        # There was a problem use our special error config
        error = e.one_line(config_path)
        notify_user(error)
        # to display correctly in i3bar we need to do some substitutions
        for char in ['"', "{", "|"]:
            error = error.replace(char, "\\" + char)
        error_config = Template(ERROR_CONFIG).substitute(error=error)
        return parse_config(error_config)

    def load_config(encoding=None):
        with config_path.open("r", encoding=encoding) as f:
            try:
                return parse_config(f)
            except ParseException as e:
                return parse_config_error(e, config_path)

    def get_encoding(encoding):
        if not encoding:
            return None
        encoding = encoding.lower()
        if encoding in ["binary", "unknown-8bit"]:
            return None
        if encoding in ["utf-16le", "utf-16be", "utf-32le", "utf-32be"]:
            return encoding[:-2]
        return encoding

    # get the file encoding. this is important with multi-byte characters
    try:
        config_info = load_config("utf-8-sig")
    except UnicodeDecodeError:
        try:
            # detect config encoding only if utf-8 decoding fails
            cmd = ["file", "-b", "--mime-encoding", "--dereference", config_path]
            encoding = get_encoding(check_output(cmd, timeout=3).strip().decode("utf-8"))
        except FileNotFoundError:
            # can be missing on NixOS (see #1961)
            notify_user("the 'file' command is missing, please install it.")
            encoding = None
        except (CalledProcessError, TimeoutExpired):
            encoding = None
            # timeout can occur on some architectures where the magic
            # database takes too long to load. and bsd does not have
            # the --mime-encoding so we cannot determine the encoding.
        config_info = load_config(encoding)

    # the beginning of something beautiful
    config = {}

    # py3status{} wins over this top-level general{} for these, same order
    # as get_config_attribute (common.py)
    py3status_config = config_info.get("py3status", {})
    general_defaults = GENERAL_DEFAULTS.copy()
    if "general" in config_info:
        general_defaults.update(config_info["general"])
    general_defaults.update({k: v for k, v in py3status_config.items() if k in GENERAL_DEFAULTS})
    # In general{} separator is the string between modules for the non-i3bar
    # output formats (man i3status), unlike the boolean per-module option of
    # the same name. Take it out of general so it can't be handed down to
    # modules, and so general only holds settings i3status itself knows (it
    # is written out as the real i3status's general{} block); a string in
    # py3status{} wins, the way it does for the rest.
    general_separator = general_defaults.pop("separator", None)
    config["general"] = general_defaults
    config[".output_separator"] = next(
        (s for s in (py3status_config.get("separator"), general_separator) if isinstance(s, str)),
        None,
    )

    config["py3status"] = py3status_config
    modules = {}
    on_click = {}
    py3_modules = []
    module_groups = {}

    def process_onclick(key, value, group_name):
        """
        Check on_click events are valid. Store if they are good.
        """
        try:
            button = validate_onclick_button(key)
        except ValueError as e:
            notify_user(f"Invalid on_click for `{group_name}`: {e}")
            return False
        on_click.setdefault(group_name, {})[button] = value
        return True

    def process_module(name, module, parent):
        if parent:
            modules[parent]["items"].append(name)
            mg = module_groups.setdefault(name, [])
            mg.append(parent)

        # check module content
        for k, v in list(module.items()):
            if k.startswith("on_click"):
                # on_click event
                process_onclick(k, v, name)
                # on_click should not be passed to the module via the config.
                del module[k]
            if isinstance(v, ModuleDefinition):
                # we are a container
                module["items"] = []
        return module

    def get_modules(data, parent=None):
        for k, v in data.items():
            if isinstance(v, ModuleDefinition):
                module = process_module(k, v, parent)
                modules[k] = module
                get_modules(v, parent=k)

    wipe_generated_instance_names(config_info)

    # deprecated -s/--standalone: no i3status at all, not generated-but-unfed
    skip_i3status = bool(py3_wrapper and py3_wrapper.config.get("standalone"))
    if skip_i3status:
        strip_i3status_sections(config_info)

    # (disabled) deprecated: disable bare i3status modules
    # strip_bare_i3status_modules(config_info, notify_user)

    resolve_bare_i3status_modules(
        config_info, config, py3_modules, module_groups, on_click, notify_user
    )
    resolve_configured_i3status_containers(
        config_info, config, py3_modules, module_groups, on_click, notify_user
    )
    get_modules(config_info)

    config["order"] = []

    def remove_any_contained_modules(module):
        """
        takes a module definition and returns a dict without any modules that
        may be defined with it.
        """
        fixed = {}
        for k, v in module.items():
            if not isinstance(v, ModuleDefinition):
                fixed[k] = v
        return fixed

    def append_modules(item):
        # bare i3status items no longer exist by this point - resolved
        # into real proxies before get_modules() ever ran
        if item not in py3_modules:
            py3_modules.append(item)

    def add_container_items(module_name):
        if is_i3status_container_name(module_name):
            # its "items" are whole dicts i3status.py reads directly, not
            # separate Modules - no top-level config[item] entry to add
            return
        module = modules.get(module_name, {})
        items = module.get("items", [])
        for item in items:
            if item in config:
                continue

            append_modules(item)
            module = modules.get(item, {})
            config[item] = remove_any_contained_modules(module)
            # add any children
            add_container_items(item)

    # create config for modules in order
    for name in config_info.get("order", []):
        # an i3status proxy is deliberately in both order and module_groups
        if name in module_groups and not is_i3status_proxy_name(name):
            msg = "Module `{}` should not be listed in the 'order' directive, use"
            msg += " its parent group instead."
            notify_user(msg.format(name))
            continue
        module_name = get_module_name(name)
        if module_name in RETIRED_MODULES:
            old = f"`{module_name}`"
            new = ", ".join(f"`{x}`" for x in RETIRED_MODULES[module_name]["new"])
            msg = RETIRED_MODULES[module_name]["msg"].format(old=old, new=new)
            notify_user(msg)
            continue
        module = modules.get(name, {})
        config["order"].append(name)
        add_container_items(name)
        append_modules(name)

        config[name] = remove_any_contained_modules(module)

    config["on_click"] = on_click
    config["py3_modules"] = py3_modules
    config[".module_groups"] = module_groups

    if not config["order"]:
        notify_user(
            "Your configuration file does not list any module"
            ' to be loaded with the "order" directive.'
        )
    return config


if __name__ == "__main__":
    # process a config file and display output file name
    # user supplied or ~/.config/py3status/config
    import pprint
    import sys

    if len(sys.argv) > 1:
        file_name = sys.argv[1]
    else:
        file_name = Path.home() / ".config/py3status/config"
    print(f"\nPARSING CONFIG FILE {file_name}\n\n")
    pprint.pprint(process_config(file_name))
