"""Protocol behavior verified against frames captured from a Theragun PRO Plus."""

import pytest

from custom_components.therabody_theragun.protocol import (
    MODEL_SERVICE_DATA_UUID,
    Command,
    Frame,
    FrameReader,
    HeartRate,
    Kind,
    ProtocolError,
    RunAction,
    attachment_level_control,
    decode_firmware_version,
    decode_heart_rate,
    decode_status,
    encode_frame,
    find_model,
    format_version,
    heart_rate_sensor_control,
    is_supported_advertisement,
    led_control,
    motor_off_control,
    run_control,
    speed_control,
    speed_level_control,
)

from .conftest import IDLE, RUNNING, VERSION, heart_rate_report, reply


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


def test_new_commands_match_what_the_gun_accepted():
    assert encode_frame(Command.CONTROL, speed_control(2000)).hex(" ") == (
        "aa e3 02 09 01 00 00 00 07 d0 00 00 00"
    )
    assert encode_frame(Command.CONTROL, heart_rate_sensor_control(True)).hex(" ") == (
        "aa 16 02 09 0a 00 00 00 00 01 00 00 00"
    )
    assert encode_frame(Command.HEART_RATE, b"\x01").hex(" ") == "aa 4a 48 01 01"
    with pytest.raises(ValueError):
        speed_control(2450)
    with pytest.raises(ValueError):
        speed_level_control(4, levels=3)


def test_decodes_heart_rate_report():
    assert decode_heart_rate(heart_rate_report(55, 77, 31)) == HeartRate(55, 31, 77)
    # Zero means no reading yet.
    assert decode_heart_rate(heart_rate_report(0, 23)) == HeartRate(None, None, 23)
    with pytest.raises(ProtocolError):
        decode_heart_rate(bytes(20))


def test_models_match_advertised_names_ignoring_case():
    assert find_model("Theragun PRO Plus").tested
    mini = find_model("mini plus")
    assert (mini.title, mini.speed_levels, mini.lock, mini.led) == (
        "Theragun Mini Plus",
        3,
        True,
        False,
    )
    assert find_model("Theragun SENSE").heart_rate
    assert find_model("Theragun Relief") is None
    assert is_supported_advertisement("Mini (3rd Gen)", {})
