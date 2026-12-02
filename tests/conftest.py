"""Run the integration in Home Assistant against a simulated Theragun PRO Plus."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.therabody_theragun.const import CONF_ADDRESS, CONF_NAME, DOMAIN
from custom_components.therabody_theragun.protocol import (
    MODEL_SERVICE_DATA_UUID,
    NOTIFY_UUID,
    SERVICE_UUID,
    WRITE_UUID,
)

ADDRESS = "12:34:56:78:9A:BC"
NAME = "Theragun PRO Plus"
DEVICE = "custom_components.therabody_theragun.device"

# Notifications captured from a PRO Plus with the heat attachment fitted, minus the header.
IDLE = bytes.fromhex(
    "bb 3a 10 1d 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 5d 00 00 00 00 00 10 a0 80 f0 20 70 00 00"
)[4:]
RUNNING = bytes.fromhex(
    "bb 1e 10 1d 01 06 ec 00 13 00 00 00 00 06 d6 00 00 00 00 5b 00 00 00 00 00 11 a0 80 f0 21 72 00 00"
)[4:]
VERSION = bytes.fromhex(
    "bb 0d 20 1c 00 00 00 00 01 29 01 00 00 68 00 12 01 00 00 29 0a 00 1f 09 00 64 02 00 00 06 00 64"
)[4:]


def reply(command: int, payload: bytes) -> bytes:
    body = bytes([command, len(payload)]) + payload
    return bytes([0xBB, sum(body) & 0xFF]) + body


@pytest.fixture(autouse=True)
def enable_custom(enable_custom_integrations):
    """Allow Home Assistant to load this custom component."""


@pytest.fixture(autouse=True)
def skip_bluetooth_setup():
    """Tests replace the Bluetooth stack, so do not start the real one."""
    with patch("homeassistant.setup.async_process_deps_reqs", return_value=True):
        yield


def service_info(address: str = ADDRESS, name: str = NAME) -> BluetoothServiceInfoBleak:
    return BluetoothServiceInfoBleak(
        name=name,
        address=address,
        rssi=-50,
        manufacturer_data={0x3412: bytes.fromhex("56789abc")},
        service_data={MODEL_SERVICE_DATA_UUID: b"TB-TG-PRO6"} if name == NAME else {},
        service_uuids=[SERVICE_UUID],
        source="local",
        device=SimpleNamespace(address=address, name=name),
        advertisement=None,
        connectable=True,
        time=0,
        tx_power=None,
    )


SPEEDS = (0, 1750, 1900, 2100, 2200, 2400)
THERAPIES = (0x1, 0x2, 0x4, 0x6, 0x7)


def heart_rate_report(bpm: int, signal: int, hrv: int = 0) -> bytes:
    """A heart-rate report like the gun's, with a flat pulse waveform."""
    payload = bytearray(88)
    payload[65], payload[76], payload[77] = bpm, signal, hrv
    return bytes(payload)


