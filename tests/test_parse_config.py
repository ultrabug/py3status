from codecs import BOM_UTF16_BE, BOM_UTF16_LE, BOM_UTF32_BE, BOM_UTF32_LE

import pytest

import py3status.parse_config as parse_config

CONFIG = '''\
order += "static_string"
static_string {
    format = "café"
}
'''

DETECTED_CONFIGS = [
    (CONFIG.encode("latin-1"), b"iso-8859-1"),
    (BOM_UTF16_LE + CONFIG.encode("utf-16-le"), b"utf-16le"),
    (BOM_UTF16_BE + CONFIG.encode("utf-16-be"), b"utf-16be"),
    (BOM_UTF32_LE + CONFIG.encode("utf-32-le"), b"utf-32le"),
    (BOM_UTF32_BE + CONFIG.encode("utf-32-be"), b"utf-32be"),
]


def test_parenthesized_string_concatenation():
    config = '''\
static_string {
    format = (
        "string1"
        "string2"
    )
}
'''

    parser = parse_config.ConfigParser(config, None)
    parser.parse()

    assert parser.config["static_string"]["format"] == "string1string2"


def test_parenthesized_tuple_unchanged():
    config = '''\
static_string {
    value = ("string1", "string2")
}
'''

    parser = parse_config.ConfigParser(config, None)
    parser.parse()

    assert parser.config["static_string"]["value"] == ("string1", "string2")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("10%", "10%"),
        ("5M", "5M"),
        ("1.5G", "1.5G"),
        ("0x10", "0x10"),
        ("1e9", 1e9),
        ("-1e-3", -1e-3),
        ("/proc/stat", "/proc/stat"),
        ("~/file.txt", "~/file.txt"),
        ("-5", -5),
        ("1.50", 1.5),
        ("-.5", -0.5),
        ("[1, 2.5, /tmp]", [1, 2.5, "/tmp"]),
        ("{1: 2}", {1: 2}),
        ("(0, 10)", (0, 10)),
    ],
)
def test_unquoted_value(text, expected):
    parser = parse_config.ConfigParser(f"memory {{\n a = {text}\n b = 1\n}}\n", None)
    parser.parse()

    # the next setting is still read
    assert parser.config["memory"] == {"a": expected, "b": 1}


@pytest.mark.parametrize("title", ["/", "/home", "/mnt/my-disk_1.5"])
def test_unquoted_path_as_section_title(title):
    parser = parse_config.ConfigParser(f"disk {title} {{\n format = '%free'\n}}\n", None)
    parser.parse()

    assert parser.config == {f"disk {title}": {"format": "%free"}}


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (CONFIG.replace("café", "cafe").encode("ascii"), "cafe"),
        (CONFIG.encode("utf-8"), "café"),
        (CONFIG.encode("utf-8-sig"), "café"),
    ],
)
def test_process_config_without_detection(tmp_path, monkeypatch, payload, expected):
    def unexpected_file_call(*args, **kwargs):
        raise AssertionError("file should not be called for ASCII or UTF-8 config")

    monkeypatch.setattr(parse_config, "check_output", unexpected_file_call)
    config_path = tmp_path / "py3status.conf"
    config_path.write_bytes(payload)

    config = parse_config.process_config(config_path)

    assert config["static_string"]["format"] == expected


@pytest.mark.parametrize(
    ("payload", "detected_encoding"),
    DETECTED_CONFIGS,
)
def test_process_config_detected_encoding(tmp_path, monkeypatch, payload, detected_encoding):
    def detect_encoding(command, timeout):
        assert command[:4] == ["file", "-b", "--mime-encoding", "--dereference"]
        assert timeout == 3
        return detected_encoding

    monkeypatch.setattr(parse_config, "check_output", detect_encoding)
    config_path = tmp_path / "py3status.conf"
    config_path.write_bytes(payload)

    config = parse_config.process_config(config_path)

    assert config["static_string"]["format"] == "café"


@pytest.mark.parametrize("payload", [payload for payload, _ in DETECTED_CONFIGS])
def test_process_config_file_detection(tmp_path, payload):
    config_path = tmp_path / "py3status.conf"
    config_path.write_bytes(payload)

    config = parse_config.process_config(config_path)

    assert config["static_string"]["format"] == "café"


I3S_ORDER_CONFIG = '''\
order += "battery"
order += "disk /"
order += "load"
'''


