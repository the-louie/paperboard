"""HTTP views. Device-facing views authenticate themselves (requires_auth=False) and always
*return* error responses - never raise HTTPUnauthorized - so HA's ip_ban is untouched (T-03).
Responses are built directly so they are never gzip-compressed (the firmware cannot inflate).
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import time
from http import HTTPStatus
from ipaddress import ip_address
from typing import Any

from aiohttp import web
from homeassistant.components import persistent_notification
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.network import is_cloud_connection
from homeassistant.util import dt as dt_util
from homeassistant.util.network import is_local

from .const import DOMAIN, SIGNAL_CHECKIN
from .devices import PairedDevice, new_device
from .runtime import HubRuntime, ScreenRuntime

_LOGGER = logging.getLogger(__name__)

IMAGE_URL = "/api/paperboard/image/{screen_id}/{token}/{filename}"


def image_path(screen: ScreenRuntime, ext: str = "png") -> str:
    """Path of the screen's current image; the filename (content hash) only busts caches."""
    name = screen.frame.sha if screen.frame else "pending"
    return f"/api/paperboard/image/{screen.subentry_id}/{screen.image_token}/{name}.{ext}"


def base_url(hub: HubRuntime, request: web.Request) -> str:
    """Configured base URL, else the origin the device used to reach us."""
    return hub.base_url or f"{request.scheme}://{request.host}"


# Headers in which proxies name the client. HA only rewrites request.remote for a configured
# trusted proxy (use_x_forwarded_for + trusted_proxies), so a proxy it does not know about
# shows up only here. A panel talking to HA directly never sends any of them.
_CLIENT_IP_HEADERS = ("X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP", "True-Client-IP")


def _parse_addr(value: str) -> str:
    """'1.2.3.4', '1.2.3.4:5678', '[2001:db8::1]:443', '"[::1]"' -> the bare address."""
    value = value.strip().strip('"')
    if value.startswith("["):
        return value[1:value.find("]")] if "]" in value else value
    if value.count(":") == 1:  # IPv4 with a port; a bare IPv6 address has several colons
        return value.split(":")[0]
    return value


def forwarded_clients(request: web.Request) -> list[str]:
    """Every client address a proxy put in the request headers."""
    found: list[str] = []
    for name in _CLIENT_IP_HEADERS:
        for value in request.headers.getall(name, []):
            found += [_parse_addr(v) for v in value.split(",") if v.strip()]
    for value in request.headers.getall("Forwarded", []):
        for part in value.replace(",", ";").split(";"):
            key, _, val = part.strip().partition("=")
            if key.lower() == "for":
                found.append(_parse_addr(val))
    return found


def from_local_network(hass: HomeAssistant, request: web.Request, log: bool = True) -> bool:
    """True for LAN/loopback clients that came in neither through Nabu Casa nor through a
    proxy that names a client outside the LAN. An address that cannot be parsed (for example
    an obfuscated `Forwarded: for=_hidden`) counts as not local."""
    if is_cloud_connection(hass):
        return False
    try:
        if not is_local(ip_address(request.remote or "")):
            return False
    except ValueError:
        return False
    for addr in forwarded_clients(request):
        try:
            local = is_local(ip_address(addr))
        except ValueError:
            local = False
        if not local:
            if not log:
                return False
            _LOGGER.warning(
                "Pairing refused: the request came through a proxy on behalf of %s, which is "
                "not on the local network. Pair the panel from the local network, or set "
                "use_x_forwarded_for and trusted_proxies under http: if the proxy is yours",
                addr[:64])
            return False
    return True


MAX_ID_LEN = 64  # a MAC is 17; BYOD panels and emulators may send other IDs, so no format check


def device_id(request: web.Request) -> str:
    """The device's ID header, stripped, upper-cased and capped, the same everywhere it is read
    so the stored value and the lookup value always match."""
    return request.headers.get("ID", "").strip()[:MAX_ID_LEN].upper()


def _json(payload: dict) -> web.Response:
    """Uncompressed JSON (HomeAssistantView.json() gzips bodies over 1 kB)."""
    return web.Response(text=json.dumps(payload), content_type="application/json")


def _hub(hass: HomeAssistant) -> HubRuntime | None:
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        return entry.runtime_data
    return None