class FakeGun:
    """A client that answers like a PRO Plus."""

    def __init__(self) -> None:
        self.is_connected = True
        self.disconnected_callback = None
        self.notify = None
        self.writes: list[bytes] = []
        self.status = bytearray(IDLE)
        self.control_result = 0x01
        self.paused_level = 0
        self.lockable = True
        self.heart_rate = heart_rate_report(55, 77)
        self.write_gatt_char = AsyncMock(side_effect=self.write)
        self.start_notify = AsyncMock(side_effect=self.subscribe)
        self.disconnect = AsyncMock(side_effect=self.close)

    async def subscribe(self, uuid, callback):
        assert uuid == NOTIFY_UUID
        self.notify = callback

    async def write(self, uuid, data, response):
        assert uuid == WRITE_UUID
        assert response is False
        data = bytes(data)
        self.writes.append(data)
        command, payload = data[2], data[4:]
        if command == 0x02:
            self.apply(payload)
            answer = [reply(0x02, bytes([self.control_result])), reply(0x10, bytes(self.status))]
        elif command == 0x10:
            answer = [reply(0x10, bytes(self.status))]
        elif command == 0x20:
            answer = [reply(0x20, VERSION)]
        elif command == 0x48:
            answer = self.heart_rate_updates(payload[0])
        elif command == 0x56:
            # No reply, as with the PRO Plus; only the status shows the lock.
            if self.lockable:
                self.status[0] = 5 if payload[0] else 0
            answer = []
        else:
            answer = [reply(command, b"\x01")]
        for frame in answer:
            asyncio.get_running_loop().call_soon(self.send, frame)

    def heart_rate_updates(self, on: int) -> list[bytes]:
        """Seen live: refused while the sensor is off, else the first report answers."""
        if not self.status[7]:
            return [reply(0x48, b"\x00")]
        self.status[7] = 2 if on else 1
        first = reply(0x48, self.heart_rate) if on else reply(0x48, b"\x01")
        return [first, reply(0x10, bytes(self.status))]

    def apply(self, control: bytes) -> None:
        """Change the status the way the real gun did in live tests."""
        if self.control_result != 0x01:
            return
        kind, mode, value = control[0], control[1], int.from_bytes(control[4:6])
        if kind == 0xFF and mode == 0xFE:
            self.paused_level = self.level(0x1)
            self.set_motor(0)
            self.status[0] = 2
            return
        if kind == 0xFF and mode == 0xFD:
            self.set_motor(self.paused_level)
            self.status[0] = 1
            return
        if kind == 0xFF:
            for index in range(21, len(self.status)):
                if self.status[index] >> 4 in THERAPIES:
                    self.status[index] &= 0xF0
            self.status[9:11] = bytes(2)
        elif kind == 0xA:
            self.status[7] = int(value > 0)
            self.set_level(0xA, value)
        elif kind == 0x1 and mode == 0:
            # An exact speed shows as the nearest level.
            self.set_motor(min(range(1, 6), key=lambda level: abs(SPEEDS[level] - value)))
            self.status[9:11] = value.to_bytes(2)
        elif kind == 0x1:
            self.set_motor(value)
        else:
            self.set_level(kind, value)
        active = any(byte & 0x0F for byte in self.status[21:] if byte >> 4 in THERAPIES)
        self.status[0] = int(active)

    def set_motor(self, level: int) -> None:
        self.set_level(0x1, level)
        self.status[9:11] = SPEEDS[level].to_bytes(2)

    def level(self, kind: int) -> int:
        return next(b & 0x0F for b in self.status[21:] if b >> 4 == kind)

    def set_level(self, kind: int, level: int) -> None:
        for index in range(21, len(self.status)):
            if self.status[index] >> 4 == kind:
                self.status[index] = kind << 4 | level

    def fit(self, kind: int | None) -> None:
        """Swap the smart attachment: replace the heat level byte."""
        self.status[26] = 0 if kind is None else kind << 4

    def send(self, data: bytes):
        self.notify(None, bytearray(data))

    def push(self, payload: bytes):
        self.status = bytearray(payload)
        self.send(reply(0x10, payload))

    def controls(self) -> list[str]:
        return [write[4:].hex() for write in self.writes if write[2] == 0x02]

    async def close(self):
        self.drop()

    def drop(self):
        if self.is_connected:
            self.is_connected = False
            self.disconnected_callback(self)


@pytest.fixture
def gun(monkeypatch):
    monkeypatch.setattr(f"{DEVICE}.LOCK_SETTLE", {True: 0, False: 0})
    return FakeGun()


@pytest.fixture
def ble(monkeypatch, gun):
    """Route the integration's Bluetooth calls to the fake gun."""
    advertisement_callbacks = []
    unavailable_callbacks = []

    def register(hass, callback, matcher, mode):
        advertisement_callbacks.append(callback)
        return lambda: advertisement_callbacks.remove(callback)

    def track_unavailable(hass, callback, address, connectable):
        unavailable_callbacks.append(callback)
        return lambda: unavailable_callbacks.remove(callback)

    async def connect(client_class, device, name, disconnected_callback, **kwargs):
        gun.is_connected = True
        gun.disconnected_callback = disconnected_callback
        return gun

    connector = AsyncMock(side_effect=connect)
    ble = SimpleNamespace(connect=connector, present=True)
    monkeypatch.setattr(f"{DEVICE}.async_register_callback", register)
    monkeypatch.setattr(f"{DEVICE}.async_track_unavailable", track_unavailable)
    monkeypatch.setattr(f"{DEVICE}.async_ble_device_from_address", lambda *a, **k: object())
    monkeypatch.setattr(f"{DEVICE}.async_address_present", lambda *a, **k: ble.present)
    monkeypatch.setattr(f"{DEVICE}.establish_connection", connector)

    def advertise():
        """Deliver an advertisement Home Assistant reports as new or changed."""
        for callback in tuple(advertisement_callbacks):
            callback(service_info(), None)

    ble.advertise = advertise

    def switch_off():
        """Report that the gun stopped advertising."""
        ble.present = False
        for callback in tuple(unavailable_callbacks):
            callback(service_info())

    ble.switch_off = switch_off
    return ble


@pytest.fixture
def entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=NAME,
        unique_id=ADDRESS,
        data={CONF_ADDRESS: ADDRESS, CONF_NAME: NAME},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def integration(hass, entry, ble):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    yield entry
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
