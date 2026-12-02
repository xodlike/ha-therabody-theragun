"""Sensors reported by the gun."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, REVOLUTIONS_PER_MINUTE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from . import TheragunConfigEntry
from .entity import TheragunEntity
from .protocol import ATTACHMENTS, STATES, Status

NO_ATTACHMENT = "none"


@dataclass(frozen=True, kw_only=True)
class TheragunSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Status], StateType]


SENSORS: tuple[TheragunSensorDescription, ...] = (
    TheragunSensorDescription(
        key="state",
        translation_key="state",
        device_class=SensorDeviceClass.ENUM,
        options=list(STATES.values()),
        value_fn=lambda status: status.state,
    ),
    TheragunSensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda status: status.battery,
    ),
    TheragunSensorDescription(
        key="motor_speed",
        translation_key="motor_speed",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        value_fn=lambda status: status.motor_speed,
    ),
    TheragunSensorDescription(
        key="force",
        translation_key="force",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda status: status.force,
    ),
    TheragunSensorDescription(
        key="smart_attachment",
        translation_key="smart_attachment",
        device_class=SensorDeviceClass.ENUM,
        options=[NO_ATTACHMENT, *ATTACHMENTS.values()],
        value_fn=lambda status: ATTACHMENTS.get(status.attachment, NO_ATTACHMENT),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TheragunConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        TheragunSensor(entry.runtime_data, entry, description) for description in SENSORS
    )


class TheragunSensor(TheragunEntity, SensorEntity):
    entity_description: TheragunSensorDescription

    @property
    def native_value(self) -> StateType:
        status = self.device.status
        return None if status is None else self.entity_description.value_fn(status)
