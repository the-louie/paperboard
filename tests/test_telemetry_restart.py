"""What the panel said in its last poll outlives a restart: battery in the footer, its size (#9)."""

import asyncio
import threading
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.paperboard import async_unload_entry, views
from custom_components.paperboard.const import CONF_PROFILE, DOMAIN, SUBENTRY_SCREEN
from custom_components.paperboard.devices import (
    CHECKIN_SAVE_DELAY,
    DeviceStore,
    friendly_id,
    new_device,
)
from custom_components.paperboard.renderer import ScreenRenderer
from custom_components.paperboard.views import _header_text
from scripts import fake_trmnl
from scripts.fake_trmnl import FakeTrmnl
from tests.conftest import SCREEN_DATA


async def _auto_entry(hass: HomeAssistant) -> MockConfigEntry:
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, options={"refresh_rate": 900}, subentries_data=[
        ConfigSubentryData(data={**SCREEN_DATA, CONF_PROFILE: "auto"},
                           subentry_type=SUBENTRY_SCREEN, title="Hallen", unique_id=None,
                           subentry_id="screen1")])
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


async def _paired(hass: HomeAssistant, client, **panel) -> FakeTrmnl:
    await hass.services.async_call("button", "press",
                                   {"entity_id": "button.hallen_pair_device"}, blocking=True)
    dev = FakeTrmnl(client, **panel)
    assert (await dev.setup())["status"] == 200
    return dev


