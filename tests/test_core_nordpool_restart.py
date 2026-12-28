"""Home Assistant's own Nord Pool: its service works only when its config entry is loaded.

The stand-in has core's order: the service is registered first, the sensor gets its value while the
entry is still being set up, and the service refuses every call until the entry is loaded.
"""

import asyncio
import datetime as dt

import pytest
from aiohttp import ClientConnectionError
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntryState, ConfigFlow
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import service
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    MockModule,
    MockPlatform,
    mock_config_flow,
    mock_integration,
    mock_platform,
)

from custom_components.paperboard import data
from custom_components.paperboard.data import PriceProvider
from custom_components.paperboard.prices import PriceSeries


class Price(SensorEntity):
    _attr_unique_id = "SE3-current"
    _attr_native_value = 0.5


class NordPool:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass, self.answers, self.down = hass, [], False
        self.odd = {}  # date -> an exception or another answer
        mock_integration(hass, MockModule(
            "nordpool", async_setup=self._setup, async_setup_entry=self._setup_entry,
            async_unload_entry=self._unload))
        mock_platform(hass, "nordpool.config_flow")
        mock_platform(hass, "nordpool.sensor", MockPlatform(async_setup_entry=self._sensors))
        self.entry = MockConfigEntry(domain="nordpool", data={"currency": "SEK", "areas": ["SE3"]})
        self.entry.add_to_hass(hass)
        self.entity = er.async_get(hass).async_get_or_create(
            "sensor", "nordpool", "SE3-current", config_entry=self.entry).entity_id

    async def _setup(self, hass, _config) -> bool:
        hass.services.async_register("nordpool", "get_prices_for_date", self._prices,
                                     supports_response=SupportsResponse.ONLY)
        return True

    async def _setup_entry(self, hass, entry) -> None:
        await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])

    async def _unload(self, hass, entry) -> None:
        await hass.config_entries.async_unload_platforms_or_raise(entry, ["sensor"])

    async def _sensors(self, _hass, _entry, add, *_args) -> None:
        add([Price()])

    async def _prices(self, call: ServiceCall):
        try:
            service.async_get_config_entry(self.hass, "nordpool", call.data["config_entry"])
            if self.down:
                raise HomeAssistantError("connection_error")
        except HomeAssistantError:
            self.answers.append("refused")
            raise
        self.answers.append("prices")
        day = call.data["date"]
        if isinstance(odd := self.odd.get(day), Exception):
            raise odd
        if callable(odd):
            return await odd()
        if odd is not None:
            return odd
        return {"SE3": [{"start": f"{day}T00:00:00+00:00", "end": f"{day}T01:00:00+00:00",
                         "price": 500.0}]}


@pytest.fixture
def nordpool(hass: HomeAssistant):
    class Flow(ConfigFlow):
        VERSION = 1

    with mock_config_flow("nordpool", Flow):
        yield NordPool(hass)


async def _settle(hass: HomeAssistant) -> None:
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_prices_come_when_nordpool_has_loaded_after_paperboard(
        hass: HomeAssistant, nordpool: NordPool) -> None:
    provider = PriceProvider(hass, nordpool.entity)
    stop = provider.async_start()
    await _settle(hass)
    assert not provider.series().points
    assert await hass.config_entries.async_setup(nordpool.entry.entry_id)
    await _settle(hass)
    assert nordpool.entry.state is ConfigEntryState.LOADED
    assert len(provider.series().points) == 2
    assert nordpool.answers == ["prices", "prices"], "one call a day, none of them too early"
    stop()


async def test_a_reload_keeps_the_prices_and_a_failed_fetch_too(
        hass: HomeAssistant, nordpool: NordPool) -> None:
    assert await hass.config_entries.async_setup(nordpool.entry.entry_id)
    provider = PriceProvider(hass, nordpool.entity)
    stop = provider.async_start()
    await _settle(hass)
    before = provider.series()
    assert before.points
    assert await hass.config_entries.async_unload(nordpool.entry.entry_id)
    await provider.async_refresh()  # the 30 minute timer while Nord Pool is away
    assert provider.series() == before
    nordpool.down = True
    nordpool.answers.clear()
    assert await hass.config_entries.async_setup(nordpool.entry.entry_id)
    await _settle(hass)
    assert nordpool.answers == ["refused", "refused"] and provider.series() == before
    nordpool.down = False
    assert await hass.config_entries.async_reload(nordpool.entry.entry_id)
    await _settle(hass)
    assert nordpool.answers[-2:] == ["prices", "prices"] and provider.series() == before
    stop()


