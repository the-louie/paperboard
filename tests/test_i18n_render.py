"""Rendered text per language (docs/design/i18n.md test plan 4-8): every bundled layout in
English has no Swedish word, in Swedish no English word; English goldens; empty renders."""

import html
import re

import pytest
from homeassistant.core import HomeAssistant

import custom_components.paperboard.widget_registry  # noqa: F401
from custom_components.paperboard import i18n
from custom_components.paperboard.compose import render_spec
from custom_components.paperboard.fonts import FONT_DIR, load_fonts
from custom_components.paperboard.layout_file import load_all
from custom_components.paperboard.pipeline import PanelProfile, render
from custom_components.paperboard.style import Theme
from custom_components.paperboard.text import Measurer
from tests.golden_util import assert_golden
from tests.test_empty_house import EMPTY, GARBAGE
from tests.test_layout_tidslinjen import english_owner_snapshot, for_layout, owner_snapshot

MEASURE = Measurer(load_fonts())
LAYOUTS = load_all(None).layouts
BUNDLED = sorted(n for n, s in LAYOUTS.items() if not hasattr(s, "entries"))

# Words only one language uses. Data that stays as it is (the price unit "kr", "Father's Day"
# on an English calendar, "Bento"/"TRMNL") is not listed.
SWEDISH = {"och", "idag", "imorgon", "vecka", "nu", "sol", "el", "inne", "ute", "uppehåll",
           "natt", "grader", "regn", "mån", "tis", "ons", "tor", "fre", "lör", "sön",
           "kalender", "energi", "batteri", "huset", "nät", "hemmet", "vädret", "solen",
           "månen", "kvar", "förväntat", "morgondagens", "pris", "kommer", "fukt", "vind",
           "tryck", "känns", "uppdaterad", "heldag", "upp", "ned", "mulet", "halvklart"}
ENGLISH = {"today", "tomorrow", "week", "wk", "now", "solar", "price", "prices", "inside",
           "outside", "battery", "house", "grid", "weather", "home", "calendar", "sunset",
           "sunrise", "expected", "cloudy", "rain", "low", "dry", "humidity", "wind",
           "feels", "updated", "indoor", "energy", "power", "due", "monday", "sunday"}


def _en(name: str):
    return for_layout(name, english_owner_snapshot())


def _sv(name: str):
    return for_layout(name, owner_snapshot(lang="sv"))


def _texts(svg: str) -> list[str]:
    return [html.unescape(t) for t in re.findall(r"<text[^>]*>(.*?)</text>", svg, re.S)]


def _words(texts: list[str]) -> set[str]:
    return {w.lower() for t in texts for w in re.findall(r"[^\W\d_]+", t)}


@pytest.mark.parametrize("name", BUNDLED)
def test_english_has_no_swedish(name: str) -> None:
    texts = _texts(render_spec(LAYOUTS[name], _en(name), MEASURE, Theme()))
    words = _words(texts)
    assert not (words & SWEDISH), (name, sorted(words & SWEDISH))
    assert not any(c in t for t in texts for c in "åäöÅÄÖ"), (name, texts)
    assert not any(re.search(r"\d,\d", t) for t in texts), (name, "decimal comma in English")


@pytest.mark.parametrize("name", BUNDLED)
def test_swedish_has_no_english(name: str) -> None:
    texts = _texts(render_spec(LAYOUTS[name], _sv(name), MEASURE, Theme()))
    stray = _words(texts) & ENGLISH
    assert not stray, (name, sorted(stray))


@pytest.mark.parametrize("name", BUNDLED)
def test_english_golden(name: str) -> None:
    notes: list[str] = []
    frame = render(render_spec(LAYOUTS[name], _en(name), MEASURE, Theme(), notes),
                   PanelProfile(), FONT_DIR)
    assert notes == [] and len(frame.png) < 90_000
    assert_golden(f"{name}_owner_en", frame.png)


def test_every_layout_renders_empty_in_every_language() -> None:
    import dataclasses

    for lang in i18n.available():
        for spec in LAYOUTS.values():
            for snap in (EMPTY, GARBAGE):
                notes: list[str] = []
                render_spec(spec, dataclasses.replace(snap, lang=lang), MEASURE, Theme(), notes)
                assert notes == [], (lang, spec.name, notes)


def test_unknown_language_renders_english() -> None:
    svg = render_spec(LAYOUTS["tidslinjen"], english_owner_snapshot(lang="fi"), MEASURE, Theme())
    assert "Sunday" in " ".join(_texts(svg))


@pytest.mark.parametrize(("lang", "long", "short"), [
    ("en", "Sunday 8 November", "Tue 10/11"), ("sv", "Söndag 8 november", "tis 10/11"),
    ("nl", "Zondag 8 November", "di 10/11"), ("de", "Sonntag, 8. November", "Di 10.11.")])
def test_dates_are_written_as_the_language_does(lang: str, long: str, short: str) -> None:
    """The header and the agenda take the order and the dots of a date from the catalog."""
    snap = english_owner_snapshot(lang=lang)
    texts = _texts(render_spec(LAYOUTS["tidningen"], snap, MEASURE, Theme()))
    assert any(text.startswith(long) for text in texts), texts
    assert short in texts
    assert long in _texts(render_spec(LAYOUTS["tidslinjen"], snap, MEASURE, Theme()))


def test_moon_date_is_written_as_the_language_does() -> None:
    """The next moon phase: "10/11" in English, "10.11." in German."""
    import re

    from custom_components.paperboard.layout_file import parse
    spec = parse("name: x\ngrid: {columns: [fr], rows: [fr], areas: [a]}\n"
                 "widgets: [{type: sun_moon, area: a, options: {show: moon}}]\n", "x")
    for lang, form in (("en", r"\w+ \d+/\d+"), ("de", r"\w+ \d+\.\d+\.")):
        texts = _texts(render_spec(spec, english_owner_snapshot(lang=lang), MEASURE, Theme()))
        assert any(re.search(form + "$", text) for text in texts), (lang, texts)


@pytest.mark.parametrize(("ha_language", "expected"),
                         [("en", "en"), ("en-GB", "en"), ("sv", "sv"), ("de", "de"),
                          ("de-AT", "de"), ("fi", "en")])
async def test_renderer_follows_home_assistant(hass: HomeAssistant, hub_entry, ha_language: str,
                                               expected: str) -> None:
    hass.config.language = ha_language
    renderer = next(iter(hub_entry.runtime_data.renderers.values()))
    assert renderer.snapshot().lang == expected


@pytest.mark.parametrize("name", BUNDLED)
def test_readme_image_is_the_english_golden(name: str) -> None:
    """docs/images is regenerated by scripts/readme_images.py; a stale README image fails."""
    from pathlib import Path

    root = Path(__file__).parent.parent
    image = root / "docs" / "images" / f"{name}.png"
    golden = root / "tests" / "golden" / f"{name}_owner_en.png"
    assert image.read_bytes() == golden.read_bytes(), f"stale {name}: run scripts/readme_images.py"


@pytest.mark.parametrize("name", BUNDLED)
def test_english_labels_are_not_cut(name: str) -> None:
    """B-118: English is the default, so no label may end in an ellipsis. Long data lines (the
    footer's room list, the weather summary, a title bar's date line) may still be cut."""
    texts = _texts(render_spec(LAYOUTS[name], _en(name), MEASURE, Theme()))
    cut = [t for t in texts if "…" in t and " · " not in t]
    assert not cut, (name, cut)
