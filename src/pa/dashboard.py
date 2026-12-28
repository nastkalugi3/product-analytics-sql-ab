"""Sales & Operations dashboard for Olist: SQL blocks -> one self-contained page.

Run: python -m pa.dashboard
Every number comes from the queries in sql/dashboard/. This module formats them,
compares each month with the month before and the same month a year ago, writes the
headlines from the data at build time (nothing is typed in by hand) and fills the
page. The look lives in web/dashboard.css, the month charts in web/dashboard.js.

The requirements for the page are in docs/dashboard_spec.md (a simulated brief),
the design reasons are in docs/dashboard_design.md.
"""

import argparse
import base64
import html
import json
import sys
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from pa import config
from pa.db import connect, run_sql

WEB_DIR = Path(__file__).parent / "web"

# Link preview (LinkedIn, messengers): the picture address must be absolute.
SITE_URL = "https://nastkalugi3.github.io/product-analytics-sql-ab/reports"
SHARE_PNG = "olist_dashboard_share.png"
SHARE_TEXT = (
    "Interactive dashboard on 99k marketplace orders: sales, late deliveries "
    "and reviews, month by month. By Anastasia Kalugina."
)

# Sports x Factor palette. Orange always means "late or worse than average", blue
# means "better", plum is sales, grey is context. Orange and blue stay apart for
# colour-blind readers; signs, arrows and labels repeat the meaning anyway.
COLORS = {
    "page": "#F1F1EF",
    "ink": "#2B2B2D",
    "muted": "#5E585B",
    "line": "#E2E0DC",
    "line_grey": "#9A9396",
    "grey": "#CFCBC8",
    "late": "#EA6A3D",
    "on_late": "#1F1F21",  # text on orange: white would be only 3.2:1
    "late_text": "#B8431A",  # orange text on a light surface
    "late_tint": "#F9D9CA",
    "late_wash": "#FBEDE6",
    "late_on_plum": "#F3A07F",
    "good": "#83A0C8",
    "good_text": "#3D5C92",
    "good_tint": "#DFE7F2",
    "good_on_plum": "#B9CCE8",
    "progress": "#4A78BE",
    "plum": "#45343A",
    "plum_light": "#7A666D",
    "on_plum": "#CFC5C6",
    "amber": "#F29C2B",
    "neutral_tile": "#E9E7E4",
}

# A cell is tinted only when it differs from the all-orders average by more than
# these margins (simulated thresholds, see docs/dashboard_spec.md).
LATE_MARGIN = 0.01  # 1 percentage point
REVIEW_MARGIN = 0.10  # 0.1 score points
HIGH_LATE_MONTH = 0.10  # months above this late share are orange in the chart
FEW_ORDERS = 200  # states below this get a dashed outline: their share is noisy

BLOCKS = {
    "kpi": "dashboard/01_kpi_cards",
    "funnel": "dashboard/02_funnel",
    "trend": "dashboard/03_weekly_trend",
    "category": "dashboard/04_category_table",
    "state": "dashboard/05_state_table",
    "seller": "dashboard/06_seller_table",
    "monthly": "dashboard/07_monthly_series",
    "review": "dashboard/08_late_vs_ontime",
    "meta": "dashboard/00_meta",
}

METRIC_NAMES = {
    "gmv": "GMV",
    "orders": "Orders",
    "aov": "Average order value",
    "late_share": "Late deliveries",
    "avg_review": "Average review (1–5)",
}

STATE_NAMES = {
    "AC": "Acre",
    "AL": "Alagoas",
    "AM": "Amazonas",
    "AP": "Amapá",
    "BA": "Bahia",
    "CE": "Ceará",
    "DF": "Distrito Federal",
    "ES": "Espírito Santo",
    "GO": "Goiás",
    "MA": "Maranhão",
    "MG": "Minas Gerais",
    "MS": "Mato Grosso do Sul",
    "MT": "Mato Grosso",
    "PA": "Pará",
    "PB": "Paraíba",
    "PE": "Pernambuco",
    "PI": "Piauí",
    "PR": "Paraná",
    "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte",
    "RO": "Rondônia",
    "RR": "Roraima",
    "RS": "Rio Grande do Sul",
    "SC": "Santa Catarina",
    "SE": "Sergipe",
    "SP": "São Paulo",
    "TO": "Tocantins",
}