async def _restart(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


def _battery(entry: MockConfigEntry) -> int | None:
    """The value the footer draws."""
    return entry.runtime_data.renderers["screen1"].snapshot().battery


async def test_first_picture_after_a_restart_has_the_battery(
        hass: HomeAssistant, hub_entry, hass_client_no_auth) -> None:
    dev = await _paired(hass, await hass_client_no_auth(), battery_v="3.95")
    await dev.display()
    drawn = []
    real = ScreenRenderer.snapshot

    def snapshot(self):  # what each picture is drawn from
        drawn.append(real(self))
        return drawn[-1]

    with patch.object(ScreenRenderer, "snapshot", snapshot):
        await _restart(hass, hub_entry)  # and no poll after it
    assert [s.battery for s in drawn] == [70] * len(drawn) and drawn
    assert hass.states.get("sensor.hallen_battery").state == "70"
    assert hass.states.get("sensor.hallen_firmware").state == dev.fw_version


async def test_a_new_poll_replaces_the_kept_value(
        hass: HomeAssistant, hub_entry, hass_client_no_auth) -> None:
    dev = await _paired(hass, await hass_client_no_auth(), battery_v="3.95")
    await dev.display()
    await _restart(hass, hub_entry)
    dev.battery_v = "3.70"
    await dev.display()
    assert _battery(hub_entry) == 20
    await _restart(hass, hub_entry)
    assert _battery(hub_entry) == 20


async def test_a_panel_that_stops_sending_a_battery_shows_none(
        hass: HomeAssistant, hub_entry, hass_client_no_auth) -> None:
    client = await hass_client_no_auth()
    dev = await _paired(hass, client, battery_v="3.95")
    await dev.display()
    headers = dev.display_headers()
    del headers["Battery-Voltage"]
    assert (await client.get("/api/display", headers=headers)).status == 200
    await _restart(hass, hub_entry)
    assert _battery(hub_entry) is None
    assert hass.states.get("sensor.hallen_battery").state == "unknown"


async def test_a_panel_that_never_polled_shows_none(hass: HomeAssistant, hub_entry) -> None:
    await _restart(hass, hub_entry)
    assert _battery(hub_entry) is None


async def test_the_access_key_is_never_kept_with_the_values(
        hass: HomeAssistant, hub_entry, hass_client_no_auth, hass_storage) -> None:
    dev = await _paired(hass, await hass_client_no_auth())
    await dev.display()
    await hub_entry.runtime_data.devices.async_flush()
    kept = hass_storage[f"paperboard.{hub_entry.entry_id}.telemetry"]["data"]
    assert kept["screen1"]["values"]["Battery-Voltage"] == dev.battery_v
    assert dev.api_key not in str(kept) and dev.mac not in str(kept)


async def test_a_poll_is_saved_without_an_unload(
        hass: HomeAssistant, freezer: FrozenDateTimeFactory, hub_entry, hass_client_no_auth,
        hass_storage) -> None:
    """Home Assistant does not unload integrations when it stops: the delayed save does it."""
    dev = await _paired(hass, await hass_client_no_auth(), battery_v="3.95")
    await dev.display()
    freezer.tick(CHECKIN_SAVE_DELAY + 1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    kept = hass_storage[f"paperboard.{hub_entry.entry_id}.telemetry"]["data"]
    assert kept["screen1"]["values"]["Battery-Voltage"] == "3.95"


async def test_an_older_release_can_still_read_the_paired_devices(
        hass: HomeAssistant, hub_entry, hass_client_no_auth, hass_storage) -> None:
    """0.4.3 fails to load on a field it doesn't know, so that file keeps its fields."""
    dev = await _paired(hass, await hass_client_no_auth())
    await dev.display()
    await hub_entry.runtime_data.devices.async_flush()
    saved = hass_storage[f"paperboard.{hub_entry.entry_id}.devices"]["data"]["screen1"]
    assert set(saved) == {"mac", "api_key", "friendly_id", "last_checkin", "last_rate", "last_ip"}


PANEL = "02:00:00:00:00:01"  # FakeTrmnl's own
GOOD = {"Battery-Voltage": "3.95"}


def _kept(values, mac: str = PANEL) -> dict:
    return {"screen1": {"panel": friendly_id(mac), "values": values}}


@pytest.mark.parametrize("content", [
    None, {}, [], "text", 5, {"screen1": None}, {"screen1": "text"}, {"screen1": GOOD},
    _kept(None), _kept(["x"]), _kept({"Battery-Voltage": 3.95, "Model": ["x"], "Width": None}),
    _kept(GOOD, "02:00:00:00:00:0B"),  # paired by an older release after these were saved
    {"gone": _kept(GOOD)["screen1"]}])
async def test_a_file_without_usable_values_does_not_stop_the_start(
        hass: HomeAssistant, hub_entry, hass_client_no_auth, hass_storage, content) -> None:
    dev = await _paired(hass, await hass_client_no_auth())
    await dev.display()
    assert await hass.config_entries.async_unload(hub_entry.entry_id)
    key = f"paperboard.{hub_entry.entry_id}.telemetry"
    if content is None:
        hass_storage.pop(key)
    else:
        hass_storage[key]["data"] = content
    assert await hass.config_entries.async_setup(hub_entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _battery(hub_entry) is None
    assert (await dev.display())["status"] == 0  # still paired
    await _restart(hass, hub_entry)
    assert _battery(hub_entry) == 100  # and the next poll is kept as usual


async def test_a_file_that_cannot_be_read_does_not_stop_the_start(
        hass: HomeAssistant, hub_entry, hass_client_no_auth, hass_storage, caplog) -> None:
    dev = await _paired(hass, await hass_client_no_auth())
    await dev.display()
    assert await hass.config_entries.async_unload(hub_entry.entry_id)
    hass_storage[f"paperboard.{hub_entry.entry_id}.telemetry"]["version"] = 99  # a newer release
    assert await hass.config_entries.async_setup(hub_entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "Could not read the panels' last values" in caplog.text
    assert _battery(hub_entry) is None
    assert (await dev.display())["status"] == 0


def test_header_text_can_always_be_stored() -> None:
    odd = b"1.8\xff".decode("utf-8", "surrogateescape")  # how aiohttp hands over such a byte
    assert _header_text(odd) == "1.8?"
    assert _header_text("é" * 300) == "é" * 100
    assert _header_text("3.95") == "3.95"


async def test_a_panel_paired_while_another_one_polls_keeps_its_own(
        hass: HomeAssistant, hub_entry, hass_client_no_auth) -> None:
    """A button press renders before the answer; the pairing can change in between."""
    client = await hass_client_no_auth()
    dev = await _paired(hass, client, battery_v="3.95")
    devices = hub_entry.runtime_data.devices

    async def step(_self):
        devices.bind("screen1", new_device("02:00:00:00:00:0B"))

    with patch.object(ScreenRenderer, "async_step", step):
        await client.get("/api/display", headers=dev.display_headers()
                         | {"Update-Source": "button"})
    assert devices.telemetry("screen1") == {}
    assert devices.devices["screen1"].last_checkin is None
    assert hub_entry.runtime_data.screens["screen1"].last_checkin is None


async def test_values_follow_the_panel_not_the_screen(hass: HomeAssistant) -> None:
    store = DeviceStore(hass, "e")
    a, b = "02:00:00:00:00:0A", "02:00:00:00:00:0B"
    store.bind("one", new_device(a))
    assert store.telemetry("one") == {}
    store.record_telemetry("one", GOOD)
    store.bind("one", new_device(a))  # the same panel, paired again
    assert store.telemetry("one") == GOOD
    store.bind("one", new_device(b))  # another panel on this screen
    assert store.telemetry("one") == {}
    store.record_telemetry("one", GOOD)
    store.bind("two", new_device(b))  # that panel moves to another screen
    assert store.telemetry("one") == store.telemetry("two") == {}
    store.bind("one", new_device(b))  # and back: what it said there long ago is old
    assert store.telemetry("one") == {}
    store.bind("two", new_device(b))
    store.record_telemetry("nobody", GOOD)  # a screen without a panel keeps nothing
    assert store.telemetry("nobody") == {}
    store.record_telemetry("two", GOOD)
    device = store.devices["two"]
    store.forget("two")
    store.bind("two", device)
    assert store.telemetry("two") == {}
    await store.async_flush()


# The model decides; the size does when nobody knows the model. "v2" is 1872x1404.
@pytest.mark.parametrize(("model", "width", "height"),
                         [("v2", 1872, 1404), ("v2", 800, 480),
                          ("a_model_nobody_knows", 1872, 1404)])
async def test_first_picture_after_a_restart_has_the_panels_size(
        hass: HomeAssistant, hass_client_no_auth, model, width, height) -> None:
    entry = await _auto_entry(hass)
    client = await hass_client_no_auth()
    with patch.object(fake_trmnl, "MODEL", model):
        dev = await _paired(hass, client)
        await client.get("/api/display", headers=dev.display_headers()
                         | {"Width": str(width), "Height": str(height)})
    await hass.async_block_till_done(wait_background_tasks=True)
    await _restart(hass, entry)
    png = entry.runtime_data.screens["screen1"].frame.png
    assert (int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")) == (1872, 1404)


async def test_another_panel_does_not_show_the_first_ones_battery(
        hass: HomeAssistant, freezer: FrozenDateTimeFactory, hub_entry,
        hass_client_no_auth) -> None:
    client = await hass_client_no_auth()
    await (await _paired(hass, client, battery_v="3.95")).display()
    renderer = hub_entry.runtime_data.renderers["screen1"]
    await renderer.async_render()  # the picture now has the value
    drawn, real = [], ScreenRenderer.snapshot

    def snapshot(self):
        drawn.append(real(self).battery)
        return real(self)

    freezer.tick(7200)
    with patch.object(ScreenRenderer, "snapshot", snapshot):
        new = await _paired(hass, client, mac="02:00:00:00:00:0B")
        assert drawn[-1] is None, "drawn again before the new panel got its answer"
    assert _battery(hub_entry) is None
    assert hass.states.get("sensor.hallen_battery").state == "unknown"
    assert hass.states.get("sensor.hallen_last_check_in").state == "unknown"
    assert hass.states.get("binary_sensor.hallen_missed_check_in").state == "off"
    freezer.tick(2701)  # the new panel never polls
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.hallen_missed_check_in").state == "on"
    await new.display()
    assert hass.states.get("binary_sensor.hallen_missed_check_in").state == "off"


@pytest.mark.parametrize("trouble", ["slow", "fails"])
async def test_the_key_is_given_whatever_happens_to_the_drawing(
        hass: HomeAssistant, hub_entry, hass_client_no_auth, monkeypatch, trouble) -> None:
    client = await hass_client_no_auth()
    await _paired(hass, client)
    monkeypatch.setattr(views, "PAIRING_DRAW_WAIT", 0.05)
    release = asyncio.Event()

    async def render(_self):
        if trouble == "fails":
            raise RuntimeError("no drawing")
        await release.wait()

    with patch.object(ScreenRenderer, "async_render", render):
        async with asyncio.timeout(5):
            new = await _paired(hass, client, mac="02:00:00:00:00:0B")
    release.set()
    assert (await new.display())["status"] == 0


async def test_a_drawing_begun_before_the_pairing_is_not_shown(
        hass: HomeAssistant, hub_entry, hass_client_no_auth) -> None:
    client = await hass_client_no_auth()
    await (await _paired(hass, client, battery_v="3.95")).display()
    screen = hub_entry.runtime_data.screens["screen1"]
    renderer = hub_entry.runtime_data.renderers["screen1"]
    screen.logs.append({"message": "from the first panel"})
    begun, go_on, real = threading.Event(), threading.Event(), ScreenRenderer._draw

    def draw(self, snap, layout):
        if snap.battery == 70:  # the first panel's: still being drawn when the second is paired
            begun.set()
            assert go_on.wait(5)
        return real(self, snap, layout)

    with patch.object(ScreenRenderer, "_draw", draw):
        old = hass.async_create_task(renderer.async_render())
        assert await hass.async_add_executor_job(begun.wait, 5)
        await _paired(hass, client, mac="02:00:00:00:00:0B")
        clean = screen.frame
        go_on.set()
        await old
    assert screen.frame is clean
    assert not screen.logs


async def test_the_screen_a_panel_left_shows_nothing_of_it(
        hass: HomeAssistant, hass_client_no_auth) -> None:
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, options={"refresh_rate": 900}, subentries_data=[
        ConfigSubentryData(data={**SCREEN_DATA, "name": name, "image_token": name * 8},
                           subentry_type=SUBENTRY_SCREEN, title=name, unique_id=None,
                           subentry_id=name) for name in ("one", "two")])
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    client, hub = await hass_client_no_auth(), entry.runtime_data
    for name in ("one", "two"):
        hub.open_pairing(name)
        dev = FakeTrmnl(client, battery_v="3.95")
        await dev.setup()
        await dev.display()
    assert hub.renderers["one"].snapshot().battery is None
    assert hub.renderers["two"].snapshot().battery == 70
    assert hub.screens["one"].last_checkin is None and hub.screens["two"].last_checkin
    assert hass.states.get("sensor.one_battery").state == "unknown"


async def test_the_same_panel_paired_again_keeps_its_battery(
        hass: HomeAssistant, hub_entry, hass_client_no_auth) -> None:
    client = await hass_client_no_auth()
    await (await _paired(hass, client, battery_v="3.95")).display()
    await _paired(hass, client)
    assert _battery(hub_entry) == 70


async def test_an_automatic_screen_keeps_its_size_until_the_new_panel_polls(
        hass: HomeAssistant, hass_client_no_auth) -> None:
    entry = await _auto_entry(hass)
    client = await hass_client_no_auth()
    with patch.object(fake_trmnl, "MODEL", "v2"):
        await (await _paired(hass, client)).display()
        await hass.async_block_till_done(wait_background_tasks=True)
        await _paired(hass, client, mac="02:00:00:00:00:0B")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.renderers["screen1"].profile.width == 1872


async def test_a_poll_during_a_reload_does_not_undo_a_pairing(
        hass: HomeAssistant, freezer: FrozenDateTimeFactory, hub_entry, hass_client_no_auth,
        hass_storage) -> None:
    client = await hass_client_no_auth()
    dev = await _paired(hass, client)
    new = {}

    async def step(_self):
        """The button's picture takes so long that a reload and a pairing get in between."""
        await _restart(hass, hub_entry)
        new["key"] = (await _paired(hass, client, mac="02:00:00:00:00:0B")).api_key
        await hub_entry.runtime_data.devices.async_flush()

    with patch.object(ScreenRenderer, "async_step", step):
        await client.get("/api/display", headers=dev.display_headers()
                         | {"Update-Source": "button"})
    freezer.tick(CHECKIN_SAVE_DELAY + 1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    saved = hass_storage[f"paperboard.{hub_entry.entry_id}.devices"]["data"]["screen1"]
    assert saved["api_key"] == new["key"]


async def test_a_failed_unload_goes_on_saving(
        hass: HomeAssistant, hub_entry, hass_client_no_auth) -> None:
    await _paired(hass, await hass_client_no_auth())
    devices = hub_entry.runtime_data.devices
    with patch.object(hass.config_entries, "async_unload_platforms", return_value=False):
        assert not await async_unload_entry(hass, hub_entry)
    assert not devices._closed
    assert await async_unload_entry(hass, hub_entry)
    assert devices._closed


async def test_an_odd_byte_in_a_poll_does_not_stop_the_saving(
        hass: HomeAssistant, hub_entry, hass_client_no_auth, hass_storage) -> None:
    client = await hass_client_no_auth()
    dev = await _paired(hass, client, battery_v="3.95")
    lines = [f"{k}: {v}".encode() for k, v in dev.display_headers().items() if k != "FW-Version"]
    reader, writer = await asyncio.open_connection("127.0.0.1", client.server.port)
    writer.write(b"\r\n".join([b"GET /api/display HTTP/1.1", b"Host: test", b"Connection: close",
                               b"FW-Version: 1\xff", *lines, b"", b""]))
    assert b" 200 " in (await reader.read()).split(b"\r\n")[0]
    writer.close()
    await hub_entry.runtime_data.devices.async_flush()
    kept = hass_storage[f"paperboard.{hub_entry.entry_id}.telemetry"]["data"]["screen1"]
    assert kept["values"]["FW-Version"] == "1?" and kept["values"]["Battery-Voltage"] == "3.95"
