"""Dashboard module: formatting, deltas, colours by meaning, page and CLI."""

import json
import re
from datetime import date

import pandas as pd
import pytest

from pa import config
from pa import dashboard as d
from pa.db import connect

BUILT = date(2026, 10, 17)


def page_data(page: str) -> dict:
    """The JSON that the page's script reads."""
    raw = page.split("const DATA = ", 1)[1].split(";\n", 1)[0]
    return json.loads(raw)


def test_delta_tone_depends_on_meaning():
    assert d.delta_tone(5, higher_is_better=True) == "good"
    assert d.delta_tone(5, higher_is_better=False) == "bad"
    assert d.delta_tone(-5, higher_is_better=False) == "good"
    assert d.delta_tone(-5, higher_is_better=True) == "bad"
    assert d.delta_tone(0, higher_is_better=True) == "neutral"
    assert d.delta_tone(float("nan"), higher_is_better=True) == "neutral"


def test_relative_delta_text_and_missing_reference():
    up = d.relative_delta(110, 100, "June 2018")
    assert (up.text, up.tone) == ("▲ +10.0% vs June 2018", "good")
    down = d.relative_delta(90, 100, "June 2018")
    assert (down.text, down.tone) == ("▼ -10.0% vs June 2018", "bad")
    assert d.relative_delta(1, None, "x").text == "▬ n/a vs x"
    assert d.relative_delta(1, 0, "x").tone == "neutral"
    assert d.relative_delta(1, float("nan"), "x").tone == "neutral"


def test_absolute_delta_late_share_rise_is_bad():
    r = d.absolute_delta(0.034, 0.012, "June", "pp", 100, False, 1)
    assert (r.text, r.tone) == ("▲ +2.2 pp vs June", "bad")
    flat = d.absolute_delta(4.29, 4.29, "June", "pts", 1, True, 2)
    assert (flat.text, flat.tone) == ("▬ 0.00 pts vs June", "neutral")


def test_cell_tone_margins():
    assert d.cell_tone(0.09, 0.068, False, d.LATE_MARGIN) == "bad"
    assert d.cell_tone(0.05, 0.068, False, d.LATE_MARGIN) == "good"
    assert d.cell_tone(0.07, 0.068, False, d.LATE_MARGIN) == ""
    assert d.cell_tone(3.8, 4.1, True, d.REVIEW_MARGIN) == "bad"
    assert d.cell_tone(4.4, 4.1, True, d.REVIEW_MARGIN) == "good"
    assert d.cell_tone(None, 4.1, True, d.REVIEW_MARGIN) == ""


def test_labels_and_formats():
    assert d.humanize_category("health_beauty") == "Health beauty"
    assert d.state_label("SP") == "São Paulo (SP)"
    assert d.state_label("ZZ") == "ZZ (ZZ)"
    assert d.fmt_brl(1_039_783.58) == "BRL 1.04M"
    assert d.fmt_brl(249_393.44) == "BRL 249k"
    assert d.fmt_brl(166.8191) == "BRL 166.82"
    assert d.fmt_pct(float("nan")) == "n/a"
    assert d.fmt_score(float("nan")) == "n/a"
    assert d.fmt_score(4.2899) == "4.29"
    assert d.fmt_int(6233) == "6,233"
    assert d.fmt_pct(0.0338, 1) == "3.4%"
    assert d.month_label(pd.Timestamp("2018-07-01")) == "July 2018"


def test_month_cards_on_dense_june(dense_con):
    b = d.load_blocks(dense_con)
    months = d.month_cards(b["monthly"], "2017-06-01", b["trend"])
    # the thin July 2017 comes after the last complete month and is left out
    assert [m["label"] for m in months] == [
        "March 2017", "April 2017", "May 2017", "June 2017",
    ]  # fmt: skip
    june = months[-1]
    assert june["gmv"]["text"] == "BRL 3.3k" and june["gmv"]["short"] == "3.3k"
    # June 3300 vs May 200 = +1550%; no June 2016 data -> n/a
    assert june["gmv"]["prev"] == {"text": "▲ +1550.0% vs May 2017", "tone": "good"}
    assert june["gmv"]["year"] == {"text": "▬ n/a vs Jun 2016", "tone": "neutral"}
    assert june["gmv"]["year_value"] is None
    assert [m["gmv"]["value"] for m in months] == [385.0, 90.0, 200.0, 3300.0]
    assert june["late_share"]["text"] == "3.3%"  # 1 late of 30
    assert june["late_share"]["prev"] == {
        "text": "▲ +3.3 pp vs May 2017",
        "tone": "bad",
    }
    assert (june["late_orders"], june["delivered_orders"]) == ("1", "30")
    assert june["avg_review"]["text"] == "3.93"  # (2 + 28 * 4) / 29
    assert june["avg_review"]["prev"]["tone"] == "bad"