# Brazil as equal tiles (column, row), roughly where each state is on the map.
TILES = {
    "RR": (1, 0), "AP": (3, 0),
    "AM": (1, 1), "PA": (2, 1), "MA": (3, 1), "CE": (4, 1), "RN": (5, 1),
    "AC": (0, 2), "RO": (1, 2), "MT": (2, 2), "TO": (3, 2), "PI": (4, 2), "PB": (5, 2),
    "MS": (2, 3), "GO": (3, 3), "BA": (4, 3), "PE": (5, 3),
    "DF": (3, 4), "MG": (4, 4), "AL": (5, 4),
    "SP": (3, 5), "RJ": (4, 5), "SE": (5, 5),
    "PR": (3, 6), "ES": (4, 6),
    "RS": (2, 7), "SC": (3, 7),
}  # fmt: skip


@dataclass(frozen=True)
class Delta:
    """One comparison with another month."""

    text: str  # for example "▲ +2.1% vs Jun 2018"
    tone: str  # good | bad | neutral


# ---------------------------------------------------------------- formatting


def fmt_score(x: float) -> str:
    return "n/a" if x is None or pd.isna(x) else f"{x:.2f}"


def fmt_int(x) -> str:
    return f"{int(x):,}"


def fmt_brl(x: float) -> str:
    """Money with a compact scale: BRL 1.04M, BRL 249k, BRL 9.7k, BRL 166.82.

    From 1,000 up the value always has a k or M suffix; below 1,000 it is shown
    with cents (used for the average order value).
    """
    if x >= 999_500:
        return f"BRL {x / 1e6:.2f}M"
    if x >= 1e3:
        k = x / 1e3
        return f"BRL {k:.0f}k" if round(k, 1) >= 10 else f"BRL {k:.1f}k"
    return f"BRL {x:,.2f}"


def fmt_pct(x: float, digits: int = 1) -> str:
    if x is None or pd.isna(x):
        return "n/a"
    return f"{100 * x:.{digits}f}%"


def humanize_category(name: str) -> str:
    """'health_beauty' -> 'Health beauty'."""
    return name.replace("_", " ").capitalize()


def state_label(code: str) -> str:
    return f"{STATE_NAMES.get(code, code)} ({code})"


def month_label(ts) -> str:
    return pd.Timestamp(ts).strftime("%B %Y")


def month_short(ts) -> str:
    return pd.Timestamp(ts).strftime("%b %Y")


# --------------------------------------------------------------- calculations


def delta_tone(change: float, higher_is_better: bool, eps: float = 0.0) -> str:
    """Colour by meaning: a rise is good only when higher is better."""
    if change is None or pd.isna(change) or abs(change) <= eps:
        return "neutral"
    return "good" if (change > 0) == higher_is_better else "bad"


def _arrow(change: float) -> str:
    return "▲" if change > 0 else "▼" if change < 0 else "▬"


def relative_delta(cur, ref, label: str, higher_is_better: bool = True) -> Delta:
    """Percent change cur vs ref, as a Delta. Missing/zero reference -> n/a."""
    if ref is None or pd.isna(ref) or ref == 0 or cur is None or pd.isna(cur):
        return Delta(f"▬ n/a vs {label}", "neutral")
    change = cur / ref - 1
    shown = round(100 * change, 1)
    return Delta(
        f"{_arrow(shown)} {shown:+.1f}% vs {label}",
        delta_tone(shown, higher_is_better),
    )


def absolute_delta(
    cur, ref, label: str, unit: str, scale: float, higher_is_better: bool, digits: int
) -> Delta:
    """Difference cur - ref (times `scale`, shown with `unit`) as a Delta."""
    if ref is None or pd.isna(ref) or cur is None or pd.isna(cur):
        return Delta(f"▬ n/a vs {label}", "neutral")
    shown = round(scale * (cur - ref), digits)
    number = f"{shown:+.{digits}f}" if shown else f"{0:.{digits}f}"
    return Delta(
        f"{_arrow(shown)} {number} {unit} vs {label}",
        delta_tone(shown, higher_is_better),
    )


def cell_tone(value, benchmark, higher_is_better: bool, margin: float) -> str:
    """'good' / 'bad' when the value beats / trails the benchmark by > margin."""
    if value is None or pd.isna(value) or pd.isna(benchmark):
        return ""
    diff = value - benchmark
    if abs(diff) <= margin:
        return ""
    return "good" if (diff > 0) == higher_is_better else "bad"


