"""Protocol behavior verified against frames captured from a Theragun PRO Plus."""

import pytest

from custom_components.therabody_theragun.protocol import (
    MODEL_SERVICE_DATA_UUID,
    Command,
    Frame,
    FrameReader,
    Kind,
    ProtocolError,
    RunAction,
    attachment_level_control,
    decode_firmware_version,
    decode_status,
    encode_frame,
    format_version,
    is_supported_advertisement,
    led_control,
    motor_off_control,
    run_control,
    speed_level_control,
)

from .conftest import IDLE, RUNNING, VERSION, reply


def test_encodes_commands_the_gun_accepted():
    assert encode_frame(Command.STATUS).hex(" ") == "aa 10 10 00"
    assert encode_frame(Command.AUTO_STATUS, b"\x01").hex(" ") == "aa 57 55 01 01"
    control = {
        "level 3": speed_level_control(3),
        "motor off": motor_off_control(),
        "heat 2": attachment_level_control(Kind.HEAT, 2),
        "led on": led_control(True),
        "stop": run_control(RunAction.STOP),
    }
    assert {name: encode_frame(Command.CONTROL, p).hex(" ") for name, p in control.items()} == {
        "level 3": "aa 10 02 09 01 01 00 00 00 03 00 00 00",
        "motor off": "aa 0d 02 09 01 01 00 00 00 00 00 00 00",
        "heat 2": "aa 15 02 09 07 01 00 00 00 02 00 00 00",
        "led on": "aa 0f 02 09 02 01 00 00 00 01 00 00 00",
        "stop": "aa 09 02 09 ff ff 00 00 00 00 00 00 00",
    }
    with pytest.raises(ValueError):
        speed_level_control(0)
    with pytest.raises(ValueError):
        attachment_level_control(Kind.MOTOR, 1)


def test_decodes_running_status():
    status = decode_status(RUNNING)
    assert (status.state, status.motor_speed, status.force, status.target_speed) == (
        "active",
        1772,
        19,
        1750,
    )
    assert (status.battery, status.charging, status.errors) == (91, False, ())
    assert (status.speed_level, status.attachment, status.motor_allowed) == (1, Kind.HEAT, True)
    assert status.levels[Kind.HEAT] == 2


def test_decodes_flags_and_attachments():
    payload = bytearray(IDLE)
    payload[8] = 0b0000_0011
    payload[15] = 0x80 | 40
    payload[26] = 0x40
    status = decode_status(bytes(payload))
    assert status.errors == ("battery_overheat", "motor_overheat")
    assert (status.battery, status.charging) == (40, True)
    assert (status.attachment, status.motor_allowed) == (Kind.COLD, False)
    payload[26] = 0
    assert decode_status(bytes(payload)).attachment is None
    with pytest.raises(ProtocolError):
        decode_status(IDLE[:15])


def test_firmware_version():
    assert decode_firmware_version(VERSION) == "1.0.4"
    assert [format_version(v) for v in (1234, 12345, 123456, 12)] == [
        "1.2.34",
        "1.23.45",
        "12.34.56",
        "1.2.0",
    ]


def test_frame_reader_reassembles_and_resyncs():
    reader = FrameReader()
    status = reply(Command.STATUS, IDLE)
    ack = reply(Command.CONTROL, b"\x01")
    assert reader.feed(status[:20]) == []
    assert reader.feed(status[20:] + ack) == [
        Frame(Command.STATUS, IDLE),
        Frame(Command.CONTROL, b"\x01"),
    ]
    # Noise and a frame with a bad checksum are skipped.
    corrupt = bytearray(ack)
    corrupt[1] ^= 0xFF
    assert reader.feed(b"\x00\x12" + bytes(corrupt) + ack) == [Frame(Command.CONTROL, b"\x01")]


def test_supported_advertisement():
    assert is_supported_advertisement("Theragun PRO Plus", {})
    assert is_supported_advertisement(None, {MODEL_SERVICE_DATA_UUID: b"TB-TG-PRO6"})
    assert not is_supported_advertisement("Theragun mini", {})