class ImageView(HomeAssistantView):
    """Serves a screen's current frame to devices and generic image clients."""

    url = IMAGE_URL
    name = "api:paperboard:image"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, screen_id: str, token: str,
                  filename: str) -> web.Response:
        """Current frame. aiohttp drops the body of HEAD responses but keeps the headers."""
        hub = _hub(self.hass)
        screen = hub.screens.get(screen_id) if hub else None
        if screen is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        if not hmac.compare_digest(token.encode(), screen.image_token.encode()):
            return web.Response(status=HTTPStatus.FORBIDDEN)
        if screen.frame is None:
            return web.Response(status=HTTPStatus.SERVICE_UNAVAILABLE,
                                headers={"Retry-After": "60"})
        etag = f'"{screen.frame.sha}"'
        headers = {"ETag": etag, "Cache-Control": "no-cache",
                   "X-Paperboard-Stale": "1" if screen.stale else "0"}
        if request.headers.get("If-None-Match") == etag:
            return web.Response(status=HTTPStatus.NOT_MODIFIED, headers=headers)
        if filename.endswith(".bmp"):
            return web.Response(body=screen.bmp(), content_type="image/bmp", headers=headers)
        return web.Response(body=screen.frame.png, content_type="image/png", headers=headers)

    async def head(self, request: web.Request, screen_id: str, token: str,
                   filename: str) -> web.Response:
        """HA registers only the methods a view defines."""
        return await self.get(request, screen_id, token, filename)


def _ask_owner_to_repair(hass: HomeAssistant, hub: HubRuntime, mac: str,
                         request: web.Request) -> None:
    """A panel this hub paired before asks to pair while the window is closed: almost always a
    factory reset. Tell the owner instead of re-pairing by itself (a MAC can be spoofed), with
    both addresses so a stranger using the panel's MAC stands out."""
    screen_id = hub.devices.screen_for_mac(mac)
    screen = hub.screens.get(screen_id) if screen_id else None
    if screen is None or not from_local_network(hass, request, log=False):
        return
    device = hub.devices.devices[screen.subentry_id]
    ir.async_create_issue(
        hass, DOMAIN, f"repair_wanted_{screen.subentry_id}", is_fixable=False,
        severity=ir.IssueSeverity.WARNING, translation_key="repair_wanted",
        translation_placeholders={"screen": screen.name, "code": device.friendly_id,
                                  "ip": request.remote or "?",
                                  "last_ip": device.last_ip or "?"})


MAX_TRACKED_REJECTED = 50
REJECTED_ALERT_PER_HOUR = 10


def _count_rejected(hass: HomeAssistant, hub: HubRuntime, mac: str,
                    request: web.Request) -> None:
    """Raise a Repairs issue when one device ID on the LAN polls with a wrong key more than 10
    times an hour. Requests without an ID or from outside the LAN (internet scanners on an
    exposed HA) are not counted: the alert speaks of a device on your network. Bounded: at
    most 50 IDs are tracked, so random IDs cannot fill memory."""
    if not mac or not from_local_network(hass, request, log=False):
        return
    now = time.time()
    key = mac
    polls = [t for t in hub.rejected_polls.pop(key, []) if now - t < 3600] + [now]
    hub.rejected_polls[key] = polls[-(REJECTED_ALERT_PER_HOUR + 1):]
    while len(hub.rejected_polls) > MAX_TRACKED_REJECTED:
        hub.rejected_polls.pop(next(iter(hub.rejected_polls)))
    if len(polls) > REJECTED_ALERT_PER_HOUR:
        ir.async_create_issue(
            hass, DOMAIN, "unknown_device", is_fixable=False,
            severity=ir.IssueSeverity.WARNING, translation_key="unknown_device",
            translation_placeholders={"mac": key[-5:], "ip": request.remote or "?"})


def _notify_paired(hass: HomeAssistant, screen: ScreenRuntime, device: PairedDevice,
                   remote: str, last_ip: str | None = None) -> None:
    """Make every pairing visible, so a device that took the window before the real panel is
    noticed. One notification per screen: a new pairing replaces the old one."""
    persistent_notification.async_create(
        hass,
        f"**{screen.name}** was paired with the device whose screen shows the code "
        f"**{device.friendly_id}** (MAC ending {device.mac[-5:]}, from {remote}"
        + (f"; this MAC last checked in from {last_ip}" if last_ip else "") + ").\n\n"
        "If your panel shows another code, or you did not pair anything, press **Pair "
        "device** on the screen and pair your panel again: that replaces this device.",
        title="Paperboard: screen paired",
        notification_id=f"{DOMAIN}_paired_{screen.subentry_id}")


async def _draw_for_new_panel(renderer: Any) -> None:
    try:
        await renderer.async_render()
    except Exception:  # the next minute's drawing tries again
        _LOGGER.exception("Could not draw %s for its new panel", renderer.screen.name)