def black_friday(year: int) -> date:
    """Day after the fourth Thursday of November."""
    nov1 = date(year, 11, 1)
    first_thursday = nov1 + timedelta(days=(3 - nov1.weekday()) % 7)
    return first_thursday + timedelta(days=21 + 1)


def peak_week(trend: pd.DataFrame) -> dict:
    """Peak complete week and whether it contains Black Friday."""
    t = trend[trend.is_complete_week == 1]
    row = t.loc[t.orders.idxmax()]
    start = pd.Timestamp(row.week_start).date()
    bf = black_friday(start.year)
    is_bf = start <= bf <= start + timedelta(days=6)
    name = "Black Friday week" if is_bf else "Peak week"
    return {"start": start, "orders": int(row.orders), "name": name}


# ------------------------------------------------------------- months for the JS


def month_cards(monthly: pd.DataFrame, last_month, trend: pd.DataFrame) -> list[dict]:
    """One dict per month up to `last_month`: values, texts and deltas, ready to show.

    The page only switches between these dicts, so every comparison the reader can
    reach is computed here and covered by tests.
    """
    m = monthly[monthly.month_start <= pd.Timestamp(last_month)]
    by_month = {pd.Timestamp(r.month_start): r for r in m.itertuples()}
    peak = peak_week(trend)

    def metric(row, key, prev, year, pl, yl) -> dict:
        cur, p, y = (getattr(r, key, None) for r in (row, prev, year))
        if key == "late_share":
            fmt = fmt_pct
            deltas = [absolute_delta(cur, p, pl, "pp", 100, False, 1)]
            deltas += [absolute_delta(cur, y, yl, "pp", 100, False, 1)]
        elif key == "avg_review":
            fmt = fmt_score
            deltas = [absolute_delta(cur, p, pl, "pts", 1, True, 2)]
            deltas += [absolute_delta(cur, y, yl, "pts", 1, True, 2)]
        else:
            fmt = fmt_int if key == "orders" else fmt_brl
            deltas = [relative_delta(cur, p, pl), relative_delta(cur, y, yl)]
        has_year = y is not None and pd.notna(y)
        return {
            "value": None if pd.isna(cur) else float(cur),
            "text": fmt(cur),
            "short": fmt(cur).removeprefix("BRL "),
            "year_value": float(y) if has_year else None,
            "year_text": fmt(y) if has_year else "",
            "prev": asdict(deltas[0]),
            "year": asdict(deltas[1]),
        }

    out = []
    for start, row in by_month.items():
        before = start - pd.DateOffset(months=1)
        year = start - pd.DateOffset(years=1)
        refs = (by_month.get(before), by_month.get(year))
        labels = (month_short(before), month_short(year))
        # the week can start in the month before, so use its middle (Thursday)
        has_peak = (peak["start"] + timedelta(days=3)).strftime("%Y-%m") == (
            start.strftime("%Y-%m")
        )
        out.append(
            {
                "label": month_label(start),
                "tick": f"{start:%b}" + (f" ’{start:%y}" if start.month == 1 else ""),
                "tag": peak["name"].removesuffix(" week") if has_peak else "",
                "note": (
                    f"{peak['name']} of {peak['start']:%d %b}: "
                    f"{fmt_int(peak['orders'])} orders"
                    if has_peak
                    else ""
                ),
                "late_orders": fmt_int(row.late_orders),
                "delivered_orders": fmt_int(row.delivered_orders),
                **{k: metric(row, k, *refs, *labels) for k in METRIC_NAMES},
            }
        )
    if not out:
        raise ValueError("no complete month in the analysis window (see sql D1)")
    return out


# ------------------------------------------------------------------ headlines


def _risen(x: float, up: str, down: str) -> str:
    return up if x > 0 else down


def _rank_words(rank: int) -> str:
    words = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth"}
    return words.get(rank, f"no. {rank}")


def late_review_link(monthly: pd.DataFrame, last_month) -> tuple[float, int]:
    """Pearson correlation of monthly late share and average review, and n months."""
    m = monthly[monthly.month_start <= pd.Timestamp(last_month)]
    m = m.dropna(subset=["late_share", "avg_review"])
    if len(m) < 3:
        return float("nan"), len(m)
    return float(m.late_share.corr(m.avg_review)), len(m)