def test_month_cards_match_the_kpi_query(dense_con):
    b = d.load_blocks(dense_con)
    cur = b["kpi"].set_index("period").loc["current"]
    last = d.month_cards(b["monthly"], cur.month_start, b["trend"])[-1]
    for key in d.METRIC_NAMES:
        assert last[key]["value"] == pytest.approx(cur[key]), key


def test_month_cards_compare_by_calendar_not_by_row():
    monthly = pd.DataFrame(
        {
            "month_start": pd.to_datetime(["2017-07-01", "2018-05-01", "2018-07-01"]),
            "orders": [10, 15, 20],
            "gmv": [100.0, 150.0, 300.0],
            "aov": [10.0, 10.0, 15.0],
            "delivered_orders": [10, 15, 20],
            "late_orders": [1, 1, 1],
            "late_share": [0.1, 1 / 15, 0.05],
            "avg_review": [4.0, float("nan"), 4.2],
        }
    )
    trend = pd.DataFrame(
        {
            "week_start": pd.to_datetime(["2018-07-30", "2018-07-02"]),
            "orders": [9, 5],
            "is_complete_week": [1, 1],
        }
    )
    jul17, may, jul = d.month_cards(monthly, "2018-07-01", trend)
    # June 2018 is missing: the row before (May) must not be used instead
    assert jul["gmv"]["prev"]["text"] == "▬ n/a vs Jun 2018"
    assert jul["gmv"]["year"]["text"] == "▲ +200.0% vs Jul 2017"
    assert jul["late_share"]["year"]["tone"] == "good"
    assert may["avg_review"]["value"] is None and may["avg_review"]["text"] == "n/a"
    # the peak week starts on 30 July, but most of it is in August
    assert [m["tag"] for m in (jul17, may, jul)] == ["", "", ""]


def test_no_complete_month_is_an_error(olist_con):
    blocks = d.load_blocks(olist_con)
    with pytest.raises(ValueError, match="no complete month"):
        d.build_html(blocks)


def test_build_html_contains_required_parts(dense_con):
    page = d.build_html(d.load_blocks(dense_con), generated=BUILT)
    assert "Olist, CC BY-NC-SA 4.0" in page
    assert "2017-03-05 to 2017-07-01 (analysis window)" in page
    assert "Updated:</b> 2026-10-17" in page
    assert "simulated" in page
    assert "cell-bad" in page
    assert "Health beauty" in page and "Rio de Janeiro (RJ)" in page
    data = page_data(page)
    assert data["months"][-1]["gmv"]["text"] == "BRL 3.3k"
    # every id the script looks up exists in the page
    markup, script = page.split('<script type="module">')
    for name in set(re.findall(r'\$\("#([\w-]+)"\)', script)):
        assert f'id="{name}"' in markup, name


def test_author_is_named_in_the_header(dense_con):
    page = d.build_html(d.load_blocks(dense_con), generated=BUILT)
    header = page.split('<header class="head">')[1].split("</header>")[0]
    assert "by Anastasia Kalugina" in header


def test_link_preview_picture_exists(dense_con):
    page = d.build_html(d.load_blocks(dense_con), generated=BUILT)
    url = re.search(r'og:image" content="([^"]+)"', page)[1]
    assert url.startswith(d.SITE_URL)
    assert (config.ROOT / "reports" / url.removeprefix(d.SITE_URL + "/")).exists()


def test_page_is_self_contained(dense_con):
    page = d.build_html(d.load_blocks(dense_con), generated=BUILT)
    assert not re.search(r"(?:src|href)=|url\((?!data:)|@import", page)
    assert "font-variant-numeric: tabular-nums" in page
    assert "base64," in page and "Montserrat" in page


def test_script_json_cannot_close_the_script_tag():
    text = d._script_json({"x": "</script><b>"})
    assert "</script>" not in text
    assert json.loads(text) == {"x": "</script><b>"}