def test_i3status_names_are_ordinary_py3status_modules(tmp_path):
    config_path = tmp_path / "py3status.conf"
    config_path.write_text(I3S_ORDER_CONFIG)

    config = parse_config.process_config(config_path)

    assert config["py3_modules"] == ["battery", "disk /", "load"]
    assert "i3s_modules" not in config
    assert "i3s_py_modules" not in config


def test_instance_is_translated_into_config_without_any_section(tmp_path):
    # a bare order entry works: the config key its title implies is filled in
    config_path = tmp_path / "py3status.conf"
    config_path.write_text('''\
order += "disk /home"
order += "battery 0"
order += "ethernet eth0"
order += "cpu_temperature 1"
''')

    config = parse_config.process_config(config_path)

    assert config["disk /home"] == {"path": "/home"}
    assert config["battery 0"] == {"number": "0"}
    assert config["ethernet eth0"] == {"interface": "eth0"}
    assert config["cpu_temperature 1"] == {"zone": 1}


def test_instance_is_translated_alongside_an_explicit_section(tmp_path):
    config_path = tmp_path / "py3status.conf"
    config_path.write_text('''\
order += "disk /home"
disk "/home" {
    format = "CUSTOM"
}
''')

    config = parse_config.process_config(config_path)

    assert config["disk /home"] == {"format": "CUSTOM", "path": "/home"}


def test_translated_instance_does_not_override_explicit_config(tmp_path):
    config_path = tmp_path / "py3status.conf"
    config_path.write_text('''\
order += "disk /home"
battery 0 {
    number = 1
}
disk "/home" {
    path = "/custom"
}
order += "battery 0"
''')

    config = parse_config.process_config(config_path)

    assert config["disk /home"] == {"path": "/custom"}
    assert config["battery 0"] == {"number": 1}


def test_instance_only_keys_and_cache_timeout_are_kept(tmp_path):
    # the native modules take title/path/cache_timeout as ordinary config
    config_path = tmp_path / "py3status.conf"
    config_path.write_text('''\
order += "run_watch VPN"
order += "load"
run_watch VPN {
    title = "VPN"
    pidfile = "/nonexistent"
}
load {
    cache_timeout = 5
}
''')

    config = parse_config.process_config(config_path)

    assert config["run_watch VPN"] == {"title": "VPN", "pidfile": "/nonexistent"}
    assert config["load"] == {"cache_timeout": 5}


def test_other_modules_are_left_alone_entirely(tmp_path):
    # no instance translation is attempted for a non-i3status module, and
    # a `python` key of its own is just an ordinary option
    config_path = tmp_path / "py3status.conf"
    config_path.write_text('''\
order += "some_custom_module"
some_custom_module {
    python = True
    format = "hi"
}
''')

    config = parse_config.process_config(config_path)

    assert config["py3_modules"] == ["some_custom_module"]
    assert config["some_custom_module"] == {"python": True, "format": "hi"}


def test_i3status_modules_inside_a_group_are_grouped_like_any_other(tmp_path):
    config_path = tmp_path / "py3status.conf"
    config_path.write_text('''\
order += "group_stuff"
group_stuff {
    load {
        format = "L"
    }
}
''')

    config = parse_config.process_config(config_path)

    assert config["load"][".group"] == "group_stuff"


def test_py3status_section_wins_over_general_for_general_settings(tmp_path):
    config_path = tmp_path / "py3status.conf"
    config_path.write_text("""\
py3status {
    colors = false
    color_good = "#00AA00"
    color_separator = "#ff00ff"
    interval = 2
}
general {
    colors = true
    color_good = "#123456"
    color_bad = "#654321"
    interval = 9
}
order += "load"
""")

    general = parse_config.process_config(config_path)["general"]

    assert general["colors"] is False
    assert general["color_good"] == "#00AA00"
    assert general["color_separator"] == "#ff00ff"
    assert general["interval"] == 2
    # not set in py3status{}: general{} still applies
    assert general["color_bad"] == "#654321"


def test_general_defaults_apply_when_neither_section_sets_them(tmp_path):
    config_path = tmp_path / "py3status.conf"
    config_path.write_text('order += "load"\n')

    general = parse_config.process_config(config_path)["general"]

    assert general["interval"] == 5  # py3status' default (i3status: 1)
    assert general["colors"] is True
    assert general["color_good"] == "#00FF00"


def test_memory_takes_no_instance_like_real_i3status(tmp_path, capsys):
    # real i3status: `memory foo { }` -> "missing opening brace for section 'memory'"
    config_path = tmp_path / "py3status.conf"
    config_path.write_text('order += "memory foo"\nmemory foo {\n}\n')

    parse_config.process_config(config_path)

    assert "cannot have 2 tokens" in capsys.readouterr().out


