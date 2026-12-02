"""Stop every therapy at once."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import TheragunConfigEntry
from .entity import TheragunEntity

STOP = ButtonEntityDescription(key="stop", translation_key="stop")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TheragunConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([TheragunStop(entry.runtime_data, entry, STOP)])


class TheragunStop(TheragunEntity, ButtonEntity):
    """Turns off the motor, the attachment and the LED."""

    async def async_press(self) -> None:
        await self.device.async_stop_all()
