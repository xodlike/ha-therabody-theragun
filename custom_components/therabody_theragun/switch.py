"""Motor, LED, heart-rate monitor and lock, and releasing the gun for the Therabody app."""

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
HEART_RATE_MONITOR = SwitchEntityDescription(
    key="heart_rate_monitor", translation_key="heart_rate_monitor"
)
LOCK = SwitchEntityDescription(key="lock", translation_key="lock")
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
    model = device.model
    entities: list[SwitchEntity] = [
        TheragunMotor(device, entry, MOTOR),
        TheragunAutoConnect(device, entry, AUTO_CONNECT),
    ]
    if model.led:
        entities.append(TheragunLed(device, entry, LED))
    if model.heart_rate:
        entities.append(TheragunHeartRateMonitor(device, entry, HEART_RATE_MONITOR))
    if model.lock:
        entities.append(TheragunLock(device, entry, LOCK))
    async_add_entities(entities)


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


class TheragunHeartRateMonitor(TheragunEntity, SwitchEntity):
    """Measures heart rate while a fingertip rests on the sensor in the handle."""

    @property
    def is_on(self) -> bool | None:
        status = self.device.status
        return None if status is None else status.heart_rate_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.device.async_set_heart_rate_monitor(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.device.async_set_heart_rate_monitor(False)


class TheragunLock(TheragunEntity, SwitchEntity):
    """Locks the gun, as the Therabody app does for the models that offer it."""

    @property
    def is_on(self) -> bool | None:
        status = self.device.status
        return None if status is None else status.state == "locked"

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.device.async_set_lock(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.device.async_set_lock(False)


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