class SetupView(HomeAssistantView):
    """GET /api/setup: pairs a device, but only inside the window (docs/design/device-api.md)."""

    url = "/api/setup"
    extra_urls = ("/api/setup/",)  # firmware up to 1.6.9 (issue #8)
    name = "api:paperboard:setup"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        hub = _hub(self.hass)
        mac = device_id(request)
        if hub is None or not mac:
            return _json({"status": 404, "message": "Missing device ID"})
        # Pairing needs the window, also for a MAC this hub already knows: the MAC is visible to
        # every device on the LAN, so it proves nothing (HACS review 2026-11-09).
        screen_id = hub.pairing_target()
        screen = hub.screens.get(screen_id) if screen_id else None
        if screen is not None and not from_local_network(self.hass, request):
            # The views are reachable through every HA URL (Nabu Casa, proxies). Pairing hands
            # out a key that reveals the dashboard, so only devices on the LAN may pair.
            return _json({"status": 404, "message": "Pairing is only allowed from the "
                                                    "local network."})
        if screen is None:
            _ask_owner_to_repair(self.hass, hub, mac, request)
            return _json({"status": 404, "message": "Pairing is closed. Press Pair on the "
                                                    "screen in Home Assistant."})
        previous = hub.devices.devices.get(hub.devices.screen_for_mac(mac) or "")
        device = new_device(mac)
        changed = hub.devices.bind(screen.subentry_id, device)
        hub.close_pairing()
        ir.async_delete_issue(self.hass, DOMAIN, f"repair_wanted_{screen.subentry_id}")
        ir.async_delete_issue(self.hass, DOMAIN, "unknown_device")
        hub.rejected_polls.pop(mac, None)
        _notify_paired(self.hass, screen, device, request.remote or "?",
                       previous.last_ip if previous else None)
        for sid in changed & set(hub.screens):
            hub.screens[sid].panel_changed()
            async_dispatcher_send(self.hass, SIGNAL_CHECKIN.format(sid))
        # The new panel fetches its first picture right after this answer: without the values of
        # the one before it. The key matters more, so a slow or failed drawing never holds it up.
        for sid in changed & set(hub.renderers):
            drawing = self.hass.async_create_background_task(
                _draw_for_new_panel(hub.renderers[sid]), "paperboard new panel")
            if sid == screen.subentry_id:
                await asyncio.wait({drawing}, timeout=PAIRING_DRAW_WAIT)
        return _json({"status": 200, "api_key": device.api_key,
                      "friendly_id": device.friendly_id,
                      "image_url": base_url(hub, request) + image_path(screen, "bmp"),
                      "message": f"Paired with {screen.name}"})


# Firmware headers kept as telemetry (research notes, firmware 1.8.19; WiFi-Band and Wake-Time
# seen on the owner's 1.8.10). Never the Access-Token.
# Update-Source values the TRMNL firmware sends after a button wake
# (usetrmnl/firmware lib/trmnl/src/logging_parsers.cpp: GPIO -> "button", EXT0/EXT1 on S3).
BUTTON_SOURCES = frozenset({"button", "EXT0", "EXT1"})
TELEMETRY_HEADERS = ("Battery-Voltage", "RSSI", "FW-Version", "Model", "Width", "Height",
                     "Refresh-Rate", "Image-Cached", "Wake-Time", "Reset-Reason", "WiFi-Band",
                     "Update-Source")
MAX_HEADER_TEXT = 100
PAIRING_DRAW_WAIT = 3  # s


def _header_text(value: str) -> str:
    """Text that can be stored: a byte that isn't UTF-8 would stop the whole file from being
    saved, and a sensor's state may be at most 255 characters."""
    return value.encode("utf-8", "replace").decode()[:MAX_HEADER_TEXT]


def _authenticated_screen(hub: HubRuntime | None, request: web.Request) -> ScreenRuntime | None:
    """The screen whose paired device matches the ID + Access-Token headers."""
    mac = device_id(request)
    token = request.headers.get("Access-Token", "")
    screen_id = hub.devices.screen_for_mac(mac) if hub and mac else None
    device = hub.devices.devices.get(screen_id) if hub and screen_id else None
    if device is None or not hmac.compare_digest(token.encode(), device.api_key.encode()):
        return None
    return hub.screens.get(screen_id)


def _refresh_rate(hass: HomeAssistant, hub: HubRuntime, screen: ScreenRuntime) -> int:
    """The screen's rate, shortened so the device wakes just after the next schedule switch."""
    renderer = hub.renderers.get(screen.subentry_id)
    now = dt_util.now()
    rate = screen.refresh_rate
    schedule = getattr(getattr(renderer, "layout", None), "schedule", None)
    if schedule is not None:
        states = {e: {"state": s.state} for e in schedule.conditions
                  if (s := hass.states.get(e)) is not None}
        rate = schedule.refresh_rate(now, states, screen.refresh_rate)
    if renderer is not None and renderer.held_layout(now) is not None:
        # Wake just after a button hold ends, so the schedule comes back on time.
        until = int((renderer.held[1] - now).total_seconds()) + 30
        rate = max(60, min(rate, until))
    return rate


