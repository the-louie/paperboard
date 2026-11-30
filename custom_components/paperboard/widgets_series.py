"""Time-series widgets that share one TimeAxis: price bars, expected solar, night shading.

Owner rules (vault, 2026-11-08): series that share time share one x-axis, stacked; prices as
hourly bars, the cheapest window filled and the rest outlined (from mockup 04), a bracket over
the cheapest window; figures never on lines.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass

from . import fmt, i18n
from .layouts import Snapshot
from .prices import PriceSeries
from .style import Theme
from .svg import Svg
from .text import Measurer
from .timeaxis import TimeAxis
from .widgets import Rect


def _label(svg: Svg, r: Rect, title: str, unit: str, theme: Theme) -> None:
    """Series label in the left gutter: bold title, unit below."""
    svg.text(r.x, r.y + theme.px(12), title, theme.text("xs", bold=True))
    if unit:
        svg.text(r.x, r.y + theme.px(25), unit, theme.text("xs"))


def price_chart(svg: Svg, r: Rect, snap: Snapshot, measure: Measurer, theme: Theme,
                axis: TimeAxis, cheapest_hours: int = 2, label: str | None = None) -> bool:
    series: PriceSeries = snap.prices.series() if snap.prices else PriceSeries()
    hourly = [p for p in series.hourly() if axis.contains(p.start)]
    if not hourly:
        return False
    currency = series.unit.split("/")[0] if series.unit else ""
    unit = {"SEK": "kr", "NOK": "kr", "DKK": "kr", "EUR": "€"}.get(currency, currency.lower())
    _label(svg, r, label or i18n.t(snap.lang, "chart.price"), unit, theme)
    px = theme.px
    top, bottom = r.y + px(16), r.y + r.h
    vmin, vmax = min(p.value for p in hourly), max(p.value for p in hourly)
    # Baseline below the minimum (not at zero) so the day's variation is readable; bars
    # still never touch the floor, so the cheapest hours keep a visible height.
    lo = max(0.0, vmin - (vmax - vmin) * 0.6) if vmin >= 0 else vmin * 1.1
    hi = vmax + (vmax - lo) * 0.08 or 1
    scale = (bottom - top) / (hi - lo)

    def y(v: float) -> float:
        return bottom - (v - lo) * scale

    best = (series.cheapest_window(cheapest_hours, axis.start, axis.end)
            if cheapest_hours else None)
    cheap = set()
    if best:
        cheap = {best[0] + dt.timedelta(hours=i) for i in range(cheapest_hours)}
    for p in hourly:
        x0, x1 = axis.x(p.start), axis.x(p.end)
        if p.start in cheap:
            svg.rect(x0 + 1, y(p.value), x1 - x0 - 2, bottom - y(p.value), theme.ink)
        else:
            svg.rect(x0 + 2, y(p.value) + 1, x1 - x0 - 4, bottom - y(p.value) - 1, theme.paper,
                     stroke=theme.ink, stroke_width=1.5)
    if best:
        bx0, bx1 = axis.x(best[0]), axis.x(best[0] + dt.timedelta(hours=cheapest_hours))
        by = min(y(p.value) for p in hourly if p.start in cheap) - px(8)
        svg.path(f"M{bx0 + 1:.1f},{by + px(5):.1f}V{by:.1f}H{bx1 - 1:.1f}V{by + px(5):.1f}",
                 width=2)
        text = f"{best[0]:%H}–{(best[0] + dt.timedelta(hours=cheapest_hours)):%H} " \
               f"{fmt.number(best[1], 2, snap.lang)}"
        tw = measure.width(text, theme.text("xs", bold=True))
        svg.rect((bx0 + bx1) / 2 - tw / 2 - px(2), by - px(15), tw + px(4), px(13), theme.paper)
        svg.text((bx0 + bx1) / 2, by - px(4), text, theme.text("xs", bold=True), "middle")
    last_end = max(p.end for p in hourly)
    line1 = i18n.t(snap.lang, "chart.tomorrow_prices")
    line2 = i18n.t(snap.lang, "chart.tomorrow_due")  # unformatted: {at} is filled below
    w = max(measure.width(line1, theme.text("xs")),
            measure.width(line2.format(at=series.tomorrow_expected_at or ""), theme.text("xs")))
    free = axis.x1 - axis.x(last_end)
    if last_end < axis.end and series.tomorrow_expected_at and free >= w + px(10):
        nx = axis.x1 - px(2)
        svg.rect(nx - w - px(4), top - px(2), w + px(6), px(30), theme.paper)
        svg.text(nx, top + px(10), line1, theme.text("xs"), "end")
        svg.text(nx, top + px(24), line2.format(at=series.tomorrow_expected_at), theme.text("xs"),
                 "end")
    svg.line(axis.x0, bottom, axis.x1, bottom, 2)
    return True


def axis_labels(svg: Svg, axis: TimeAxis, y: float, theme: Theme, lang: str,
                every: int = 3) -> None:
    """Hour ticks under the stack; the first one reads 'nu'/'now'."""
    for x, t in axis.ticks(every):
        svg.line(x, y, x, y + theme.px(5), 2)
        first = t == axis.start
        svg.text(x, y + theme.px(18), i18n.t(lang, "chart.now") if first else f"{t:%H}",
                 theme.text("xs", bold=first), "middle")


def now_marker(svg: Svg, axis: TimeAxis, y0: float, y1: float) -> None:
    svg.line(axis.x0 + 1, y0, axis.x0 + 1, y1, 2, dash="3 3")





def solar_chart(svg: Svg, r: Rect, snap: Snapshot, measure: Measurer, theme: Theme,
                axis: TimeAxis, label: str | None = None) -> bool:
    """Expected production per hour as hatched bars (an estimate, not a measurement)."""
    hours = snap.solar.wh_at() if snap.solar else {}
    shown = {t: wh for t, wh in hours.items() if axis.contains(t) and wh > 0}
    if not shown:
        return False
    _label(svg, r, label or i18n.t(snap.lang, "chart.solar"), "kWh", theme)
    p = theme.px
    top, bottom = r.y + p(18), r.y + r.h
    peak = max(max(shown.values()), 200.0)  # flat days do not blow up to full height
    for t, wh in shown.items():
        x0, x1 = axis.x(t), axis.x(t + dt.timedelta(hours=1))
        h = (bottom - top) * wh / peak
        svg.rect(x0 + 1, bottom - h, x1 - x0 - 2, h, theme.estimate, stroke=theme.ink,
                 stroke_width=1)
    total = snap.solar.today_kwh if snap.solar else None
    if total is not None:
        caption = i18n.t(snap.lang, "chart.solar_caption",
                         total=fmt.with_unit(total, "kWh", 1, snap.lang))
        today = snap.now.date()
        left_wh = sum(wh for t, wh in hours.items() if t >= snap.now and t.astimezone(
            snap.now.tzinfo).date() == today)
        if hours:
            caption += i18n.t(snap.lang, "chart.solar_left",
                              left=fmt.number(left_wh / 1000, 1, snap.lang))
        style = theme.text("xs", bold=True)
        w = measure.width(caption, style)
        svg.rect(axis.x1 - w - p(6), r.y, w + p(6), p(15), theme.paper)
        svg.text(axis.x1 - p(2), r.y + p(11), caption, style, "end")
    svg.line(axis.x0, bottom, axis.x1, bottom, 1)
    return True


def nights(snap: Snapshot) -> list[tuple[dt.datetime, dt.datetime]]:
    """Night intervals near now from the sun entity's next_setting/next_rising (UTC ISO)."""
    sun = snap.role_state("sun") or snap.states.get("sun.sun")
    attrs = (sun or {}).get("attributes", {})
    try:
        setting = dt.datetime.fromisoformat(str(attrs["next_setting"]))
        rising = dt.datetime.fromisoformat(str(attrs["next_rising"]))
    except (KeyError, ValueError):
        return []
    day = dt.timedelta(days=1)
    if setting < rising:  # daytime now
        return [(setting, rising), (setting + day, rising + day)]
    return [(snap.now - day, rising), (setting, rising + day)]  # night now