def story(blocks: dict[str, pd.DataFrame]) -> dict[str, str]:
    """All headlines and annotations, written from the query results."""
    kpi = blocks["kpi"].set_index("period")
    cur, prev = kpi.loc["current"], kpi.loc["previous_month"]
    if pd.isna(cur.month_start):
        raise ValueError("no complete month in the analysis window (see sql D1)")
    year = kpi.loc["same_month_last_year"]
    monthly = blocks["monthly"]
    cm, pm = month_label(cur.month_start), month_short(prev.month_start)

    # page headline: GMV against a year ago (or the previous month), late share
    if pd.notna(year.gmv) and year.gmv > 0:
        ref_gmv, ref_name = year.gmv, month_label(year.month_start)
    else:
        ref_gmv, ref_name = prev.gmv, month_label(prev.month_start)
    chg = 100 * (cur.gmv / ref_gmv - 1)
    head = (
        f"{cm}: GMV {fmt_brl(cur.gmv)}, {_risen(chg, 'up', 'down')} "
        f"{abs(chg):.1f}% on {ref_name}"
    )
    if pd.notna(prev.late_share):
        d_pp = cur.late_share - prev.late_share
        head += (
            f"; late deliveries {_risen(d_pp, 'rose', 'fell')} to "
            f"{fmt_pct(cur.late_share)} from {fmt_pct(prev.late_share)} in {pm}"
        )
    else:
        head += f"; late deliveries at {fmt_pct(cur.late_share)}"

    # so-what: put the late-share move in context of the 12-month level
    upto = monthly[monthly.month_start <= pd.Timestamp(cur.month_start)]
    last12 = upto.tail(12)
    avg12 = last12.late_orders.sum() / last12.delivered_orders.sum()
    low = upto.loc[upto.late_share.idxmin()]
    med12 = last12.late_share.median()
    period = (
        f"{month_short(last12.month_start.iloc[0])} – {month_short(cur.month_start)}"
    )
    ctx = (
        f"the 12-month pooled late share ({period}: {fmt_pct(avg12)}, all late orders "
        f"over all delivered orders) and the median month ({fmt_pct(med12)})"
    )
    cm_short = month_short(cur.month_start)
    below = cur.late_share < min(avg12, med12)
    if pd.Timestamp(low.month_start) == pd.Timestamp(prev.month_start):
        sowhat = (
            f"{pm} had the lowest late share of any month in the window "
            f"({fmt_pct(low.late_share)}), so the rise looks bigger than it is: "
            f"{cm_short} is {'still below both' if below else 'compared with'} {ctx}."
        )
    else:
        sowhat = (
            f"The lowest month was {month_short(low.month_start)} "
            f"({fmt_pct(low.late_share)}); {cm_short} is "
            f"{'below both' if below else 'compared with'} {ctx}."
        )

    # late deliveries and reviews, month by month
    corr, n = late_review_link(monthly, cur.month_start)
    if corr < -0.5:
        link_title = "In months with more late deliveries, reviews were lower"
    else:
        link_title = "Late deliveries and reviews, month by month"
    link_note = f"Orange: months with more than {100 * HIGH_LATE_MONTH:.0f}% late."
    if pd.notna(corr):
        link_note += (
            f" Correlation {corr:.2f} over {n} months; it shows a link, not a cause."
        )

    # orders that reach the customer, and the biggest drop between two steps
    f = blocks["funnel"]
    steps = f[f.kind == "step"].reset_index(drop=True)
    drops = steps.orders.shift(1) - steps.orders
    k = int(drops.iloc[1:].idxmax())
    reach = dot_counts(f)
    funnel_title = f"{reach['delivered']} of 1,000 orders reach the customer"
    funnel_note = (
        f"Biggest drop between two steps: {fmt_int(drops.iloc[k])} orders at "
        f"“{steps.stage.iloc[k]}”."
    )

    # tables
    cat = blocks["category"]
    worst = cat.loc[cat.avg_review.idxmin()]
    category_title = (
        f"The top {len(cat)} categories bring {fmt_pct(cat.share_of_gmv.sum())} of "
        f"GMV; {humanize_category(worst.category)} has the lowest review "
        f"({fmt_score(worst.avg_review)})"
    )
    # the biggest market (by GMV) that is clearly worse than the average
    st = blocks["state"].sort_values("rank")
    late_states = st[st.late_share - st.benchmark_late_share > LATE_MARGIN]
    if len(late_states):
        s = late_states.iloc[0]
        state_title = (
            f"{STATE_NAMES.get(s.state, s.state)} is {_rank_words(int(s['rank']))} "
            f"in sales, and {fmt_pct(s.late_share)} of its orders arrive late"
        )
    else:
        state_title = "No state is late clearly more often than average"
    sl = blocks["seller"]
    n_bad = int((sl.late_share - sl.benchmark_late_share > LATE_MARGIN).sum())
    if n_bad:
        seller_title = (
            f"Call first: {n_bad} of the {len(sl)} biggest sellers are late more "
            "often than average"
        )
    else:
        seller_title = f"None of the {len(sl)} biggest sellers is clearly late"
    rv = blocks["review"].set_index("is_late").avg_review
    plate = (
        f"Late orders score {fmt_score(rv.get(1))} on average, "
        f"on-time orders {fmt_score(rv.get(0))} (whole period)"
    )
    return {
        "headline": head,
        "sowhat": sowhat,
        "plate": plate,
        "link_title": link_title,
        "link_note": link_note,
        "funnel_title": funnel_title,
        "funnel_note": funnel_note,
        "category_title": category_title,
        "state_title": state_title,
        "seller_title": seller_title,
        "avg12": fmt_pct(avg12),
        "med12": fmt_pct(med12),
    }