def test_headlines_come_from_the_data(dense_con):
    blocks = d.load_blocks(dense_con)
    s = d.story(blocks)
    # June 2017 on the dense fixture: GMV 3300, May GMV 200 (the reference,
    # because June 2016 has no data), late 1/30 vs 0 in May
    assert s["headline"] == (
        "June 2017: GMV BRL 3.3k, up 1550.0% on May 2017; "
        "late deliveries rose to 3.3% from 0.0% in May 2017"
    )
    # pooled 12-month late share: 2 late of 35 delivered (Mar, Apr, May, Jun)
    assert s["avg12"] == "5.7%"
    # median of the monthly shares 0.5, 0, 0, 1/30 is 1/60
    assert s["med12"] == "1.7%"
    assert "Mar 2017 – Jun 2017" in s["sowhat"] and "median month (1.7%)" in s["sowhat"]
    assert "5.7%" in s["sowhat"]
    assert "of 1,000 orders reach the customer" in s["funnel_title"]
    page = d.build_html(blocks, generated=BUILT)
    assert s["headline"] in page
    # change the data and the headline changes with it
    blocks["kpi"].loc[blocks["kpi"].period == "current", "gmv"] = 6600.0
    assert "BRL 6.6k" in d.story(blocks)["headline"]


def test_titles_name_the_right_state_and_sellers(dense_con):
    blocks = d.load_blocks(dense_con)
    blocks["state"] = pd.DataFrame(
        {
            "rank": [1, 2, 3],
            "state": ["SP", "RJ", "AL"],
            "gmv": [9.0, 5.0, 1.0],
            "late_share": [0.045, 0.121, 0.215],
            "benchmark_late_share": 0.068,
        }
    )
    blocks["seller"] = pd.DataFrame(
        {"late_share": [0.105, 0.07, 0.03], "benchmark_late_share": 0.068}
    )
    s = d.story(blocks)
    # the biggest late market, not the state with the highest share
    assert s["state_title"] == (
        "Rio de Janeiro is second in sales, and 12.1% of its orders arrive late"
    )
    assert s["seller_title"].startswith("Call first: 1 of the 3 biggest sellers")
    blocks["state"]["late_share"] = 0.05
    blocks["seller"]["late_share"] = 0.05
    s = d.story(blocks)
    assert s["state_title"].startswith("No state")
    assert s["seller_title"].startswith("None of the 3")


@pytest.mark.parametrize(
    ("reviews", "expected"),
    [([4.3, 4.1, 3.8], "reviews were lower"), ([3.8, 4.1, 4.3], "month by month")],
)
def test_link_title_is_claimed_only_when_the_data_show_it(dense_con, reviews, expected):
    blocks = d.load_blocks(dense_con)
    m = blocks["monthly"]
    blocks["monthly"] = m[m.month_start != "2017-04-01"].head(3).copy()
    blocks["monthly"]["late_share"] = [0.02, 0.08, 0.19]
    blocks["monthly"]["avg_review"] = reviews
    s = d.story(blocks)
    assert expected in s["link_title"]
    assert "not a cause" in s["link_note"]


def test_black_friday_date_and_peak_label():
    assert d.black_friday(2017) == date(2017, 11, 24)
    assert d.black_friday(2018) == date(2018, 11, 23)
    trend = pd.DataFrame(
        {
            "week_start": pd.to_datetime(["2017-11-13", "2017-11-20", "2017-11-27"]),
            "orders": [10, 50, 20],
            "gmv": [1.0, 5.0, 2.0],
            "is_complete_week": [1, 1, 1],
        }
    )
    pk = d.peak_week(trend)
    assert pk["name"] == "Black Friday week" and pk["orders"] == 50
    trend["week_start"] = pd.to_datetime(["2017-05-01", "2017-05-08", "2017-05-15"])
    assert d.peak_week(trend)["name"] == "Peak week"


def test_dots_always_add_up_to_1000():
    def funnel(total, open_, *lost):
        rows = [(1, "step", total), (4, "step", total - open_ - sum(lost))]
        rows += [(5 + i, "loss", n) for i, n in enumerate(lost)] + [(7, "open", open_)]
        return pd.DataFrame(rows, columns=["step_order", "kind", "orders"])

    real = d.dot_counts(funnel(99_092, 1_699, 580, 602))
    assert real == {"delivered": 971, "progress": 17, "lost": 12}
    for args in ((7, 1, 1, 1), (3, 0, 0, 0), (999, 333, 333, 1)):
        counts = d.dot_counts(funnel(*args))
        assert sum(counts.values()) == 1000
        assert d.dots_svg(counts).count("<circle") == 1000


