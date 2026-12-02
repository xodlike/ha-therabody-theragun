"""Connection lifecycle, sensors and controls in Home Assistant."""

from datetime import timedelta

import pytest
from bleak import BleakError
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.therabody_theragun.const import DOMAIN, OPTION_AUTO_CONNECT

from .conftest import ADDRESS, RUNNING

CONNECTED = "binary_sensor.theragun_pro_plus_connected"
MOTOR = "switch.theragun_pro_plus_motor"
LED = "switch.theragun_pro_plus_led_light"
SPEED = "number.theragun_pro_plus_speed_level"
HEAT = "number.theragun_pro_plus_heat_level"
COLD = "number.theragun_pro_plus_cold_level"
FORCE = "sensor.theragun_pro_plus_force"
AUTO_CONNECT = "switch.theragun_pro_plus_auto_connect"


def state(hass, entity_id):
    return hass.states.get(entity_id).state


async def call(hass, domain, service, entity_id, **data):
    await hass.services.async_call(domain, service, {"entity_id": entity_id, **data}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)


async def tick(hass, freezer, seconds):
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_connects_and_reports_status(hass, integration, gun):
    assert [write[2] for write in gun.writes] == [0x42, 0x20, 0x10, 0x55]
    assert state(hass, CONNECTED) == STATE_ON
    assert state(hass, "sensor.theragun_pro_plus_state") == "standby"
    assert state(hass, "sensor.theragun_pro_plus_battery") == "93"
    assert state(hass, "sensor.theragun_pro_plus_smart_attachment") == "heat"
    assert state(hass, MOTOR) == STATE_OFF
    assert state(hass, HEAT) == "0"
    assert state(hass, COLD) == STATE_UNAVAILABLE

    gun.push(RUNNING)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert state(hass, "sensor.theragun_pro_plus_motor_speed") == "1772"
    assert state(hass, FORCE) == "19"
    assert state(hass, MOTOR) == STATE_ON
    assert state(hass, HEAT) == "2"

    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, ADDRESS), integration.entry_id
    )
    assert (device.manufacturer, device.model, device.sw_version) == (
        "Therabody",
        "Theragun PRO Plus",
        "1.0.4",
    )


async def test_motor_starts_at_chosen_speed_level(hass, integration, gun):
    await call(hass, "number", "set_value", SPEED, value=3)
    assert gun.controls() == []
    assert state(hass, SPEED) == "3"

    await call(hass, "switch", "turn_on", MOTOR)
    assert state(hass, MOTOR) == STATE_ON
    await call(hass, "number", "set_value", SPEED, value=4)
    await call(hass, "switch", "turn_off", MOTOR)

    assert gun.controls() == [
        "010100000003000000",
        "010100000004000000",
        "010100000000000000",
    ]
    assert state(hass, MOTOR) == STATE_OFF
    assert state(hass, SPEED) == "4"


async def test_motor_off_leaves_heat_and_stop_ends_everything(hass, integration, gun):
    await call(hass, "number", "set_value", HEAT, value=2)
    await call(hass, "switch", "turn_on", LED)
    await call(hass, "switch", "turn_on", MOTOR)
    await call(hass, "switch", "turn_off", MOTOR)
    assert (state(hass, MOTOR), state(hass, HEAT), state(hass, LED)) == (STATE_OFF, "2", STATE_ON)
    assert state(hass, "sensor.theragun_pro_plus_state") == "active"

    await call(hass, "button", "press", "button.theragun_pro_plus_stop")
    assert gun.controls()[-1] == "ffff00000000000000"
    assert (state(hass, HEAT), state(hass, LED)) == ("0", STATE_OFF)
    assert state(hass, "sensor.theragun_pro_plus_state") == "standby"


