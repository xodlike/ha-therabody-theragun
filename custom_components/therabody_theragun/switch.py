"""Motor and LED on/off, and releasing the gun for the Therabody app."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import TheragunConfigEntry
from .const import OPTION_AUTO_CONNECT
from .entity import TheragunEntity

MOTOR = SwitchEntityDescription(key="motor", translation_key="motor")
LED = SwitchEntityDescription(key="led", translation_key="led")
AUTO_CONNECT = SwitchEntityDescription(
    key="auto_connect",
    translation_key="auto_connect",
    entity_category=EntityCategory.CONFIG,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TheragunConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    device = entry.runtime_data
    async_add_entities(
        [
            TheragunMotor(device, entry, MOTOR),
            TheragunLed(device, entry, LED),
            TheragunAutoConnect(device, entry, AUTO_CONNECT),
        ]
    )


class TheragunMotor(TheragunEntity, SwitchEntity):
    """Starts the motor at the speed level entity's value."""

    @property
    def available(self) -> bool:
        status = self.device.status
        return status is not None and status.motor_allowed

    @property
    def is_on(self) -> bool | None:
        status = self.device.status
        return None if status is None else status.speed_level > 0

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.device.async_start_motor()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.device.async_stop_motor()


class TheragunLed(TheragunEntity, SwitchEntity):
    """The LED light therapy."""

    @property
    def is_on(self) -> bool | None:
        status = self.device.status
        return None if status is None else status.led_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.device.async_set_led(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.device.async_set_led(False)


class TheragunAutoConnect(TheragunEntity, SwitchEntity):
    """When off, Home Assistant disconnects and leaves the gun free."""

    def __init__(self, device, entry, description) -> None:
        super().__init__(device, entry, description)
        self._entry = entry

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.device.auto_connect

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set(False)

    async def _async_set(self, enabled: bool) -> None:
        # Options persist the choice; no update listener, so this does not reload.
        self.hass.config_entries.async_update_entry(
            self._entry, options={**self._entry.options, OPTION_AUTO_CONNECT: enabled}
        )
        await self.device.async_set_auto_connect(enabled)