def test_tile_map_covers_every_state_once():
    assert set(d.TILES) == set(d.STATE_NAMES) and len(d.TILES) == 27
    assert len(set(d.TILES.values())) == 27  # no two states share a tile


def test_tile_colour_follows_meaning():
    assert d.tile_color(0.068, 0.068) == d.COLORS["neutral_tile"]
    assert d.tile_color(0.30, 0.068) == d.COLORS["late"]
    assert d.tile_color(float("nan"), 0.068) == d.COLORS["neutral_tile"]
    assert d._mix("#000000", "#FFFFFF", 0.5) == "#808080"


def test_text_contrast():
    def lum(h):
        def f(c):
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

        r, g, b = (f(int(h[i : i + 2], 16) / 255) for i in (1, 3, 5))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    def ratio(fg, bg):
        hi, lo = sorted((lum(fg), lum(bg)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    c = d.COLORS
    pairs = [
        ("ink", "page"), ("muted", "page"), ("late_text", "page"),
        ("good_text", "page"), ("on_late", "late"), ("on_late", "amber"),
        ("on_plum", "plum"), ("late_on_plum", "plum"), ("good_on_plum", "plum"),
        ("ink", "late_tint"), ("ink", "good_tint"), ("ink", "good"),
    ]  # fmt: skip
    for fg, bg in pairs:
        assert ratio(c[fg], c[bg]) >= 4.5, (fg, bg)


def test_gmv_cells_use_compact_format():
    values = [1_432_213.38, 249_393.44, 999_600.0, 9_960.0, 9_743.72, 1_000.0, 999.5]
    df = pd.DataFrame(
        {
            "gmv": values,
            "orders": 10,
            "late_share": 0.05,
            "avg_review": 4.0,
            "benchmark_late_share": 0.05,
            "benchmark_review": 4.0,
        }
    )
    page = d.two_column_table(df, "Name", [f"row {i}" for i in range(len(values))])
    cells = re.findall(r'class="num">([^<]+)<', page)
    assert cells == ["1.43M", "249k", "1.00M", "10k", "9.7k", "1.0k", "999.50"]
    # both halves share one bar scale: only the largest row has the full bar
    assert page.count("width:48.0%") == 1


def test_sellers_are_sorted_by_late_share_and_marked():
    df = pd.DataFrame(
        {
            "seller_id": ["aaaaaaaa1", "bbbbbbbb2", "cccccccc3"],
            "seller_state": ["SP", None, "RJ"],
            "gmv": [300.0, 200.0, 100.0],
            "orders": [3, 2, 1],
            "late_share": [0.03, 0.105, 0.07],
            "avg_review": [4.2, 3.5, 4.1],
            "benchmark_late_share": 0.068,
            "benchmark_review": 4.12,
        }
    )
    page = d.sellers_html(df)
    assert re.findall(r"<span>([abc]{8})</span>", page) == [
        "bbbbbbbb", "cccccccc", "aaaaaaaa",
    ]  # fmt: skip
    assert page.count('class="bad"') == 1  # 7.0% is within 1 pp of the average
    assert "3.50 ▼" in page and page.count("▼") == 1


def test_cli_writes_html(dense_db_file, tmp_path):
    html_path = tmp_path / "out" / "dash.html"
    assert d.main(["--db", str(dense_db_file), "--html", str(html_path)]) == 0
    assert html_path.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    # the database file was only read
    con = connect(dense_db_file, read_only=True)
    assert con.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 38
    con.close()


def test_cli_missing_database(tmp_path, capsys):
    code = d.main(["--db", str(tmp_path / "nope.duckdb")])
    assert code == 1
    assert "missing" in capsys.readouterr().err


def test_cli_png_without_playwright(dense_db_file, tmp_path, monkeypatch, capsys):
    monkeypatch.setitem(__import__("sys").modules, "playwright.sync_api", None)
    args = ["--db", str(dense_db_file), "--html", str(tmp_path / "d.html")]
    assert d.main([*args, "--png", str(tmp_path / "d.png")]) == 1
    assert (tmp_path / "d.html").exists()  # the page itself is still written
    assert "playwright is not installed" in capsys.readouterr().err