# --------------------------------------------------------------- data loading


def load_blocks(con) -> dict[str, pd.DataFrame]:
    """Run every dashboard query once."""
    return {key: run_sql(con, name) for key, name in BLOCKS.items()}


# ------------------------------------------------------------------ HTML parts


def _mix(a: str, b: str, share: float) -> str:
    """Colour between hex colours a and b (share 0 gives a, 1 gives b)."""
    pairs = [(int(a[i : i + 2], 16), int(b[i : i + 2], 16)) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * share):02X}" for x, y in pairs)


def tile_color(late_share: float, benchmark: float) -> str:
    """Grey at the average, orange when later, blue when earlier.

    The colour is full at 9 percentage points from the average, so one extreme
    state does not wash out the others.
    """
    if pd.isna(late_share):
        return COLORS["neutral_tile"]
    diff = late_share - benchmark
    pole = COLORS["late"] if diff > 0 else COLORS["good"]
    return _mix(COLORS["neutral_tile"], pole, min(1.0, abs(diff) / 0.09))


def tile_map_svg(state: pd.DataFrame) -> str:
    """Late share by customer state on a map of equal tiles."""
    size, step = 58, 62
    out = []
    for r in state.itertuples():
        col, row = TILES[r.state]
        x, y = col * step, row * step
        few = r.orders < FEW_ORDERS
        tip = (
            f"{STATE_NAMES.get(r.state, r.state)}\nLate: {fmt_pct(r.late_share)}\n"
            f"Average review: {fmt_score(r.avg_review)}\n"
            f"{fmt_int(r.orders)} orders, {fmt_brl(r.gmv)}"
            + ("\nFew orders: read with care" if few else "")
        )
        edge = f' stroke="{COLORS["muted"]}" stroke-dasharray="3 3"' if few else ""
        fill = tile_color(r.late_share, r.benchmark_late_share)
        num = "n/a" if pd.isna(r.late_share) else f"{100 * r.late_share:.1f}"
        out.append(
            f'<g data-tip="{html.escape(tip)}"><rect x="{x}" y="{y}" width="{size}" '
            f'height="{size}" rx="8" fill="{fill}"'
            f'{edge}/><text class="code" x="{x + 29}" y="{y + 25}" '
            f'text-anchor="middle">{r.state}</text><text class="num" x="{x + 29}" '
            f'y="{y + 43}" text-anchor="middle">{num}</text></g>'
        )
    return (
        '<svg class="fluid" viewBox="-1 -1 370 494" role="img" '
        f'aria-label="Late deliveries by state, percent">{"".join(out)}</svg>'
    )


def dot_counts(funnel: pd.DataFrame) -> dict[str, int]:
    """Split 1,000 dots into lost, in progress and delivered.

    The rounding remainder goes to `delivered`, the largest group, so the dots
    always add up to 1,000.
    """
    total = funnel.loc[funnel.step_order == 1, "orders"].iloc[0]
    n = {
        kind: round(1000 * int(funnel.loc[funnel.kind == kind, "orders"].sum()) / total)
        for kind in ("open", "loss")
    }
    return {
        "delivered": 1000 - n["open"] - n["loss"],
        "progress": n["open"],
        "lost": n["loss"],
    }


