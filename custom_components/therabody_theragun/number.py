"""Motor speed and smart attachment levels."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.const import REVOLUTIONS_PER_MINUTE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import TheragunConfigEntry
from .entity import TheragunEntity
from .protocol import ATTACHMENT_LEVELS, ATTACHMENTS, SPEED_MAX, SPEED_MIN, SPEED_STEP, Kind

SPEED_LEVEL = NumberEntityDescription(
    key="speed_level",
    translation_key="speed_level",
    native_min_value=1,
    native_step=1,
    mode=NumberMode.SLIDER,
)
SPEED = NumberEntityDescription(
    key="speed",
    translation_key="speed",
    native_min_value=SPEED_MIN,
    native_max_value=SPEED_MAX,
    native_step=SPEED_STEP,
    native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
    mode=NumberMode.SLIDER,
)


def _attachment_level(kind: Kind) -> NumberEntityDescription:
    name = ATTACHMENTS[kind]
    return NumberEntityDescription(
        key=f"{name}_level",
        translation_key=f"{name}_level",
        native_min_value=0,
        native_max_value=ATTACHMENT_LEVELS,
        native_step=1,
        mode=NumberMode.SLIDER,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TheragunConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    device = entry.runtime_data
    entities: list[NumberEntity] = [
        TheragunSpeedLevel(device, entry, SPEED_LEVEL),
        TheragunSpeed(device, entry, SPEED),
    ]
    if device.model.attachments:
        entities.extend(
            TheragunAttachmentLevel(device, entry, _attachment_level(kind), kind)
            for kind in ATTACHMENTS
        )
    async_add_entities(entities)


class TheragunSpeedLevel(TheragunEntity, NumberEntity):
    """The running motor's speed, or the speed the motor switch starts it at."""

    @property
    def available(self) -> bool:
        status = self.device.status
        return status is not None and status.motor_allowed

    @property
    def native_max_value(self) -> float:
        return self.device.model.speed_levels

    @property
    def native_value(self) -> float | None:
        status = self.device.status
        if status is None:
            return None
        return status.speed_level or self.device.speed_level

    async def async_set_native_value(self, value: float) -> None:
        await self.device.async_set_speed_level(int(value))


class TheragunSpeed(TheragunEntity, NumberEntity):
    """The exact speed of the running motor, between the speed levels."""

    @property
    def available(self) -> bool:
        status = self.device.status
        return status is not None and status.motor_allowed and status.speed_level > 0

    @property
    def native_value(self) -> float | None:
        status = self.device.status
        return None if status is None else status.target_speed

    async def async_set_native_value(self, value: float) -> None:
        await self.device.async_set_speed(int(value))


class TheragunAttachmentLevel(TheragunEntity, NumberEntity):
    """Heat, cold or vibration level, available while that attachment is fitted."""

    def __init__(self, device, entry, description, kind: Kind) -> None:
        super().__init__(device, entry, description)
        self._kind = kind

    @property
    def available(self) -> bool:
        status = self.device.status
        return status is not None and status.attachment == self._kind

    @property
    def native_value(self) -> float | None:
        status = self.device.status
        return None if status is None else status.levels.get(self._kind)

    async def async_set_native_value(self, value: float) -> None:
        await self.device.async_set_attachment_level(self._kind, int(value))