async def test_nothing_is_asked_after_the_stop(hass: HomeAssistant, nordpool: NordPool) -> None:
    provider = PriceProvider(hass, nordpool.entity)
    provider.async_start()()
    await _settle(hass)
    nordpool.answers.clear()
    assert await hass.config_entries.async_setup(nordpool.entry.entry_id)
    await _settle(hass)
    assert nordpool.answers == []


async def test_a_nordpool_entry_that_is_gone(hass: HomeAssistant, nordpool: NordPool) -> None:
    provider = PriceProvider(hass, nordpool.entity)
    provider._core_entry = "removed"
    stop = provider.async_start()
    await _settle(hass)
    provider._entry_changed()
    await _settle(hass)
    assert not provider.series().points
    stop()


TODAY, TOMORROW, DAY_AFTER = "2026-12-28", "2026-12-29", "2026-12-30"


def _days(series: PriceSeries) -> list[str]:
    return [p.start.date().isoformat() for p in series.points]


@pytest.fixture
async def provider(hass: HomeAssistant, freezer: FrozenDateTimeFactory, nordpool: NordPool):
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to(f"{TODAY}T15:00:00+00:00")
    assert await hass.config_entries.async_setup(nordpool.entry.entry_id)
    return PriceProvider(hass, nordpool.entity)


FAILURES = [HomeAssistantError("refused"), ClientConnectionError("no network"), TimeoutError(),
            {}, {"SE3": []}, {"SE3": None}]


@pytest.mark.parametrize("failure", FAILURES, ids=repr)
@pytest.mark.parametrize("day", [TODAY, TOMORROW])
async def test_a_day_that_fails_keeps_its_prices_and_the_other_day_is_renewed(
        nordpool: NordPool, provider: PriceProvider, day: str, failure) -> None:
    await provider.async_refresh()
    assert _days(provider.series()) == [TODAY, TOMORROW]
    other = TOMORROW if day == TODAY else TODAY
    nordpool.odd = {day: failure, other: {"SE3": [
        {"start": f"{other}T00:00:00+00:00", "end": f"{other}T01:00:00+00:00", "price": 900.0}]}}
    await provider.async_refresh()
    values = {p.start.date().isoformat(): p.value for p in provider.series().points}
    assert values == {day: 0.5, other: 0.9}


@pytest.mark.parametrize("failure", FAILURES, ids=repr)
async def test_todays_prices_come_even_when_tomorrows_fail_from_the_start(
        nordpool: NordPool, provider: PriceProvider, failure) -> None:
    nordpool.odd = {TOMORROW: failure}
    await provider.async_refresh()
    assert _days(provider.series()) == [TODAY]


async def test_prices_that_are_over_are_dropped_when_nordpool_is_gone(
        freezer: FrozenDateTimeFactory, nordpool: NordPool, provider: PriceProvider) -> None:
    """Kept for ever they would hold the chart's place, and its weather fallback never came."""
    await provider.async_refresh()
    nordpool.down = True
    freezer.tick(dt.timedelta(days=1))
    await provider.async_refresh()
    assert _days(provider.series()) == [TOMORROW]
    freezer.tick(dt.timedelta(days=1))
    await provider.async_refresh()
    assert provider.series().points == ()
    nordpool.down = False
    await provider.async_refresh()
    assert _days(provider.series()) == [DAY_AFTER, "2026-12-31"]


def _rows(day: str, price: float = 500.0) -> list[dict]:
    return [{"start": f"{day}T00:00:00+00:00", "end": f"{day}T01:00:00+00:00", "price": price}]


@pytest.mark.parametrize("change", [{"currency": "EUR"}, {"areas": ["FI"]}], ids=str)
@pytest.mark.parametrize("failed", [TODAY, TOMORROW])
async def test_prices_from_before_a_change_of_settings_are_dropped(
        hass: HomeAssistant, nordpool: NordPool, provider: PriceProvider, change, failed) -> None:
    await provider.async_refresh()
    entry = nordpool.entry
    hass.config_entries.async_update_entry(entry, data={**entry.data, **change})
    other = TOMORROW if failed == TODAY else TODAY
    nordpool.odd = {failed: HomeAssistantError("refused"),
                    other: {entry.data["areas"][0]: _rows(other, 70.0)}}
    await provider.async_refresh()
    series = provider.series()
    assert _days(series) == [other] and series.points[0].value == 0.07
    assert series.unit.startswith(entry.data["currency"])


