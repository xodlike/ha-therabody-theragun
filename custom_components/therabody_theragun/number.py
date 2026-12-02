"""Motor speed level and smart attachment levels."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import TheragunConfigEntry
from .entity import TheragunEntity
from .protocol import ATTACHMENT_LEVELS, ATTACHMENTS, SPEED_LEVELS, Kind

SPEED_LEVEL = NumberEntityDescription(
    key="speed_level",
    translation_key="speed_level",
    native_min_value=1,
    native_max_value=SPEED_LEVELS,
    native_step=1,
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
    async_add_entities(
        [
            TheragunSpeedLevel(device, entry, SPEED_LEVEL),
            *(
                TheragunAttachmentLevel(device, entry, _attachment_level(kind), kind)
                for kind in ATTACHMENTS
            ),
        ]
    )


class TheragunSpeedLevel(TheragunEntity, NumberEntity):
    """The running motor's speed, or the speed the motor switch starts it at."""

    @property
    def available(self) -> bool:
        status = self.device.status
        return status is not None and status.motor_allowed

    @property
    def native_value(self) -> float | None:
        status = self.device.status
        if status is None:
            return None
        return status.speed_level or self.device.speed_level

    async def async_set_native_value(self, value: float) -> None:
        await self.device.async_set_speed_level(int(value))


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
