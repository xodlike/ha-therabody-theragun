"""Shared entity identity and push updates."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription

from .const import DOMAIN, MANUFACTURER
from .device import TheragunDevice


class TheragunEntity(Entity):
    """An entity updated from the gun's status reports."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self, device: TheragunDevice, entry: ConfigEntry, description: EntityDescription
    ) -> None:
        self.device = device
        self.entity_description = description
        self._attr_unique_id = f"{device.address}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device.address)},
            connections={(CONNECTION_BLUETOOTH, device.address)},
            name=entry.title,
            manufacturer=MANUFACTURER,
            model=device.model.title,
        )

    @property
    def available(self) -> bool:
        return self.device.status is not None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.device.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
