"""HistoryCache: recorder history of the chart_sensor role, read off the event loop."""

import datetime as dt

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant.components.recorder.common import async_wait_recording_done

from custom_components.paperboard.data import HistoryCache


async def test_no_role_is_a_no_op(hass: HomeAssistant) -> None:
    cache = HistoryCache(hass, None)
    await cache.async_refresh()
    assert cache.points == []
    cache.async_start()()


async def test_without_recorder_the_series_is_just_absent(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.outdoor", "3.0")
    cache = HistoryCache(hass, "sensor.outdoor")
    await cache.async_refresh()
    assert cache.points == []


async def test_reads_numeric_history(recorder_mock, hass: HomeAssistant) -> None:
    for value in ("3.0", "unavailable", "2.5", "1.0"):
        hass.states.async_set("sensor.outdoor", value)
        await hass.async_block_till_done()
    await async_wait_recording_done(hass)
    cache = HistoryCache(hass, "sensor.outdoor")
    await cache.async_refresh()
    assert [v for _, v in cache.points] == [3.0, 2.5, 1.0]
    assert dt.datetime.fromisoformat(cache.points[-1][0]) <= dt_util.utcnow()
