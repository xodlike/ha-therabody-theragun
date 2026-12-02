"""Theragun percussive massage guns over Bluetooth."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .const import CONF_ADDRESS, CONF_NAME, DEFAULT_NAME, DOMAIN, OPTION_AUTO_CONNECT
from .device import TheragunDevice

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
]

type TheragunConfigEntry = ConfigEntry[TheragunDevice]


async def async_setup_entry(hass: HomeAssistant, entry: TheragunConfigEntry) -> bool:
    device = TheragunDevice(
        hass,
        entry.data[CONF_ADDRESS],
        entry.data.get(CONF_NAME, DEFAULT_NAME),
        auto_connect=entry.options.get(OPTION_AUTO_CONNECT, True),
    )
    entry.runtime_data = device
    if not device.model.tested:
        _LOGGER.warning(
            "Support for the %s is experimental and untested. Please report how it works, "
            "with the integration's diagnostics, at "
            "https://github.com/xodlike/ha-therabody-theragun/issues",
            device.model.title,
        )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def update_device_registry() -> None:
        """Record the firmware version the gun reports when it connects."""
        firmware = device.state.firmware
        if firmware is None:
            return
        registry = dr.async_get(hass)
        entry_device = registry.async_get_device_by_identifier(
            (DOMAIN, device.address), entry.entry_id
        )
        if entry_device is not None and entry_device.sw_version != firmware:
            registry.async_update_device(entry_device.id, sw_version=firmware)

    entry.async_on_unload(device.async_add_listener(update_device_registry))
    await device.async_start()

    async def stop(event: Event) -> None:
        await device.async_stop()

    entry.async_on_unload(device.async_stop)
    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TheragunConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
