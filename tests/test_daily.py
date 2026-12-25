"""Daily forecast: calm week (no wind/rain shown) and a stormy, wet day (inverted)."""

import datetime as dt
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from custom_components.paperboard.fonts import FONT_DIR, load_fonts
from custom_components.paperboard.layouts import Snapshot
from custom_components.paperboard.pipeline import PanelProfile, render
from custom_components.paperboard.style import Theme
from custom_components.paperboard.svg import Svg
from custom_components.paperboard.text import Measurer
from custom_components.paperboard.widgets import Rect
from custom_components.paperboard.widgets_weather import daily
from tests.golden_util import assert_golden

TZ = ZoneInfo("Europe/Stockholm")
NOW = dt.datetime(2026, 11, 8, 12, 15, tzinfo=TZ)
FIXTURE = Path(__file__).parent / "fixtures/states/owner_2026-11-08.json"


def _render(forecast: list[dict]) -> tuple[bool, bytes]:
    fx = json.loads(FIXTURE.read_text())
    snap = Snapshot(lang="sv", now=NOW, width=800, height=480, screen_name="x",
                    states={"weather.forecast_home": fx["states"]["weather.forecast_home"]},
                    roles={"weather": "weather.forecast_home"}, forecasts={"daily": forecast})
    svg = Svg(800, 480)
    ok = daily(svg, Rect(0, 150, 432, 154), snap, Measurer(load_fonts()), Theme())
    return ok, render(str(svg), PanelProfile(), FONT_DIR).png


def test_calm_week_matches_owner_fixture() -> None:
    fx = json.loads(FIXTURE.read_text())["weather_forecasts"]["weather.forecast_home"]["daily"]
    ok, png = _render(fx)
    assert ok
    assert_golden("daily_calm", png)


def test_stormy_and_wet_days_inverted() -> None:
    fx = json.loads(FIXTURE.read_text())["weather_forecasts"]["weather.forecast_home"]["daily"]
    days = [dict(d) for d in fx]
    days[2]["wind_gust_speed"] = 72.0  # km/h -> 20 m/s
    days[4]["precipitation"] = 18.4
    ok, png = _render(days)
    assert ok
    assert_golden("daily_warnings", png)


def test_no_forecast_collapses() -> None:
    ok, _ = _render([])
    assert ok is False



def _temperatures(height: float, width: float = 200) -> list[tuple[str, float, str]]:
    """Each temperature's text, y and anchor, in a two-day row on a half-size panel."""
    forecast = [{"datetime": f"2026-11-0{d}T12:00:00+01:00", "condition": "cloudy",
                 "temperature": high, "templow": low}
                for d, high, low in ((8, 4, 3), (9, -12, -15))]
    snap = Snapshot(lang="en", now=NOW, width=400, height=240, screen_name="x", states={},
                    roles={}, forecasts={"daily": forecast})
    svg = Svg(400, 240)
    assert daily(svg, Rect(0, 100, width, height), snap, Measurer(load_fonts()),
                 Theme(scale_factor=0.5))
    found = re.findall(r'y="([\d.]+)"[^>]*text-anchor="(\w+)"[^>]*>([^<]*°)<', str(svg))
    return [(text, float(y), anchor) for y, anchor, text in found]


def test_a_low_row_puts_high_and_low_side_by_side() -> None:
    """B-138: the low was drawn on the frame under the row (Bento at 400x240 has 44 px)."""
    texts = _temperatures(44)
    assert [t for t, _, _ in texts] == ["4°", "3°", "−12°", "−15°"]
    assert len({y for _, y, _ in texts}) == 1  # one line, inside the row
    assert texts[0][1] < 144
    assert [a for _, _, a in texts] == ["start", "end"] * 2


@pytest.mark.parametrize(("height", "width"), [
    (46, 200),  # just high enough: the limit is 2 px (4 at full size) below the row
    (44, 60),   # too narrow for the cold day on one line, so the mild one is stacked too
])
def test_the_low_stays_under_the_high_when_it_fits_or_must(height, width) -> None:
    texts = _temperatures(height, width)
    assert {a for _, _, a in texts} == {"middle"}
    assert texts[1][1] - texts[0][1] == 9
