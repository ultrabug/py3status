from py3status.composite import Composite


# Composite initialize


def test_composite_init_from_string():
    result = Composite("moo").get_content()
    assert result == [{"full_text": "moo"}]


def test_composite_init_from_dict():
    result = Composite({"full_text": "moo"}).get_content()
    assert result == [{"full_text": "moo"}]


def test_composite_init_from_list():
    result = Composite([{"full_text": "moo"}]).get_content()
    assert result == [{"full_text": "moo"}]


def test_composite_init_from_composite():
    result = Composite(Composite("moo")).get_content()
    assert result == [{"full_text": "moo"}]


# Composite append


def test_composite_append_string():
    c = Composite("moo")
    c.append("moo")
    result = c.get_content()
    assert result == [{"full_text": "moo"}, {"full_text": "moo"}]


def test_composite_append_dict():
    c = Composite("moo")
    c.append({"full_text": "moo"})
    result = c.get_content()
    assert result == [{"full_text": "moo"}, {"full_text": "moo"}]


def test_composite_append_list():
    c = Composite("moo")
    c.append([{"full_text": "moo"}])
    result = c.get_content()
    assert result == [{"full_text": "moo"}, {"full_text": "moo"}]


def test_composite_append_composite():
    c = Composite("moo")
    c.append(Composite("moo"))
    result = c.get_content()
    assert result == [{"full_text": "moo"}, {"full_text": "moo"}]


# Composite __iadd__


def test_composite_iadd_string():
    c = Composite("moo")
    c += "moo"
    result = c.get_content()
    assert result == [{"full_text": "moo"}, {"full_text": "moo"}]


def test_composite_iadd_dict():
    c = Composite("moo")
    c += {"full_text": "moo"}
    result = c.get_content()
    assert result == [{"full_text": "moo"}, {"full_text": "moo"}]


def test_composite_iadd_list():
    c = Composite("moo")
    c += [{"full_text": "moo"}]
    result = c.get_content()
    assert result == [{"full_text": "moo"}, {"full_text": "moo"}]


def test_composite_iadd_composite():
    c = Composite("moo")
    c += Composite("moo")
    result = c.get_content()
    assert result == [{"full_text": "moo"}, {"full_text": "moo"}]


# Composite simplify


def test_composite_simplify_separator():
    composite = Composite(
        [
            {"full_text": "one", "separator": True},
            {"full_text": "two", "separator": True},
        ]
    )
    assert composite.simplify().get_content() == [
        {"full_text": "one", "separator": True},
        {"full_text": "two", "separator": True},
    ]


def test_composite_simplify_disabled_separator():
    composite = Composite(
        [
            {"full_text": "one", "separator": False},
            {"full_text": "two", "separator": False},
        ]
    )
    assert composite.simplify().get_content() == [
        {"full_text": "one", "separator": False},
        {"full_text": "two", "separator": False},
    ]


# Composite join


def test_composite_simplify_whitespace_separator():
    composite = Composite(
        [
            {"full_text": "one"},
            {"full_text": " ", "separator": False, "separator_block_width": 0},
        ]
    )

    assert composite.simplify().get_content() == [
        {"full_text": "one"},
        {"full_text": " ", "separator": False, "separator_block_width": 0},
    ]


def test_composite_join_native_separator():
    items = [
        Composite({"full_text": "one"}),
        Composite({"full_text": "two", "separator": False, "separator_block_width": 0}),
        Composite({"full_text": "three", "separator_block_width": 9}),
    ]
    result = Composite.composite_join(True, items)

    assert result.simplify().get_content() == [
        {"full_text": "one", "separator": True},
        {"full_text": "two", "separator": False, "separator_block_width": 0},
        {"full_text": "three", "separator_block_width": 9},
    ]
    assert items[0].get_content() == [{"full_text": "one"}]


def test_composite_join_native_separator_trailing_empty_block():
    items = [
        Composite([{"full_text": "one"}, {"full_text": ""}]),
        Composite([{"full_text": "two"}, {"full_text": ""}]),
    ]

    assert Composite.composite_join(True, items).simplify().get_content() == [
        {"full_text": "one", "separator": True},
        {"full_text": "two"},
    ]


def test_composite_join_disabled_native_separator():
    assert Composite.composite_join(False, ["one", "two"]).simplify().get_content() == [
        {"full_text": "one", "separator": False},
        {"full_text": "two"},
    ]