def dots_svg(counts: dict[str, int]) -> str:
    """1,000 dots, filled column by column: delivered, in progress, lost."""
    rows, step = 25, 12
    fill = {"delivered": "grey", "progress": "progress", "lost": "late"}
    order = [COLORS[fill[k]] for k in fill for _ in range(counts[k])]
    dots = "".join(
        f'<circle cx="{(i // rows + 0.5) * step:g}" cy="{(i % rows + 0.5) * step:g}" '
        f'r="4" fill="{c}"/>'
        for i, c in enumerate(order)
    )
    label = ", ".join(f"{k} {v}" for k, v in counts.items())
    return (
        f'<svg class="fluid" viewBox="0 0 {1000 // rows * step} {rows * step}" '
        f'role="img" aria-label="Of 1,000 orders: {label}">{dots}</svg>'
    )


def table_html(df: pd.DataFrame, first_col: str, labels: list[str], top: float) -> str:
    """Name, GMV with an inline bar, orders, late %, review (the last two tinted)."""
    rows = []
    for r, label in zip(df.itertuples(), labels, strict=True):
        late = cell_tone(r.late_share, r.benchmark_late_share, False, LATE_MARGIN)
        rev = cell_tone(r.avg_review, r.benchmark_review, True, REVIEW_MARGIN)
        rows.append(
            f"<tr><td>{html.escape(label)}</td>"
            f'<td><i style="width:{48 * r.gmv / top:.1f}%"></i>'
            f'<span class="num">{fmt_brl(r.gmv).removeprefix("BRL ")}</span></td>'
            f"<td>{fmt_int(r.orders)}</td>"
            f'<td class="cell-{late}">{fmt_pct(r.late_share)}</td>'
            f'<td class="cell-{rev}">{fmt_score(r.avg_review)}</td></tr>'
        )
    head = "".join(
        f"<th>{h}</th>" for h in (first_col, "GMV, BRL", "Orders", "Late", "Review")
    )
    return (
        f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )


def two_column_table(df: pd.DataFrame, first_col: str, labels: list[str]) -> str:
    """One ranking split into two halves that share the same bar scale."""
    half = (len(df) + 1) // 2
    top = df.gmv.max() or 1.0
    parts = [(df.iloc[:half], labels[:half]), (df.iloc[half:], labels[half:])]
    cols = "".join(
        f"<div>{table_html(d, first_col, names, top)}</div>" for d, names in parts
    )
    return f'<div class="cols">{cols}</div>'


def sellers_html(seller: pd.DataFrame) -> str:
    """The biggest sellers, most late first, with the all-orders average marked."""
    df = seller.sort_values(["late_share", "gmv"], ascending=False)
    bench = df.benchmark_late_share.iloc[0]
    scale = 1.05 * max(df.late_share.max(), bench) or 1.0
    line = f'<b style="left:{100 * bench / scale:.1f}%"></b>'
    out = [
        '<div class="srow h"><span>Seller</span><span>GMV</span><span></span>'
        "<span>Late</span><span>Review</span></div>"
    ]
    for r in df.itertuples():
        late = cell_tone(r.late_share, bench, False, LATE_MARGIN)
        low = cell_tone(r.avg_review, r.benchmark_review, True, REVIEW_MARGIN) == "bad"
        tip = (
            f"Seller {r.seller_id[:8]} ({r.seller_state or '?'})\n"
            f"Late: {fmt_pct(r.late_share)}\n"
            f"Average review: {fmt_score(r.avg_review)}\n"
            f"{fmt_int(r.orders)} orders, {fmt_brl(r.gmv)}"
        )
        share = 0 if pd.isna(r.late_share) else 100 * r.late_share / scale
        out.append(
            f'<div class="srow" data-tip="{html.escape(tip)}">'
            f"<span>{html.escape(r.seller_id[:8])}</span>"
            f"<span>{fmt_brl(r.gmv).removeprefix('BRL ')}</span>"
            f'<div class="lane"><i class="{"bad" if late == "bad" else ""}" '
            f'style="width:{share:.1f}%"></i>{line}</div>'
            f"<span>{fmt_pct(r.late_share)}</span>"
            f'<span class="{"low" if low else ""}">'
            f"{fmt_score(r.avg_review)}{' ▼' if low else ''}</span></div>"
        )
    return "".join(out)


def _script_json(data: dict) -> str:
    """JSON that is safe inside a <script> tag."""
    return json.dumps(data, ensure_ascii=False, allow_nan=False).replace("</", "<\\/")