class DisplayView(HomeAssistantView):
    """GET /api/display: authenticated poll -> current image and refresh rate."""

    url = "/api/display"
    extra_urls = ("/api/display/",)  # firmware up to 1.5.1
    name = "api:paperboard:display"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        hub = _hub(self.hass)
        if hub is None:
            # Not loaded (starting, or setup failed): never tell a paired device it is unknown,
            # or it drops its key and needs pairing again. Ask it to come back in a minute.
            return _json({"status": 202, "message": "Paperboard is not ready",
                          "refresh_rate": 60})
        screen = _authenticated_screen(hub, request)
        if screen is None:
            mac = device_id(request)
            hub.last_rejected = {"mac": mac or "?", "ip": request.remote or "?",
                                 "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
            _count_rejected(self.hass, hub, mac, request)
            if not request.headers.get("Access-Token"):
                # No key yet: setup timed out or failed. Firmware 1.5.12 to 1.8.23 clears its
                # Wi-Fi on a 500, but on 202 it keeps it, wakes again in 5 s and asks for a key.
                return _json({"status": 202, "message": "No key yet, run setup again",
                              "refresh_rate": 60})
            # JSON status 500 without reset_firmware: the firmware drops its key and re-runs
            # setup (which only succeeds inside a pairing window). Firmware 1.5.12 to 1.8.23
            # also clears its Wi-Fi and server address.
            return _json({"status": 500, "message": "Unknown device, re-running setup"})

        screen.telemetry = {h: _header_text(request.headers[h]) for h in TELEMETRY_HEADERS
                            if h in request.headers}
        # Before anything is awaited: another panel may be paired to the screen meanwhile.
        hub.devices.record_telemetry(screen.subentry_id, screen.telemetry)
        device = hub.devices.devices.get(screen.subentry_id)
        now = time.time()
        if request.headers.get("Update-Source") in BUTTON_SOURCES:
            # B-089: render before answering, so this very wake shows the new layout.
            renderer = hub.renderers.get(screen.subentry_id)
            if renderer is not None:
                if request.headers.get("special_function"):
                    await renderer.async_resume()  # double click: back to the schedule
                else:
                    await renderer.async_step()  # short press: next layout
        rate = 60 if screen.frame is None else _refresh_rate(self.hass, hub, screen)
        if hub.devices.devices.get(screen.subentry_id) is device:
            screen.last_checkin, screen.last_rate = now, rate
            hub.devices.record_checkin(screen.subentry_id, now, rate, request.remote)
            async_dispatcher_send(self.hass, SIGNAL_CHECKIN.format(screen.subentry_id))
        if screen.frame is None:
            return _json({"status": 202, "message": "No image rendered yet",
                          "refresh_rate": rate})
        return _json({"status": 0,
                      "image_url": base_url(hub, request) + image_path(screen),
                      "filename": screen.frame.sha,
                      "refresh_rate": rate,
                      "update_firmware": False, "reset_firmware": False,
                      "special_function": "none"})


MAX_LOG_BODY = 64 * 1024
LOG_FIELDS = ("created_at", "message", "level", "source_path", "source_line", "wifi_signal",
              "battery_voltage", "firmware_version", "wake_reason", "special_function",
              "free_heap_size", "refresh_rate", "sleep_duration", "retry")


MAX_LOG_FIELD = 500  # characters; firmware lines are far shorter
_DROP = object()


def _log_value(value: object) -> object:
    """Plain values only (the firmware sends nothing else); long text is cut."""
    if isinstance(value, str):
        return value[:MAX_LOG_FIELD]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _DROP


class LogView(HomeAssistantView):
    """POST /api/log: keep the device's recent log lines for diagnostics."""

    url = "/api/log"
    extra_urls = ("/api/log/",)
    name = "api:paperboard:log"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        screen = _authenticated_screen(_hub(self.hass), request)
        if screen is None:
            return web.Response(status=HTTPStatus.FORBIDDEN)
        if (request.content_length or 0) > MAX_LOG_BODY:
            return web.Response(status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        # Content-Length is absent on a chunked body: read at most the limit from the stream.
        body = b""
        while len(body) <= MAX_LOG_BODY and (chunk := await request.content.read(
                MAX_LOG_BODY + 1 - len(body))):
            body += chunk
        if len(body) > MAX_LOG_BODY:
            return web.Response(status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        try:
            payload = json.loads(body)
        except ValueError:
            return web.Response(status=HTTPStatus.BAD_REQUEST)
        entries = payload.get("logs", []) if isinstance(payload, dict) else []
        if not isinstance(entries, list):
            return web.Response(status=HTTPStatus.BAD_REQUEST)
        for entry in entries[:50]:
            if isinstance(entry, dict):
                screen.logs.append({k: _log_value(entry[k]) for k in LOG_FIELDS
                                    if k in entry and _log_value(entry[k]) is not _DROP})
        return web.Response(status=HTTPStatus.NO_CONTENT)
