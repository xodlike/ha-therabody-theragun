"""Pause, resume, or stop every therapy at once."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import TheragunConfigEntry
from .device import TheragunDevice
from .entity import TheragunEntity


@dataclass(frozen=True, kw_only=True)
class TheragunButtonDescription(ButtonEntityDescription):
    press_fn: Callable[[TheragunDevice], Awaitable[None]]
    # The gun state the button applies to; None for any.
    when: str | None = None


BUTTONS = (
    TheragunButtonDescription(
        key="stop", translation_key="stop", press_fn=lambda device: device.async_stop_all()
    ),
    TheragunButtonDescription(
        key="pause",
        translation_key="pause",
        when="active",
        press_fn=lambda device: device.async_pause(),
    ),
    TheragunButtonDescription(
        key="resume",
        translation_key="resume",
        when="paused",
        press_fn=lambda device: device.async_resume(),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TheragunConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        TheragunButton(entry.runtime_data, entry, description) for description in BUTTONS
    )


class TheragunButton(TheragunEntity, ButtonEntity):
    entity_description: TheragunButtonDescription

    @property
    def available(self) -> bool:
        status = self.device.status
        when = self.entity_description.when
        return status is not None and (when is None or status.state == when)

    async def async_press(self) -> None:
        await self.entity_description.press_fn(self.device)