def _css() -> str:
    """Font (embedded, so the page needs no network), colour variables, styles."""
    font = (WEB_DIR / "montserrat-latin-wght-normal.woff2").read_bytes()
    face = (
        "@font-face{font-family:Montserrat;font-weight:100 900;"
        "src:url(data:font/woff2;base64,"
        f"{base64.b64encode(font).decode()}) format('woff2')}}"
    )
    names = ";".join(f"--{k.replace('_', '-')}:{v}" for k, v in COLORS.items())
    css = (WEB_DIR / "dashboard.css").read_text(encoding="utf-8")
    return f"{face}\n:root{{{names}}}\n{css}"


def build_html(blocks: dict[str, pd.DataFrame], generated: date | None = None) -> str:
    """Assemble the whole page as one HTML string without external files."""
    generated = generated or date.today()
    s = {k: html.escape(v) for k, v in story(blocks).items()}
    last_month = blocks["kpi"].set_index("period").loc["current"].month_start
    data = {
        "months": month_cards(blocks["monthly"], last_month, blocks["trend"]),
        "names": METRIC_NAMES,
        "colors": COLORS,
        "high_late": HIGH_LATE_MONTH,
    }
    meta = blocks["meta"].iloc[0]
    cat, state, seller = blocks["category"], blocks["state"], blocks["seller"]
    bench = fmt_pct(cat.benchmark_late_share.iloc[0])
    bench_review = fmt_score(cat.benchmark_review.iloc[0])
    dots = dot_counts(blocks["funnel"])
    steps = "".join(
        f"<dt>{html.escape(r.stage)}</dt><dd>{fmt_int(r.orders)}</dd>"
        for r in blocks["funnel"].itertuples()
        if r.kind == "step"
    )
    first = pd.Timestamp(meta.first_order_date).strftime("%Y-%m-%d")
    last = pd.Timestamp(meta.last_order_date).strftime("%Y-%m-%d")
    tint_note = (
        f"Orange: worse than the average of all orders ({bench} late, review "
        f"{bench_review}) by more than {100 * LATE_MARGIN:.0f} pp or "
        f"{REVIEW_MARGIN:.1f} points. Blue: better by the same margin."
    )
    js = (WEB_DIR / "dashboard.js").read_text(encoding="utf-8")
    c = COLORS
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Olist: Sales &amp; Operations dashboard</title>
<meta property="og:type" content="website">
<meta property="og:title" content="Olist: Sales &amp; Operations dashboard">
<meta property="og:description" content="{SHARE_TEXT}">
<meta property="og:url" content="{SITE_URL}/dashboard/olist_dashboard.html">
<meta property="og:image" content="{SITE_URL}/figures/{SHARE_PNG}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="627">
<meta name="twitter:card" content="summary_large_image">
<style>{_css()}</style></head>
<body><main class="board">
<header class="head">
<div class="kick"><span>Olist marketplace, sales &amp; operations</span>
<span class="by">by Anastasia Kalugina</span></div>
<h1>{s["headline"]}</h1>
<p>{s["sowhat"]}</p>
</header>

<section class="tile sales">
<div class="row"><div><div class="lab" id="sales-lab"></div>
<div class="big" id="sales-val"></div><div id="sales-delta"></div></div>
<div class="seg" id="metric" role="group" aria-label="Metric in the chart">
<button data-metric="gmv" aria-pressed="true">GMV</button>
<button data-metric="orders" aria-pressed="false">Orders</button>
<button data-metric="aov" aria-pressed="false">Order value</button></div></div>
<div class="chart" id="sales-chart"></div>
<p class="sub">Choose a month here or in the chart below: every figure above the map
follows. Yellow tick: same month a year before.</p>
</section>

<section class="tile late"><div class="lab" id="late-lab"></div>
<div class="big" id="late-val"></div><div id="late-delta"></div>
<p>{s["plate"]}</p></section>

<div id="kpis" style="display:contents"></div>

<section class="tile wide"><h2>{s["link_title"]}</h2>
<p class="sub">{s["link_note"]}</p>
<div class="chart" id="link-chart"></div></section>

<section class="tile map"><h2>{s["state_title"]}</h2>
<p class="sub">Late deliveries by customer state, %. Whole period.</p>
{tile_map_svg(state)}
<div class="key"><span><i style="background:{c["late"]}"></i>late more often
than the {bench} average</span>
<span><i style="background:{c["good"]}"></i>less often</span>
<span><i style="border:1px dashed {c["muted"]}"></i>under {FEW_ORDERS} orders</span>
</div></section>

