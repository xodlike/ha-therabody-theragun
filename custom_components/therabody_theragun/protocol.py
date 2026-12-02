"""Encode and decode the Bluetooth protocol of the Theragun PRO Plus.

The gun exposes a UART-style service: commands are written without response to
FFE2, and replies and status reports arrive as notifications on FFE1. No
pairing or handshake is needed. Frames look like this:

    AA <sum> <command> <length> <payload>   to the gun
    BB <sum> <command> <length> <payload>   from the gun

<sum> is the low byte of the sum of every byte after it. Multi-byte values are
big-endian.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import IntEnum


def _uuid16(value: int) -> str:
    return f"0000{value:04x}-0000-1000-8000-00805f9b34fb"


SERVICE_UUID = _uuid16(0xFFE0)
NOTIFY_UUID = _uuid16(0xFFE1)
WRITE_UUID = _uuid16(0xFFE2)
MODEL_SERVICE_DATA_UUID = _uuid16(0x2BEA)

SUPPORTED_MODEL_CODES = frozenset({b"TB-TG-PRO6"})

COMMAND_HEAD = 0xAA
REPLY_HEAD = 0xBB


class Command(IntEnum):
    CONTROL = 0x02
    STATUS = 0x10
    VERSION = 0x20
    SET_CLOCK = 0x42
    HEART_RATE = 0x48
    AUTO_STATUS = 0x55
    LOCK = 0x56


class Kind(IntEnum):
    """What a control command or status level byte refers to."""

    MOTOR = 0x1
    LED = 0x2
    COLD = 0x4
    VIBRATION = 0x6
    HEAT = 0x7
    HEART_RATE = 0xA


class RunAction(IntEnum):
    RESUME = 0xFD
    PAUSE = 0xFE
    STOP = 0xFF


RUN_CONTROL = 0xFF
SPEED_MODE = 0x00
LEVEL_MODE = 0x01

STATES = {0: "standby", 1: "active", 2: "paused", 4: "routine", 5: "locked"}
ERRORS = (
    "battery_overheat",
    "motor_overheat",
    "heart_rate_sensor",
    "led_overheat",
    "cold_overheat",
    "vibration_overheat",
    "heat_overheat",
)
ATTACHMENTS = {Kind.COLD: "cold", Kind.VIBRATION: "vibration", Kind.HEAT: "heat"}
SPEED_MIN = 1750
SPEED_MAX = 2400
SPEED_STEP = 50
ATTACHMENT_LEVELS = 3

STATUS_MIN_LENGTH = 16
STATUS_LEVELS_OFFSET = 21
VERSION_MIN_LENGTH = 10
HEART_RATE_MIN_LENGTH = 78


@dataclass(frozen=True, slots=True)
class Model:
    """A gun on this protocol, and what the Therabody app offers for it."""

    # The Bluetooth name the gun advertises, which is also the app's model ID.
    name: str
    speed_levels: int = 5
    attachments: bool = False
    led: bool = False
    heart_rate: bool = False
    lock: bool = False
    tested: bool = False

    @property
    def title(self) -> str:
        return self.name if self.name.startswith("Theragun") else f"Theragun {self.name}"


# Only the PRO Plus is tested. Speed level counts of the others are from their
# product specifications; the features are the ones the Therabody app shows.
MODELS = (
    Model("Theragun PRO Plus", attachments=True, led=True, heart_rate=True, tested=True),
    Model("Theragun Prime Plus 6", attachments=True, lock=True),
    Model("Theragun G6 Prime", lock=True),
    Model("Theragun SENSE", heart_rate=True),
    Model("Theragun SENSE2", heart_rate=True, lock=True),
    Model("Mini (3rd Gen)", speed_levels=3, lock=True),
    Model("Mini Plus", speed_levels=3, attachments=True, lock=True),
)
PRO_PLUS = MODELS[0]


def find_model(name: str | None) -> Model | None:
    """The model a gun advertising this name is, matched as the app does: ignoring case."""
    if not name:
        return None
    key = name.strip().casefold()
    return next((model for model in MODELS if model.name.casefold() == key), None)


class ProtocolError(ValueError):
    """Raised when a payload does not match the expected layout."""


def encode_frame(command: int, payload: bytes = b"") -> bytes:
    body = bytes([command, len(payload)]) + payload
    return bytes([COMMAND_HEAD, sum(body) & 0xFF]) + body


@dataclass(frozen=True, slots=True)
class Frame:
    command: int
    payload: bytes


class FrameReader:
    """Reassemble reply frames split across, or packed into, notifications."""

    MAX_BUFFER = 1024

    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[Frame]:
        buffer = self._buffer
        buffer += data
        frames: list[Frame] = []
        while buffer:
            start = buffer.find(REPLY_HEAD)
            if start < 0:
                buffer.clear()
                break
            del buffer[:start]
            if len(buffer) < 4:
                break
            end = 4 + buffer[3]
            if len(buffer) < end:
                break
            if sum(buffer[2:end]) & 0xFF != buffer[1]:
                # Not a frame start after all: look for the next one.
                del buffer[:1]
                continue
            frames.append(Frame(buffer[2], bytes(buffer[4:end])))
            del buffer[:end]
        if len(buffer) > self.MAX_BUFFER:
            buffer.clear()
        return frames


@dataclass(frozen=True, slots=True)
class Status:
    """A decoded status report."""

    state: str | None
    motor_speed: int
    force: int
    target_speed: int
    battery: int
    charging: bool
    errors: tuple[str, ...]
    heart_rate_sensor: int = 0
    levels: Mapping[int, int] = field(default_factory=dict)

    @property
    def speed_level(self) -> int:
        return self.levels.get(Kind.MOTOR, 0)

    @property
    def led_on(self) -> bool:
        return self.levels.get(Kind.LED, 0) > 0

    @property
    def attachment(self) -> Kind | None:
        """The smart attachment fitted, if any; plain attachments report none."""
        return next((kind for kind in ATTACHMENTS if kind in self.levels), None)

    @property
    def motor_allowed(self) -> bool:
        # The Therabody app never runs the motor with the cold or vibration attachment.
        return self.attachment not in (Kind.COLD, Kind.VIBRATION)

    @property
    def heart_rate_on(self) -> bool:
        return self.heart_rate_sensor != 0

    def without_readings(self) -> Status:
        """The status without the values that change continuously while running."""
        return replace(self, motor_speed=0, force=0)


@dataclass(frozen=True, slots=True)
class HeartRate:
    """A heart-rate report. The gun sends 0 until it has a reading."""

    bpm: int | None
    hrv: int | None
    signal: int


def decode_status(payload: bytes) -> Status:
    if len(payload) < STATUS_MIN_LENGTH:
        raise ProtocolError(f"Status is {len(payload)} bytes, expected {STATUS_MIN_LENGTH}+")
    levels = {byte >> 4: byte & 0x0F for byte in payload[STATUS_LEVELS_OFFSET:] if byte >> 4}
    return Status(
        state=STATES.get(payload[0]),
        motor_speed=int.from_bytes(payload[1:3]),
        force=int.from_bytes(payload[3:5]),
        target_speed=int.from_bytes(payload[9:11]),
        battery=payload[15] & 0x7F,
        charging=bool(payload[15] & 0x80),
        errors=tuple(name for bit, name in enumerate(ERRORS) if payload[8] >> bit & 1),
        heart_rate_sensor=payload[7],
        levels=levels,
    )


def decode_heart_rate(payload: bytes) -> HeartRate:
    """Decode a heart-rate report: 65 raw pulse samples, then the readings."""
    if len(payload) < HEART_RATE_MIN_LENGTH:
        raise ProtocolError(
            f"Heart rate is {len(payload)} bytes, expected {HEART_RATE_MIN_LENGTH}+"
        )
    return HeartRate(bpm=payload[65] or None, hrv=payload[77] or None, signal=payload[76])


def decode_firmware_version(payload: bytes) -> str:
    if len(payload) < VERSION_MIN_LENGTH:
        raise ProtocolError(f"Version is {len(payload)} bytes, expected {VERSION_MIN_LENGTH}+")
    return format_version(int.from_bytes(payload[8:10]))


def format_version(value: int) -> str:
    """Format a version number the way the Therabody app does, so 104 is 1.0.4."""
    digits = str(value)
    if len(digits) == 4:
        return f"{digits[0]}.{digits[1]}.{digits[2:]}"
    if len(digits) == 5:
        return f"{digits[0]}.{digits[1:3]}.{digits[3:]}"
    if len(digits) == 6:
        return f"{digits[:2]}.{digits[2:4]}.{digits[4:]}"
    return ".".join(digits.ljust(3, "0")[:3])


def _control(kind: int, mode: int, value: int = 0) -> bytes:
    return bytes([kind, mode, 0, 0, value >> 8 & 0xFF, value & 0xFF, 0, 0, 0])


def speed_level_control(level: int, levels: int = PRO_PLUS.speed_levels) -> bytes:
    """Run the motor at a speed level, starting it if needed."""
    if not 1 <= level <= levels:
        raise ValueError(f"Speed level must be 1–{levels}")
    return _control(Kind.MOTOR, LEVEL_MODE, level)


def speed_control(rpm: int) -> bytes:
    """Run the motor at an exact speed, starting it if needed."""
    if not SPEED_MIN <= rpm <= SPEED_MAX:
        raise ValueError(f"Speed must be {SPEED_MIN}–{SPEED_MAX} rpm")
    return _control(Kind.MOTOR, SPEED_MODE, rpm)


def motor_off_control() -> bytes:
    """Stop the motor and leave heat, cold, vibration and the LED running."""
    return _control(Kind.MOTOR, LEVEL_MODE, 0)


def led_control(on: bool) -> bytes:
    return _control(Kind.LED, LEVEL_MODE, int(on))


def heart_rate_sensor_control(on: bool) -> bytes:
    """Switch the heart-rate sensor on; reports also need Command.HEART_RATE."""
    return _control(Kind.HEART_RATE, SPEED_MODE, int(on))


def attachment_level_control(kind: Kind, level: int) -> bytes:
    if kind not in ATTACHMENTS:
        raise ValueError(f"{kind!r} is not a smart attachment")
    if not 0 <= level <= ATTACHMENT_LEVELS:
        raise ValueError(f"Attachment level must be 0–{ATTACHMENT_LEVELS}")
    return _control(kind, LEVEL_MODE, level)


def run_control(action: RunAction) -> bytes:
    """Pause, resume or stop everything: motor, attachment and LED."""
    return bytes([RUN_CONTROL, action]) + bytes(7)


def control_succeeded(payload: bytes) -> bool:
    return payload[:1] == b"\x01"


def is_supported_advertisement(name: str | None, service_data: Mapping[str, bytes]) -> bool:
    return (
        find_model(name) is not None
        or service_data.get(MODEL_SERVICE_DATA_UUID) in SUPPORTED_MODEL_CODES
    )
