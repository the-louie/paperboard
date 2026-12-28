"""Paired-device secrets, kept in HA's .storage rather than in the config entry.

Writing them into the screen subentry would fire the update listener and reload the hub in
the middle of pairing (the device fetches its first image right after /api/setup).
"""

from __future__ import annotations

import hashlib
import logging
import secrets
from dataclasses import asdict, dataclass
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
CHECKIN_SAVE_DELAY = 30  # s; unload flushes, so a restart never loses the last check-in


@dataclass
class PairedDevice:
    mac: str
    api_key: str
    friendly_id: str
    # B-093: kept across restarts so the missed-check-in alert is not blind after one.
    last_checkin: float | None = None  # time.time() of the last authenticated poll
    last_rate: int | None = None  # refresh_rate (s) given to the device in that answer
    # Where that poll came from: shown when someone asks to pair with this MAC, because a MAC
    # (and the friendly ID derived from it) can be spoofed, an address on the LAN less easily.
    last_ip: str | None = None


def friendly_id(mac: str) -> str:
    """Same scheme as the owner's trmnl-service, so the panel shows a familiar code."""
    return hashlib.sha256(mac.upper().encode()).hexdigest()[:6].upper()


def new_device(mac: str) -> PairedDevice:
    return PairedDevice(mac=mac.upper(), api_key=secrets.token_urlsafe(32),
                        friendly_id=friendly_id(mac))


class DeviceStore:
    """screen subentry_id -> PairedDevice, persisted with a debounce."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, dict[str, str]]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.devices")
        # In a file of its own: releases up to 0.4.3 refuse to load a device with a field they
        # don't know, so a new one in the file above would stop anybody who goes back to one.
        self._telemetry_store: Store[dict[str, dict[str, Any]]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.telemetry")
        self.devices: dict[str, PairedDevice] = {}
        # screen subentry_id -> {"panel": friendly ID, "values": headers of its last poll}. With
        # the panel's ID, because an older release pairs another panel without touching this.
        self._telemetry: dict[str, dict[str, Any]] = {}
        self._closed = False

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.devices = {sid: PairedDevice(**d) for sid, d in data.items()}
        try:
            self._telemetry = dict(await self._telemetry_store.async_load() or {})
        except Exception as err:  # only the last battery value and size are lost
            _LOGGER.warning("Could not read the panels' last values, starting without: %s", err)

    def bind(self, screen_id: str, device: PairedDevice) -> set[str]:
        """Pair the panel to the screen; returns the screens that got another panel, or none."""
        old = self.devices.get(screen_id)
        changed = set() if old is not None and old.mac == device.mac else {screen_id}
        # One MAC belongs to one screen: re-pairing elsewhere unbinds it here.
        for sid in [s for s, d in self.devices.items() if d.mac == device.mac]:
            del self.devices[sid]
            if sid != screen_id:
                changed.add(sid)
        self.devices[screen_id] = device
        for sid in changed:
            self._telemetry.pop(sid, None)
        self._save(1)
        return changed

    def record_checkin(self, screen_id: str, at: float, rate: int,
                       ip: str | None = None) -> None:
        device = self.devices.get(screen_id)
        if device is None:
            return
        device.last_checkin, device.last_rate = at, rate
        if ip:
            device.last_ip = ip
        self._save(CHECKIN_SAVE_DELAY)

    def telemetry(self, screen_id: str) -> dict[str, str]:
        """What the panel now paired to the screen sent in its last poll, else nothing."""
        device, kept = self.devices.get(screen_id), self._telemetry.get(screen_id)
        if device is None or not isinstance(kept, dict) or kept.get("panel") != device.friendly_id:
            return {}
        values = kept.get("values")
        if not isinstance(values, dict):
            return {}
        return {k: v for k, v in values.items() if isinstance(v, str)}

    def record_telemetry(self, screen_id: str, values: dict[str, str]) -> None:
        """Saved with the check-in that follows."""
        if (device := self.devices.get(screen_id)) is not None:
            self._telemetry[screen_id] = {"panel": device.friendly_id, "values": values}

    def forget(self, screen_id: str) -> None:
        self._telemetry.pop(screen_id, None)
        if self.devices.pop(screen_id, None):
            self._save(1)

    async def async_flush(self) -> None:
        """Write now."""
        await self._store.async_save(self._data())
        await self._telemetry_store.async_save(self._telemetry)

    async def async_close(self) -> None:
        """The last write, on unload: a reload must never lose a pairing made just before it (the
        delayed save would otherwise still be pending when the new store loads). A poll that is
        still being answered saves nothing after this: it would undo a pairing made since."""
        self._closed = True
        await self.async_flush()

    def _save(self, delay: int) -> None:
        if self._closed:
            return
        self._store.async_delay_save(self._data, delay)
        self._telemetry_store.async_delay_save(lambda: self._telemetry, delay)

    def screen_for_mac(self, mac: str) -> str | None:
        return next((sid for sid, d in self.devices.items() if d.mac == mac.upper()), None)

    def _data(self) -> dict[str, dict[str, str]]:
        return {sid: asdict(d) for sid, d in self.devices.items()}
