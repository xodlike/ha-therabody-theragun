"""Query a Theragun PRO Plus over BLE with read-only commands and decode replies.

Usage: query.py [--auto] [--records N] [--listen SECONDS] [--name NAME]
Only sends status, version, locale and profile-count queries. With --auto it
also enables status auto-reporting (0x55 01), as the Therabody app does on
every connect. With --records it reads the newest N usage records.
"""

import argparse
import asyncio
import datetime as dt
import sys

from bleak import BleakClient, BleakScanner

NOTIFY_CHAR = "0000ffe1-0000-1000-8000-00805f9b34fb"
WRITE_CHAR = "0000ffe2-0000-1000-8000-00805f9b34fb"
BATTERY_CHAR = "00002a19-0000-1000-8000-00805f9b34fb"

CMD_STATUS = 0x10
CMD_VERSION = 0x20
CMD_LOCALE = 0x4E
CMD_PROFILE_COUNT = 0x50
CMD_STATUS_AUTO = 0x55
CMD_RECORDS = 0x41
RECORDS_READ = 0x01  # 0xFF deletes records: never send it.
RECORD_TYPE_USAGE = 0x01
CMD_HEART_RATE = 0x48
CMD_LOCK = 0x56
QUERIES = (CMD_STATUS, CMD_VERSION, CMD_LOCALE, CMD_PROFILE_COUNT)

RUNNING = {0: "standby", 1: "running", 2: "paused", 4: "preset_running", 5: "locked"}
ERRORS = (
    "battery_overheat",
    "motor_overheat",
    "hr_module",
    "led_overheat",
    "cold_overheat",
    "vibrate_overheat",
    "heat_overheat",
)
LEVEL_KINDS = {
    1: "motor",
    2: "led",
    4: "cold",
    6: "vibrate",
    7: "heat",
    8: "haptic1",
    9: "buzzer",
    10: "hr_sensor",
    15: "haptic2",
}


def frame(cmd: int, payload: bytes = b"") -> bytes:
    body = bytes([cmd, len(payload)]) + payload
    return bytes([0xAA, sum(body) & 0xFF]) + body


def ts() -> str:
    return dt.datetime.now().strftime("%H:%M:%S.%f")[:-3]


def u16(buf: bytes, i: int) -> int:
    return buf[i] << 8 | buf[i + 1]


def decode(buf: bytes) -> str:
    if len(buf) < 4 or buf[0] != 0xBB:
        return "unframed"
    cmd, length = buf[2], buf[3]
    ok = (sum(buf[2:]) & 0xFF) == buf[1]
    head = f"cmd=0x{cmd:02x} len={length} checksum={'ok' if ok else 'BAD'}"
    if cmd == CMD_STATUS and len(buf) > 19:
        errors = [name for bit, name in enumerate(ERRORS) if buf[12] >> bit & 1]
        fields = {
            "state": RUNNING.get(buf[4], buf[4]),
            "actual_rpm": u16(buf, 5),
            "force": u16(buf, 7),
            "run_time": u16(buf, 9),
            "hr_sensor": buf[11],
            "errors": errors,
            "speed": u16(buf, 13),
            "battery": buf[19] & 0x7F,
            "charging": bool(buf[19] & 0x80),
        }
        if len(buf) > 22:
            fields.update(buzzer=buf[20], haptic1=buf[21], haptic2=buf[22])
        if len(buf) > 24:
            fields.update(breathing=buf[23], breaths_left=buf[24])
        for b in buf[25:]:
            if b >> 4 == 0:
                continue
            fields[LEVEL_KINDS.get(b >> 4, f"kind{b >> 4}") + "_level"] = b & 0x0F
        return f"{head} STATUS {fields}"
    if cmd == CMD_VERSION and len(buf) > 13:
        info = f"product={buf[9]} mcu={buf[10]} code8={buf[8]} fw={u16(buf, 12)}"
        if len(buf) > 22:
            info += f" attachment={buf[20]} attachment_fw={u16(buf, 21)}"
        return f"{head} VERSION {info}"
    if cmd == CMD_RECORDS and len(buf) > 26:
        when = dt.datetime.fromtimestamp(int.from_bytes(buf[8:12], "big"), dt.UTC)
        record = {
            "index": u16(buf, 6),
            "time_utc": when.isoformat(),
            "session_id": "".join(str(b) for b in buf[16:20]),
            "length_s": u16(buf, 20),
            "effective_s": u16(buf, 22),
            "most_used_speed": u16(buf, 24),
            "avg_force": buf[26],
        }
        if len(buf) > 28:
            record.update(min_hr=buf[27], max_hr=buf[28])
        for b in buf[29:]:
            if b >> 4 == 0:
                continue
            record[LEVEL_KINDS.get(b >> 4, f"kind{b >> 4}") + "_level"] = b & 0x0F
        return f"{head} RECORD {record}"
    if cmd == CMD_HEART_RATE and len(buf) > 81:
        heart = {
            "bpm": buf[69],
            "max": buf[71],
            "min": buf[72],
            "signal": buf[80],
            "rmssd": buf[81],
        }
        return f"{head} HEART {heart}"
    return head


async def main(listen: float, name: str, auto: bool, records: int) -> None:
    device = await BleakScanner.find_device_by_name(name, timeout=30)
    if device is None:
        sys.exit("Device not found")
    print(f"Connecting to {device.address} ({device.name})")
    async with BleakClient(device, timeout=30) as client:

        def on_notify(_sender, data: bytearray) -> None:
            raw = bytes(data)
            print(f"{ts()} <- {raw.hex(' ')}\n             {decode(raw)}", flush=True)

        def on_battery(_sender, data: bytearray) -> None:
            print(f"{ts()} battery char: {bytes(data).hex(' ')}", flush=True)

        await client.start_notify(NOTIFY_CHAR, on_notify)
        await client.start_notify(BATTERY_CHAR, on_battery)
        for cmd in QUERIES:
            out = frame(cmd)
            print(f"{ts()} -> {out.hex(' ')}")
            await client.write_gatt_char(WRITE_CHAR, out, response=False)
            await asyncio.sleep(1.0)
        print(f"{ts()} battery read: {(await client.read_gatt_char(BATTERY_CHAR)).hex()}")
        for index in range(records):
            payload = bytes([RECORDS_READ, RECORD_TYPE_USAGE, index >> 8, index & 0xFF, 0])
            out = frame(CMD_RECORDS, payload)
            print(f"{ts()} -> {out.hex(' ')}  (read record {index})")
            await client.write_gatt_char(WRITE_CHAR, out, response=False)
            await asyncio.sleep(0.5)
        if auto:
            out = frame(CMD_STATUS_AUTO, b"\x01")
            print(f"{ts()} -> {out.hex(' ')}  (enable auto status)")
            await client.write_gatt_char(WRITE_CHAR, out, response=False)
        print(f"{ts()} listening {listen:.0f}s", flush=True)
        await asyncio.sleep(listen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--auto", action="store_true", help="enable status auto-reporting")
    parser.add_argument("--listen", type=float, default=5)
    parser.add_argument("--name", default="Theragun PRO Plus")
    parser.add_argument("--records", type=int, default=0, help="read N usage records")
    args = parser.parse_args()
    asyncio.run(main(args.listen, args.name, args.auto, args.records))
