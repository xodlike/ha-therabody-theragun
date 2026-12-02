"""Own the Bluetooth connection to one Theragun."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from bleak import BleakClient, BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
    async_address_present,
    async_ble_device_from_address,
    async_register_callback,
    async_track_unavailable,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later

from .const import (
    DOMAIN,
    IDLE_DISCONNECT,
    PUBLISH_INTERVAL,
    RECONNECT_DELAY,
    REQUEST_TIMEOUT,
    RETRY_BACKOFF_MAX,
    RETRY_BACKOFF_MIN,
    STABLE_CONNECTION,
)
from .protocol import (
    ATTACHMENTS,
    HEART_RATE_MIN_LENGTH,
    NOTIFY_UUID,
    PRO_PLUS,
    WRITE_UUID,
    Command,
    FrameReader,
    HeartRate,
    Kind,
    Model,
    ProtocolError,
    RunAction,
    Status,
    attachment_level_control,
    control_succeeded,
    decode_firmware_version,
    decode_heart_rate,
    decode_status,
    encode_frame,
    find_model,
    heart_rate_sensor_control,
    led_control,
    motor_off_control,
    run_control,
    speed_control,
    speed_level_control,
)

_LOGGER = logging.getLogger(__name__)
CONNECTION_ERRORS = (BleakError, TimeoutError, OSError, EOFError, ProtocolError)
# Seconds the Therabody app waits after locking and unlocking before checking the status.
LOCK_SETTLE = {True: 0.5, False: 3.0}


@dataclass(slots=True)
class DeviceState:
    """Latest values reported by the gun."""

    status: Status | None = None
    heart_rate: HeartRate | None = None
    firmware: str | None = None


class TheragunDevice:
    """Connect whenever the gun is switched on, unless auto-connect is off.

    The gun only advertises while it is switched on. Home Assistant reports an
    unchanged advertisement only when the gun first appears, so reconnects are
    retried on a timer while it is still present.

    The gun does not switch itself off while connected, so after a while in
    standby the connection is released and not retried until the gun has
    switched off.
    """

    def __init__(
        self, hass: HomeAssistant, address: str, name: str, *, auto_connect: bool = True
    ) -> None:
        self.hass = hass
        self.address = address
        self.name = name
        self.model: Model = find_model(name) or PRO_PLUS
        self.auto_connect = auto_connect
        self.state = DeviceState()
        self.raw: dict[str, str] = {}
        # The level the motor switch starts at: the last one used.
        self.speed_level = 1
        self._client: BleakClient | None = None
        self._ready = False
        self._stopped = False
        # Set after releasing an idle gun, until it has switched off.
        self._resting = False
        self._connect_task: asyncio.Task | None = None
        self._unsub_bluetooth: Callable[[], None] | None = None
        self._unsub_unavailable: Callable[[], None] | None = None
        self._cancel_retry: Callable[[], None] | None = None
        self._cancel_publish: Callable[[], None] | None = None
        self._cancel_idle: Callable[[], None] | None = None
        self._listeners: set[Callable[[], None]] = set()
        self._backoff = RETRY_BACKOFF_MIN
        self._connected_at = 0.0
        self._last_publish = 0.0
        self._reader = FrameReader()
        self._pending: dict[int, asyncio.Future[bytes]] = {}
        self._command_lock = asyncio.Lock()

    @property
    def connected(self) -> bool:
        return self._ready and self._client is not None and self._client.is_connected

    @property
    def resting(self) -> bool:
        """Whether the gun was released when idle and has not switched off yet."""
        return self._resting

    @property
    def status(self) -> Status | None:
        return self.state.status if self.connected else None

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def _publish(self) -> None:
        self._last_publish = time.monotonic()
        self._async_cancel_publish()
        for listener in tuple(self._listeners):
            try:
                listener()
            except Exception:
                _LOGGER.exception("Error updating a %s entity", DOMAIN)

    @callback
    def _async_publish_later(self, _now: Any) -> None:
        self._cancel_publish = None
        self._publish()

    @callback
    def _async_cancel_publish(self) -> None:
        if self._cancel_publish is not None:
            self._cancel_publish()
            self._cancel_publish = None

    async def async_start(self) -> None:
        """Watch advertisements so the gun is connected as soon as it is switched on."""
        self._unsub_bluetooth = async_register_callback(
            self.hass,
            self._async_on_advertisement,
            BluetoothCallbackMatcher(address=self.address, connectable=True),
            BluetoothScanningMode.PASSIVE,
        )
        self._unsub_unavailable = async_track_unavailable(
            self.hass, self._async_on_unavailable, self.address, connectable=True
        )
        self._async_maybe_connect()

    async def async_stop(self) -> None:
        self._stopped = True
        self._async_cancel_retry()
        for unsub in (self._unsub_bluetooth, self._unsub_unavailable):
            if unsub is not None:
                unsub()
        self._unsub_bluetooth = self._unsub_unavailable = None
        await self._async_disconnect()
        self._async_cancel_publish()

    async def async_set_auto_connect(self, enabled: bool) -> None:
        """Release the gun for the Therabody app, or reconnect to it."""
        self.auto_connect = enabled
        self._resting = False
        self._async_cancel_retry()
        if enabled:
            self._backoff = RETRY_BACKOFF_MIN
            self._async_maybe_connect()
        else:
            await self._async_disconnect()
        self._publish()

    @callback
    def _async_on_advertisement(
        self, service_info: BluetoothServiceInfoBleak, change: BluetoothChange
    ) -> None:
        if self._cancel_retry is None:
            self._async_maybe_connect()

    @callback
    def _async_on_unavailable(self, service_info: BluetoothServiceInfoBleak) -> None:
        """The gun has switched off: connect again when it next advertises."""
        self._resting = False

    @callback
    def _async_maybe_connect(self) -> None:
        if (
            self._stopped
            or self._resting
            or not self.auto_connect
            or self._client is not None
            or (self._connect_task is not None and not self._connect_task.done())
        ):
            return
        self._connect_task = self.hass.async_create_background_task(
            self._async_connect(), f"{DOMAIN} connect {self.address}"
        )

    @callback
    def _async_schedule_retry(self, delay: float) -> None:
        self._async_cancel_retry()
        if not self._stopped and self.auto_connect:
            self._cancel_retry = async_call_later(self.hass, delay, self._async_retry)

    @callback
    def _async_cancel_retry(self) -> None:
        if self._cancel_retry is not None:
            self._cancel_retry()
            self._cancel_retry = None

    @callback
    def _async_retry(self, _now: Any) -> None:
        self._cancel_retry = None
        # Once the gun switches off and goes unavailable, its next advertisement
        # is reported again and triggers the connection instead.
        if async_address_present(self.hass, self.address, connectable=True):
            self._async_maybe_connect()

    async def _async_connect(self) -> None:
        ble_device = async_ble_device_from_address(self.hass, self.address, connectable=True)
        if ble_device is None:
            return
        try:
            client = await establish_connection(
                BleakClientWithServiceCache,
                ble_device,
                self.name,
                disconnected_callback=self._on_disconnected,
                max_attempts=3,
            )
        except CONNECTION_ERRORS as err:
            self._async_retry_after_failure(err)
            return
        if self._stopped or not self.auto_connect:
            await self._safe_disconnect(client)
            return
        self._client = client
        try:
            await self._async_initialize(client)
        except CONNECTION_ERRORS as err:
            if self._client is client:
                self._reset_connection()
            await self._safe_disconnect(client)
            self._async_retry_after_failure(err)
            return
        if self._client is not client:
            # The link dropped during setup and a retry is already scheduled.
            return
        self._ready = True
        self._connected_at = time.monotonic()
        _LOGGER.debug("Connected to %s", self.address)
        self._publish()

    @callback
    def _async_retry_after_failure(self, err: Exception) -> None:
        _LOGGER.debug("Connecting to %s failed: %s", self.address, err)
        self._async_schedule_retry(self._backoff)
        self._backoff = min(self._backoff * 2, RETRY_BACKOFF_MAX)

    async def _async_initialize(self, client: BleakClient) -> None:
        self._reader = FrameReader()
        await client.start_notify(NOTIFY_UUID, self._on_notify)
        # The Therabody app sets the clock on every connect; the gun's usage log
        # is timestamped with it.
        await self._async_request(client, Command.SET_CLOCK, int(time.time()).to_bytes(4))
        self.state.firmware = decode_firmware_version(
            await self._async_request(client, Command.VERSION)
        )
        await self._async_request(client, Command.STATUS)
        # Without this the gun only answers status requests.
        await self._async_request(client, Command.AUTO_STATUS, b"\x01")

    def _on_disconnected(self, client: BleakClient) -> None:
        if client is not self._client:
            return
        _LOGGER.debug("Disconnected from %s", self.address)
        stable = self._ready and time.monotonic() - self._connected_at >= STABLE_CONNECTION
        self._reset_connection()
        self._publish()
        if stable:
            self._backoff = RETRY_BACKOFF_MIN
            self._async_schedule_retry(RECONNECT_DELAY)
        else:
            self._async_schedule_retry(self._backoff)
            self._backoff = min(self._backoff * 2, RETRY_BACKOFF_MAX)

    def _reset_connection(self) -> None:
        self._client = None
        self._ready = False
        self.state.status = None
        self.state.heart_rate = None
        self._async_cancel_idle()
        for future in self._pending.values():
            if not future.done():
                future.set_exception(BleakError("Theragun disconnected"))
        self._pending.clear()

    async def _async_disconnect(self) -> None:
        if self._connect_task is not None and not self._connect_task.done():
            self._connect_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._connect_task
        client = self._client
        if client is not None:
            self._reset_connection()
            await self._safe_disconnect(client)
            self._publish()

    @staticmethod
    async def _safe_disconnect(client: BleakClient) -> None:
        with suppress(*CONNECTION_ERRORS):
            await client.disconnect()

    def _on_notify(self, _characteristic: Any, data: bytearray) -> None:
        for frame in self._reader.feed(bytes(data)):
            self.raw[f"0x{frame.command:02x}"] = frame.payload.hex()
            if frame.command == Command.STATUS:
                try:
                    self._update_status(decode_status(frame.payload))
                except ProtocolError as err:
                    _LOGGER.debug("Ignoring status: %s", err)
            elif (
                frame.command == Command.HEART_RATE and len(frame.payload) >= HEART_RATE_MIN_LENGTH
            ):
                self.state.heart_rate = decode_heart_rate(frame.payload)
                self._publish()
            future = self._pending.get(frame.command)
            if future is not None and not future.done():
                future.set_result(frame.payload)

    @callback
    def _update_status(self, status: Status) -> None:
        previous = self.state.status
        self.state.status = status
        if status.speed_level:
            self.speed_level = status.speed_level
        if not status.heart_rate_on:
            self.state.heart_rate = None
        # The gun reports standby while it measures heart rate.
        if status.state != "standby" or status.heart_rate_on:
            self._async_cancel_idle()
        elif self._cancel_idle is None:
            self._cancel_idle = async_call_later(
                self.hass, IDLE_DISCONNECT, self._async_release_idle
            )
        elapsed = time.monotonic() - self._last_publish
        if (
            previous is None
            or status.without_readings() != previous.without_readings()
            or elapsed >= PUBLISH_INTERVAL
        ):
            self._publish()
        elif self._cancel_publish is None:
            self._cancel_publish = async_call_later(
                self.hass, PUBLISH_INTERVAL - elapsed, self._async_publish_later
            )

    @callback
    def _async_release_idle(self, _now: Any) -> None:
        self._cancel_idle = None
        _LOGGER.debug("Releasing idle %s so it can switch off", self.address)
        self._resting = True
        self._async_cancel_retry()
        self.hass.async_create_background_task(
            self._async_disconnect(), f"{DOMAIN} release {self.address}"
        )

    @callback
    def _async_cancel_idle(self) -> None:
        if self._cancel_idle is not None:
            self._cancel_idle()
            self._cancel_idle = None

    async def _async_request(
        self,
        client: BleakClient,
        command: Command,
        payload: bytes = b"",
        *,
        reply_timeout: float = REQUEST_TIMEOUT,
    ) -> bytes:
        """Send a command and wait for the gun's reply to it."""
        future: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()
        self._pending[command] = future
        try:
            await client.write_gatt_char(WRITE_UUID, encode_frame(command, payload), response=False)
            async with asyncio.timeout(reply_timeout):
                return await future
        finally:
            if self._pending.get(command) is future:
                del self._pending[command]

    async def async_set_speed_level(self, level: int) -> None:
        """Change the running motor's speed, or the speed it next starts at."""
        status = self._require_motor()
        if not status.speed_level:
            self.speed_level = level
            self._publish()
            return
        await self._async_control(
            speed_level_control(level, self.model.speed_levels), f"speed level {level}"
        )

    async def async_set_speed(self, rpm: int) -> None:
        """Change the running motor's speed to an exact value."""
        if not self._require_motor().speed_level:
            raise HomeAssistantError("Start the motor before setting its speed")
        await self._async_control(speed_control(rpm), f"speed {rpm} rpm")

    async def async_start_motor(self) -> None:
        self._require_motor()
        await self._async_control(
            speed_level_control(self.speed_level, self.model.speed_levels), "the start command"
        )

    async def async_stop_motor(self) -> None:
        await self._async_control(motor_off_control(), "the motor stop command")

    async def async_stop_all(self) -> None:
        await self._async_control(run_control(RunAction.STOP), "the stop command")

    async def async_pause(self) -> None:
        await self._async_control(run_control(RunAction.PAUSE), "the pause command")

    async def async_resume(self) -> None:
        await self._async_control(run_control(RunAction.RESUME), "the resume command")

    async def async_set_led(self, on: bool) -> None:
        await self._async_control(led_control(on), f"LED {'on' if on else 'off'}")

    async def async_set_heart_rate_monitor(self, on: bool) -> None:
        """Switch the heart-rate sensor and its reports on or off together."""
        description = f"heart-rate monitor {'on' if on else 'off'}"
        if on:
            await self._async_control(heart_rate_sensor_control(True), description)
            # The gun answers with its first report, or 00 when it refuses.
            reply = await self._async_command(Command.HEART_RATE, b"\x01", description)
            if reply == b"\x00":
                raise HomeAssistantError(f"The Theragun rejected {description}")
        else:
            await self._async_command(Command.HEART_RATE, b"\x00", description)
            await self._async_control(heart_rate_sensor_control(False), description)

    async def async_set_lock(self, locked: bool) -> None:
        """Lock or unlock as the Therabody app does: send, wait, then check the status."""
        action = "lock" if locked else "unlock"
        async with self._command_lock:
            client = self._require_client()
            try:
                # Guns don't reliably answer this command, so its reply is not awaited.
                await client.write_gatt_char(
                    WRITE_UUID, encode_frame(Command.LOCK, bytes([locked])), response=False
                )
                await asyncio.sleep(LOCK_SETTLE[locked])
                status = decode_status(await self._async_request(client, Command.STATUS))
            except (BleakError, TimeoutError, ProtocolError) as err:
                raise HomeAssistantError(
                    f"Could not {action} the Theragun: {err or 'no answer'}"
                ) from err
        if (status.state == "locked") != locked:
            raise HomeAssistantError(f"The Theragun did not {action}")

    async def async_set_attachment_level(self, kind: Kind, level: int) -> None:
        await self._async_control(
            attachment_level_control(kind, level), f"{ATTACHMENTS[kind]} level {level}"
        )

    def _require_client(self) -> BleakClient:
        if not self.connected or self._client is None:
            raise HomeAssistantError("The Theragun is not connected")
        return self._client

    def _require_motor(self) -> Status:
        status = self.status
        if status is None:
            raise HomeAssistantError("The Theragun is not connected")
        if not status.motor_allowed:
            raise HomeAssistantError("The motor does not run with this attachment")
        return status

    async def _async_control(self, payload: bytes, description: str) -> None:
        reply = await self._async_command(Command.CONTROL, payload, description)
        if not control_succeeded(reply):
            raise HomeAssistantError(f"The Theragun rejected {description} ({reply.hex()})")

    async def _async_command(self, command: Command, payload: bytes, description: str) -> bytes:
        async with self._command_lock:
            client = self._require_client()
            try:
                return await self._async_request(client, command, payload)
            except (BleakError, TimeoutError) as err:
                raise HomeAssistantError(
                    f"Could not send {description} to the Theragun: {err or 'no answer'}"
                ) from err