async def test_heat_level_and_attachment_changes(hass, integration, gun):
    await call(hass, "number", "set_value", HEAT, value=3)
    assert gun.controls() == ["070100000003000000"]
    assert state(hass, HEAT) == "3"

    gun.fit(0x4)
    gun.push(bytes(gun.status))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert state(hass, HEAT) == STATE_UNAVAILABLE
    assert state(hass, COLD) == "0"
    assert state(hass, MOTOR) == STATE_UNAVAILABLE


async def test_rejected_control_raises(hass, integration, gun):
    gun.control_result = 0x00
    with pytest.raises(HomeAssistantError, match="rejected the start command"):
        await call(hass, "switch", "turn_on", MOTOR)
    assert state(hass, MOTOR) == STATE_OFF


async def test_running_readings_are_throttled(hass, freezer, integration, gun):
    gun.push(RUNNING)
    await hass.async_block_till_done(wait_background_tasks=True)
    for force in (25, 30):
        payload = bytearray(RUNNING)
        payload[4] = force
        gun.push(bytes(payload))
        await hass.async_block_till_done(wait_background_tasks=True)
    assert state(hass, FORCE) == "19"

    await tick(hass, freezer, 1)
    assert state(hass, FORCE) == "30"


async def test_reconnects_after_drop_without_new_advertisement(
    hass, freezer, integration, gun, ble
):
    await tick(hass, freezer, 61)
    gun.drop()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert state(hass, CONNECTED) == STATE_OFF
    assert state(hass, "sensor.theragun_pro_plus_battery") == STATE_UNAVAILABLE

    await tick(hass, freezer, 2)
    assert ble.connect.await_count == 2
    assert state(hass, CONNECTED) == STATE_ON


async def test_flaky_link_backs_off(hass, freezer, integration, gun, ble):
    gun.drop()
    ble.connect.side_effect = BleakError("out of range")
    await tick(hass, freezer, 5)
    assert ble.connect.await_count == 2

    ble.advertise()
    await tick(hass, freezer, 5)
    assert ble.connect.await_count == 2
    await tick(hass, freezer, 5)
    assert ble.connect.await_count == 3


async def test_waits_for_advertisement_after_gun_switches_off(hass, freezer, integration, gun, ble):
    gun.drop()
    ble.present = False
    await tick(hass, freezer, 300)
    assert ble.connect.await_count == 1

    ble.present = True
    ble.advertise()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ble.connect.await_count == 2
    assert state(hass, CONNECTED) == STATE_ON


async def test_auto_connect_off_releases_gun(hass, freezer, integration, gun, ble):
    await call(hass, "switch", "turn_off", AUTO_CONNECT)
    ble.advertise()
    await hass.async_block_till_done(wait_background_tasks=True)

    gun.disconnect.assert_awaited_once()
    assert ble.connect.await_count == 1
    assert state(hass, CONNECTED) == STATE_OFF
    assert integration.options[OPTION_AUTO_CONNECT] is False
    await tick(hass, freezer, 600)
    assert ble.connect.await_count == 1

    await call(hass, "switch", "turn_on", AUTO_CONNECT)
    assert ble.connect.await_count == 2
    assert state(hass, CONNECTED) == STATE_ON


async def test_idle_gun_is_released_until_it_switches_off(hass, freezer, integration, gun, ble):
    # Activity restarts the idle countdown.
    await tick(hass, freezer, 170)
    gun.push(RUNNING)
    await tick(hass, freezer, 170)
    await call(hass, "button", "press", "button.theragun_pro_plus_stop")
    assert state(hass, CONNECTED) == STATE_ON

    await tick(hass, freezer, 180)
    gun.disconnect.assert_awaited_once()
    assert state(hass, CONNECTED) == STATE_OFF

    # The gun keeps advertising until it switches itself off.
    ble.advertise()
    await tick(hass, freezer, 600)
    assert ble.connect.await_count == 1

    ble.switch_off()
    ble.present = True
    ble.advertise()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ble.connect.await_count == 2
    assert state(hass, CONNECTED) == STATE_ON
