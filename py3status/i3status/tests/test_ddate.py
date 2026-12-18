"""Tests for the ddate i3status-compatible module."""


def test_ddate_normal_day():
    from datetime import date

    import py3status.i3status.modules.ddate as ddate_module

    discordian_date = ddate_module.Py3status._discordian_date

    # 2024-01-01: not a leap-year edge case, season_day=0 -> Chaos, Sweetmorn
    dt = discordian_date(date(2024, 1, 1))

    assert dt["st_tibs_day"] is False
    assert dt["season"] == 0
    assert dt["week_day"] == 0
    assert dt["season_day"] == 0
    assert dt["year"] == 3190
    assert dt["holiday"] is None


def test_ddate_st_tibs_day():
    from datetime import date

    import py3status.i3status.modules.ddate as ddate_module

    discordian_date = ddate_module.Py3status._discordian_date

    dt = discordian_date(date(2024, 2, 29))

    assert dt["st_tibs_day"] is True
    assert dt["season"] is None


def test_ddate_holiday():
    from datetime import date

    import py3status.i3status.modules.ddate as ddate_module

    discordian_date = ddate_module.Py3status._discordian_date

    # season_day=4 (5th day of the season) is Mungday in the Chaos season
    dt = discordian_date(date(2024, 1, 5))

    assert dt["season_day"] == 4
    assert dt["holiday"] == "Mungday"


def test_ddate_holiday_50th_day():
    from datetime import date

    import py3status.i3status.modules.ddate as ddate_module

    discordian_date = ddate_module.Py3status._discordian_date

    # season_day=49 (50th day) is Chaoflux (HOLIDAYS[season + 5]) in Chaos
    dt = discordian_date(date(2023, 2, 19))

    assert dt["season_day"] == 49
    assert dt["season"] == 0
    assert dt["holiday"] == "Chaoflux"


def test_ddate_century_year_leap_quirk_preserved():
    from datetime import date

    import py3status.i3status.modules.ddate as ddate_module

    discordian_date = ddate_module.Py3status._discordian_date

    # the original tool's leap check on tm_year (100) misses 2000; kept on
    # purpose, see the module Notes
    dt = discordian_date(date(2000, 2, 29))

    assert dt["st_tibs_day"] is False


def test_ddate_ordinal_suffix_11_12_13_are_all_th():
    import py3status.i3status.modules.ddate as ddate_module

    _ordinal_suffix = ddate_module.Py3status._ordinal_suffix

    assert _ordinal_suffix(11) == "th"
    assert _ordinal_suffix(12) == "th"
    assert _ordinal_suffix(13) == "th"
    assert _ordinal_suffix(1) == "st"
    assert _ordinal_suffix(2) == "nd"
    assert _ordinal_suffix(3) == "rd"
    assert _ordinal_suffix(4) == "th"
    assert _ordinal_suffix(21) == "st"


def test_ddate_full_render_normal_day(make_module, monkeypatch):
    from datetime import date

    import py3status.i3status.modules.ddate as ddate_module

    DDate = ddate_module.Py3status

    monkeypatch.setattr(
        ddate_module, "date", type("D", (), {"today": staticmethod(lambda: date(2024, 1, 1))})
    )
    module = make_module(DDate)
    module.post_config_hook()

    result = module.ddate()

    # %N truncates the rest of the format string on a non-holiday, so the
    # trailing " - %H" never renders
    assert result["full_text"] == "SM, Chs 1, 3190"


def test_ddate_newline_and_tab_placeholders(make_module, monkeypatch):
    from datetime import date

    import py3status.i3status.modules.ddate as ddate_module

    DDate = ddate_module.Py3status

    monkeypatch.setattr(
        ddate_module, "date", type("D", (), {"today": staticmethod(lambda: date(2024, 1, 1))})
    )
    module = make_module(DDate, format="%a%n%b%t%Y")
    module.post_config_hook()

    result = module.ddate()

    assert result["full_text"] == "SM\nChs\t3190"


def test_ddate_full_render_holiday_renders_past_percent_n(make_module, monkeypatch):
    from datetime import date

    import py3status.i3status.modules.ddate as ddate_module

    DDate = ddate_module.Py3status

    # 2024-01-05: season_day=4 -> Mungday, in the Chaos season
    monkeypatch.setattr(
        ddate_module, "date", type("D", (), {"today": staticmethod(lambda: date(2024, 1, 5))})
    )
    module = make_module(DDate)
    module.post_config_hook()

    result = module.ddate()

    # on a holiday, %N contributes nothing but the rest of the format
    # string (here " - %H") still renders, unlike on a normal day
    assert result["full_text"] == "SO, Chs 5, 3190 - Mungday"


def test_ddate_tibs_day_replaces_whole_block(make_module, monkeypatch):
    from datetime import date

    import py3status.i3status.modules.ddate as ddate_module

    DDate = ddate_module.Py3status

    monkeypatch.setattr(
        ddate_module, "date", type("D", (), {"today": staticmethod(lambda: date(2024, 2, 29))})
    )
    module = make_module(DDate)
    module.post_config_hook()

    result = module.ddate()

    assert result["full_text"].startswith("St. Tib's Day, 3190")


def test_ddate_literal_percent_before_a_placeholder_name(make_module, monkeypatch):
    # one left-to-right scan, as format_placeholders() does: "%%A" is a
    # literal "%" followed by %A
    from datetime import date

    import py3status.i3status.modules.ddate as ddate_module

    monkeypatch.setattr(
        ddate_module, "date", type("D", (), {"today": staticmethod(lambda: date(2024, 1, 1))})
    )
    module = make_module(ddate_module.Py3status, format="%%A %Y")
    module.post_config_hook()

    assert module.ddate()["full_text"] == "%Sweetmorn 3190"