<section class="tile sellers"><h2>{s["seller_title"]}</h2>
<p class="sub">{len(seller)} biggest sellers by GMV (BRL), most late first. Whole
period. Dashed line: average of all orders, {bench}.</p>
{sellers_html(seller)}</section>

<section class="tile reach"><h2>{s["funnel_title"]}</h2>
<p class="sub">One dot is about {fmt_int(round(meta.window_orders / 1000))} orders.
Whole period. {s["funnel_note"]}</p>
{dots_svg(dots)}
<ul><li><i style="background:{c["grey"]}"></i><b>{dots["delivered"]}</b>delivered</li>
<li><i style="background:{c["progress"]}"></i><b>{dots["progress"]}</b>in progress</li>
<li><i style="background:{c["late"]}"></i><b>{dots["lost"]}</b>canceled or
unavailable</li></ul>
<dl>{steps}</dl></section>

<section class="tile wide"><h2>{s["category_title"]}</h2>
<p class="sub">Whole period. {tint_note}</p>
{two_column_table(cat, "Category", [humanize_category(x) for x in cat.category])}
</section>

<details class="tile wide"><summary>All {len(state)} states as a table</summary>
{two_column_table(state, "State", [state_label(x) for x in state.state])}</details>

<footer class="foot"><b>Data source:</b> Olist Brazilian E-Commerce Public Dataset
(Kaggle); orders purchased {first} to {last} (analysis window),
{fmt_int(meta.window_orders)} orders, {fmt_int(meta.sales_orders)} of them sales orders
with total GMV {fmt_brl(meta.total_gmv)}. Data: Olist, CC BY-NC-SA 4.0. “Late” means
delivered after the estimated date. Months after {month_label(last_month)} are not
shown, because orders thin out at the end of the data. An order with items from several
categories or sellers counts once in each.<br>
<b>Requirements:</b> simulated for this portfolio project (no real client).
<b>Updated:</b> {generated:%Y-%m-%d} (static snapshot; refresh with
<code>python -m pa.dashboard</code>). Analysis: Anastasia Kalugina.</footer>
</main><div id="tip" role="status"></div>
<script type="module">const DATA = {_script_json(data)};
{js}</script></body></html>
"""


# ---------------------------------------------------------------- PNG preview


def screenshot(html_path: Path, png_path: Path, width: int = 1440) -> None:
    """Save a picture of the built page (README) and a link-preview picture.

    Uses Playwright, which is optional: `pip install playwright` and
    `playwright install chromium`. The picture is the page itself, so it cannot
    drift away from it.
    """
    from playwright.sync_api import sync_playwright

    png_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.goto(html_path.resolve().as_uri())
        page.evaluate("document.fonts.ready")
        page.screenshot(path=png_path, full_page=True)
        # 1200 x 627 is the link-preview size: header and two main plates only
        page.set_viewport_size({"width": 1200, "height": 627})
        page.add_style_tag(
            content=".board > :not(.head, .sales, .late) { display: none !important }"
            ".board { padding-top: 54px !important }"
        )
        page.screenshot(path=png_path.with_name(SHARE_PNG))
        browser.close()


# ------------------------------------------------------------------------ CLI


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pa.dashboard")
    parser.add_argument("--db", type=Path, default=config.OLIST_DB)
    parser.add_argument(
        "--html", type=Path, default=config.DASHBOARD_DIR / "olist_dashboard.html"
    )
    parser.add_argument(
        "--png",
        type=Path,
        nargs="?",
        const=config.FIGURES_DIR / "olist_dashboard_preview.png",
        help="also save a screenshot for the README (needs playwright)",
    )
    args = parser.parse_args(argv)
    if not args.db.exists():
        print(
            f"missing {args.db}; run `python -m pa.data build` first", file=sys.stderr
        )
        return 1
    con = connect(args.db, read_only=True)
    try:
        blocks = load_blocks(con)
    finally:
        con.close()
    args.html.parent.mkdir(parents=True, exist_ok=True)
    args.html.write_text(build_html(blocks), encoding="utf-8")
    print(f"wrote {args.html}")
    if args.png:
        try:
            screenshot(args.html, args.png)
        except ImportError:
            print("no PNG: playwright is not installed", file=sys.stderr)
            return 1
        print(f"wrote {args.png}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
