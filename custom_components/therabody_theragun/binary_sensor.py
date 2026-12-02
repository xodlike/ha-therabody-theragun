"""Connection, charging and fault indicators."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import TheragunConfigEntry
from .entity import TheragunEntity

CONNECTED = BinarySensorEntityDescription(
    key="connected",
    translation_key="connected",
    device_class=BinarySensorDeviceClass.CONNECTIVITY,
    entity_category=EntityCategory.DIAGNOSTIC,
)
CHARGING = BinarySensorEntityDescription(
    key="charging",
    device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
)
PROBLEM = BinarySensorEntityDescription(
    key="problem",
    device_class=BinarySensorDeviceClass.PROBLEM,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TheragunConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    device = entry.runtime_data
    async_add_entities(
        [
            TheragunConnectedSensor(device, entry, CONNECTED),
            TheragunChargingSensor(device, entry, CHARGING),
            TheragunProblemSensor(device, entry, PROBLEM),
        ]
    )


class TheragunConnectedSensor(TheragunEntity, BinarySensorEntity):
    """Whether Home Assistant holds the gun's Bluetooth connection."""

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.device.connected


class TheragunChargingSensor(TheragunEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool | None:
        status = self.device.status
        return None if status is None else status.charging


class TheragunProblemSensor(TheragunEntity, BinarySensorEntity):
    """On while the gun reports a fault, such as an overheated motor or battery."""

    @property
    def is_on(self) -> bool | None:
        status = self.device.status
        return None if status is None else bool(status.errors)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        status = self.device.status
        return None if status is None else {"errors": list(status.errors)}
