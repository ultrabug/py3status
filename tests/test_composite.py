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
