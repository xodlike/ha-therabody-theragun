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
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    EntityCategory,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from . import TheragunConfigEntry
from .device import DeviceState
from .entity import TheragunEntity
from .protocol import ATTACHMENTS, STATES, Model

NO_ATTACHMENT = "none"


@dataclass(frozen=True, kw_only=True)
class TheragunSensorDescription(SensorEntityDescription):
    value_fn: Callable[[DeviceState], StateType]
    supported_fn: Callable[[Model], bool] = lambda model: True


def _heart_rate(field: str) -> Callable[[DeviceState], StateType]:
    return lambda state: None if state.heart_rate is None else getattr(state.heart_rate, field)


SENSORS: tuple[TheragunSensorDescription, ...] = (
    TheragunSensorDescription(
        key="state",
        translation_key="state",
        device_class=SensorDeviceClass.ENUM,
        options=list(STATES.values()),
        value_fn=lambda state: state.status.state,
    ),
    TheragunSensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda state: state.status.battery,
    ),
    TheragunSensorDescription(
        key="motor_speed",
        translation_key="motor_speed",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        value_fn=lambda state: state.status.motor_speed,
    ),
    TheragunSensorDescription(
        key="force",
        translation_key="force",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda state: state.status.force,
    ),
    TheragunSensorDescription(
        key="smart_attachment",
        translation_key="smart_attachment",
        device_class=SensorDeviceClass.ENUM,
        options=[NO_ATTACHMENT, *ATTACHMENTS.values()],
        value_fn=lambda state: ATTACHMENTS.get(state.status.attachment, NO_ATTACHMENT),
        supported_fn=lambda model: model.attachments,
    ),
    TheragunSensorDescription(
        key="heart_rate",
        translation_key="heart_rate",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="bpm",
        value_fn=_heart_rate("bpm"),
        supported_fn=lambda model: model.heart_rate,
    ),
    TheragunSensorDescription(
        key="heart_rate_variability",
        translation_key="heart_rate_variability",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        value_fn=_heart_rate("hrv"),
        supported_fn=lambda model: model.heart_rate,
        entity_registry_enabled_default=False,
    ),
    TheragunSensorDescription(
        key="heart_rate_signal",
        translation_key="heart_rate_signal",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_heart_rate("signal"),
        supported_fn=lambda model: model.heart_rate,
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TheragunConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    device = entry.runtime_data
    async_add_entities(
        TheragunSensor(device, entry, description)
        for description in SENSORS
        if description.supported_fn(device.model)
    )


class TheragunSensor(TheragunEntity, SensorEntity):
    entity_description: TheragunSensorDescription

    @property
    def native_value(self) -> StateType:
        if self.device.status is None:
            return None
        return self.entity_description.value_fn(self.device.state)