def _general(tmp_path, text):
    config_path = tmp_path / "py3status.conf"
    config_path.write_text(text + 'order += "load"\n')
    return parse_config.process_config(config_path)


def test_general_separator_string_becomes_the_output_separator(tmp_path):
    config = _general(tmp_path, 'general {\n    separator = " || "\n}\n')

    assert config[".output_separator"] == " || "
    # kept out of general entirely: no module can inherit it, and general only
    # holds settings i3status itself knows
    assert "separator" not in config["general"]
    assert "output_separator" not in config["general"]


def test_py3status_separator_string_overrides_the_general_one(tmp_path):
    config = _general(
        tmp_path,
        'py3status {\n    separator = " :: "\n}\ngeneral {\n    separator = " || "\n}\n',
    )

    assert config[".output_separator"] == " :: "


def test_boolean_separator_is_never_the_output_separator(tmp_path):
    # a boolean is the per-module option: it stays in py3status{}, and one in
    # general{} is not a string, so there is no output separator at all
    config = _general(
        tmp_path, "py3status {\n    separator = false\n}\ngeneral {\n    separator = false\n}\n"
    )

    assert config[".output_separator"] is None
    assert "separator" not in config["general"]
    assert config["py3status"]["separator"] is False


def test_no_separator_configured_leaves_it_to_the_output_format(tmp_path):
    assert _general(tmp_path, "")[".output_separator"] is None


def test_i3status_option_values(tmp_path):
    config = tmp_path / "config"
    config.write_text(
        'general { colors = no\n interval = "2"\n separator = " | " }\n'
        'order += "load"\norder += "static_string"\n'
        'load { max_threshold = "5"\n separator = off }\n'
        'static_string { format = "x"\n separator = off\n max_threshold = "5" }\n'
    )
    result = parse_config.process_config(config)

    assert result["general"]["colors"] is False
    assert result["general"]["interval"] == 2
    assert result["load"]["max_threshold"] == 5
    assert result["load"]["separator"] is False
    # other modules keep what the user wrote
    assert result["static_string"]["separator"] == "off"
    assert result["static_string"]["max_threshold"] == "5"


@pytest.mark.parametrize(
    "value, expected",
    [
        ("5", "5"),
        ("1.50", "1.50"),
        ("007", "007"),
        ("true", "true"),
        ("none", "none"),
        ("None", "None"),
        ("10%", "10%"),
        ('""', ""),
        ('"5"', "5"),
        (r'"a\nb"', "a\nb"),
        (r'"a\tb"', "a\tb"),
        (r'"\x41\101"', "AA"),
        (r'"\xc3\xa9"', "é"),
        (r'"a\\nb"', r"a\nb"),
        (r'"\"a\""', '"a"'),
        (r'"\%a"', "%a"),
        (r'"♪ \u0394 \N{GREEK CAPITAL LETTER DELTA}"', "♪ Δ Δ"),
        (r'"\user"', "user"),
        ('"${I3S_TEST}/b"', "/a/b"),
        ('"${I3S_UNSET}b"', "b"),
        ('"${I3S_UNSET:-a}b"', "ab"),
        (r"'a\nb'", r"a\nb"),
        (r"'it\'s \\'", "it's \\"),
        ("'${I3S_TEST}'", "${I3S_TEST}"),
        ('("a\\n" "b")', "a\nb"),
        ("env(I3S_NUMBER)", "1.50"),
    ],
)
def test_i3status_text_option(monkeypatch, value, expected):
    monkeypatch.setenv("I3S_TEST", "/a")
    monkeypatch.setenv("I3S_NUMBER", "1.50")
    monkeypatch.delenv("I3S_UNSET", raising=False)
    parser = parse_config.ConfigParser(f"load {{\n format = {value}\n}}\n", None)
    parser.parse()
    assert parser.config["load"]["format"] == expected


def test_i3status_text_option_leaves_others_alone():
    config = r"""
load { format = "a\nb"
 format_module = "\?color=bad {output}\n"
 cache_timeout = 5
 on_click 1 = "exec echo \n" }
static_string { format = "\?color=bad a\n"
 path = none }
"""
    parser = parse_config.ConfigParser(config, None)
    parser.parse()
    assert parser.config["load"] == {
        "format": "a\nb",
        "format_module": r"\?color=bad {output}\n",
        "cache_timeout": 5,
        "on_click 1": r"exec echo \n",
    }
    assert parser.config["static_string"] == {"format": r"\?color=bad a\n", "path": None}