async def test_an_answer_asked_for_before_a_change_of_settings_is_not_kept(
        hass: HomeAssistant, nordpool: NordPool, provider: PriceProvider) -> None:
    entry = nordpool.entry

    async def changed_meanwhile():
        hass.config_entries.async_update_entry(entry, data={"currency": "EUR", "areas": ["SE3"]})
        return {"SE3": _rows(TODAY)}

    nordpool.odd = {TODAY: changed_meanwhile}
    await provider.async_refresh()
    assert provider.series().points == ()
    nordpool.odd = {}
    await provider.async_refresh()
    assert _days(provider.series()) == [TODAY, TOMORROW]
    assert provider.series().unit.startswith("EUR")


async def test_a_slow_fetch_over_midnight_and_a_newer_one(
        hass: HomeAssistant, freezer: FrozenDateTimeFactory, nordpool: NordPool,
        provider: PriceProvider) -> None:
    async def slow():
        nordpool.odd = {}
        freezer.move_to(f"{TOMORROW}T00:00:30+00:00")
        newer.append(hass.async_create_task(provider.async_refresh()))
        await asyncio.sleep(0)
        return {"SE3": _rows(TOMORROW)}

    newer = []
    nordpool.odd = {TOMORROW: slow}
    await provider.async_refresh()
    assert _days(provider.series()) == [TOMORROW], "yesterday is over"
    await newer[0]
    assert _days(provider.series()) == [TOMORROW, DAY_AFTER]


async def test_no_price_gets_another_currencys_name_whatever_the_order(
        hass: HomeAssistant, nordpool: NordPool, provider: PriceProvider) -> None:
    """The change comes during a fetch whose last call then fails, and a newer fetch waits."""
    await provider.async_refresh()

    async def changed_meanwhile():
        nordpool.odd = {day: {"SE3": _rows(day, 70.0)} for day in (TODAY, TOMORROW)}
        hass.config_entries.async_update_entry(
            nordpool.entry, data={"currency": "EUR", "areas": ["SE3"]})
        assert provider.series().points == (), "the old prices are gone at once"
        newer.append(hass.async_create_task(provider.async_refresh()))
        await asyncio.sleep(0)
        raise HomeAssistantError("refused")

    newer = []
    nordpool.odd = {TOMORROW: changed_meanwhile}
    await provider.async_refresh()
    assert provider.series().points == ()
    await newer[0]
    series = provider.series()
    assert series.unit.startswith("EUR") and [p.value for p in series.points] == [0.07, 0.07]


async def test_prices_keep_their_unit_when_the_entry_is_removed(
        hass: HomeAssistant, nordpool: NordPool, provider: PriceProvider) -> None:
    await provider.async_refresh()
    before = provider.series()
    assert await hass.config_entries.async_remove(nordpool.entry.entry_id)
    await provider.async_refresh()
    assert provider.series() == before and before.unit.startswith("SEK")


async def test_a_change_of_settings_and_back_never_mixes_currencies(
        hass: HomeAssistant, nordpool: NordPool, provider: PriceProvider) -> None:
    entry, sek = nordpool.entry, dict(nordpool.entry.data)

    async def in_euro():
        hass.config_entries.async_update_entry(entry, data={**sek, "currency": "EUR"})
        return {"SE3": _rows(TOMORROW, 70.0)}

    nordpool.odd = {TOMORROW: in_euro}
    await provider.async_refresh()
    hass.config_entries.async_update_entry(entry, data=sek)
    assert provider.series().points == ()


async def test_a_hanging_call_does_not_stop_the_other_day_or_the_next_fetch(
        hass: HomeAssistant, nordpool: NordPool, monkeypatch) -> None:
    """On the real clock: a frozen one never reaches the time limit."""
    assert await hass.config_entries.async_setup(nordpool.entry.entry_id)
    provider = PriceProvider(hass, nordpool.entity)
    monkeypatch.setattr(data, "FETCH_LIMIT", 0.05)
    nordpool.odd = {dt_util.now().date().isoformat(): asyncio.Event().wait}
    async with asyncio.timeout(5):
        await provider.async_refresh()
        assert len(provider.series().points) == 1
        nordpool.odd = {}
        await provider.async_refresh()
        assert len(provider.series().points) == 2