def night_shading(svg: Svg, snap: Snapshot, theme: Theme, axis: TimeAxis, top: float,
                  bottom: float, lang: str) -> None:
    """Dotted tint behind the stack where the sun is down, with set/rise times."""
    style = theme.text("xs")
    p = theme.px
    tz = snap.now.tzinfo
    for x0, x1 in axis.spans(nights(snap)):
        svg.rect(x0, top, x1 - x0, bottom - top, theme.tint)
    for a, b in nights(snap):
        if axis.contains(a):
            text = f"{i18n.t(lang, 'chart.sunset')} {a.astimezone(tz):%H:%M}"
            if axis.x(a) + p(76) <= axis.x1:
                svg.rect(axis.x(a) + p(1), top + p(1), p(74), p(14), theme.paper)
                svg.text(axis.x(a) + p(4), top + p(12), text, style)
            else:  # too close to the right edge: label on the day side, as for sunrise
                svg.rect(axis.x(a) - p(76), top + p(1), p(74), p(14), theme.paper)
                svg.text(axis.x(a) - p(3), top + p(12), text, style, "end")
        if axis.contains(b):
            text = f"{i18n.t(lang, 'chart.sunrise')} {b.astimezone(tz):%H:%M}"
            svg.rect(axis.x(b) - p(72), top + p(1), p(70), p(14), theme.paper)
            svg.text(axis.x(b) - p(3), top + p(12), text, style, "end")


# ---------------------------------------------------------------- series sources (B-121)

Draw = Callable[[Svg, Rect, Snapshot, Measurer, Theme, TimeAxis, dict], bool]


@dataclass(frozen=True)
class SeriesSource:
    """One kind of data the timeline can stack: its share of the height, and how to draw it."""

    weight: float
    available: Callable[[Snapshot], bool]
    draw: Draw


SOURCES: dict[str, SeriesSource] = {}


def series_source(name: str, weight: float, available: Callable[[Snapshot], bool]
                  ) -> Callable[[Draw], Draw]:
    def register(fn: Draw) -> Draw:
        SOURCES[name] = SeriesSource(weight, available, fn)
        return fn
    return register


@series_source("price", 0.58, lambda s: bool(s.prices and s.prices.points))
def _price(svg: Svg, r: Rect, snap: Snapshot, m: Measurer, t: Theme, axis: TimeAxis,
           o: dict) -> bool:
    return price_chart(svg, r, snap, m, t, axis, int(o.get("cheapest_hours", 2)))


@series_source("solar_forecast", 0.42, lambda s: bool(s.solar and s.solar.hours))
def _solar(svg: Svg, r: Rect, snap: Snapshot, m: Measurer, t: Theme, axis: TimeAxis,
           o: dict) -> bool:
    return solar_chart(svg, r, snap, m, t, axis)
