"""Send Theragun PRO Plus control commands over BLE and log the status stream.

Usage: control.py STEP...
Steps: rpm=N  level=N  heat=N  led=0|1  hr=0|1  hrupdates=0|1  lock=0|1  haptic=smart|off
       pause  resume  stop  status  sleep=SECONDS  raw=HEX
Example: control.py rpm=1750 sleep=4 level=3 sleep=4 stop
Sends stop before disconnecting whenever a motor step was sent, and unlocks
the gun whenever a lock step was sent.
"""

import asyncio
import sys

from bleak import BleakClient, BleakScanner
from query import (
    CMD_HEART_RATE,
    CMD_LOCK,
    CMD_STATUS,
    CMD_STATUS_AUTO,
    NOTIFY_CHAR,
    WRITE_CHAR,
    decode,
    frame,
    ts,
)

CMD_CONTROL = 0x02
KIND_MOTOR = 0x01
KIND_LED = 0x02
KIND_HEAT = 0x07
KIND_HAPTIC = 0x08
KIND_HEART_RATE = 0x0A
HAPTIC_BOTH_GROUPS = 0x03
HAPTIC_SMART_SENSE = 0x66
KIND_RUN = 0xFF
RUN_RESUME, RUN_PAUSE, RUN_STOP = 0xFD, 0xFE, 0xFF


def control(kind: int, mode: int = 0, hi: int = 0, lo: int = 0) -> bytes:
    return frame(CMD_CONTROL, bytes([kind, mode, 0, 0, hi, lo, 0, 0, 0]))


def build(step: str) -> bytes | float:
    key, _, value = step.partition("=")
    if key == "sleep":
        return float(value)
    if key == "rpm":
        rpm = int(value)
        return control(KIND_MOTOR, 0, rpm >> 8, rpm & 0xFF)
    if key == "level":
        return control(KIND_MOTOR, 1, 0, int(value))
    if key == "heat":
        return control(KIND_HEAT, 1, 0, int(value))
    if key == "led":
        return control(KIND_LED, 1, 0, int(value))
    if key == "haptic":
        mode = {"smart": HAPTIC_SMART_SENSE, "off": 0}[value]
        return control(KIND_HAPTIC, HAPTIC_BOTH_GROUPS, 0, mode)
    if key == "hr":
        return control(KIND_HEART_RATE, 0, 0, int(value))
    if key == "hrupdates":
        return frame(CMD_HEART_RATE, bytes([int(value)]))
    if key == "lock":
        return frame(CMD_LOCK, bytes([int(value)]))
    if key in ("pause", "resume", "stop"):
        return control(KIND_RUN, {"pause": RUN_PAUSE, "resume": RUN_RESUME, "stop": RUN_STOP}[key])
    if key == "status":
        return frame(CMD_STATUS)
    if key == "raw":
        return bytes.fromhex(value)
    raise SystemExit(f"Unknown step {step!r}")


async def main(steps: list[str]) -> None:
    plan = [(step, build(step)) for step in steps]
    moves_motor = any(s.split("=")[0] in ("rpm", "level", "resume") for s in steps)
    locks = any(s.split("=")[0] == "lock" for s in steps)
    device = await BleakScanner.find_device_by_name("Theragun PRO Plus", timeout=30)
    if device is None:
        sys.exit("Device not found")
    async with BleakClient(device, timeout=30) as client:
        last = None

        def on_notify(_sender, data: bytearray) -> None:
            nonlocal last
            text = decode(bytes(data))
            if text != last:
                print(f"{ts()} <- {bytes(data).hex(' ')}\n             {text}", flush=True)
                last = text

        async def send(out: bytes, label: str) -> None:
            print(f"{ts()} -> {out.hex(' ')}  ({label})", flush=True)
            await client.write_gatt_char(WRITE_CHAR, out, response=False)

        await client.start_notify(NOTIFY_CHAR, on_notify)
        await send(frame(CMD_STATUS_AUTO, b"\x01"), "enable auto status")
        await asyncio.sleep(1)
        try:
            for step, action in plan:
                if isinstance(action, float):
                    await asyncio.sleep(action)
                else:
                    await send(action, step)
                    await asyncio.sleep(0.3)
        finally:
            if moves_motor:
                await send(control(KIND_RUN, RUN_STOP), "safety stop")
            if locks:
                await send(frame(CMD_LOCK, b"\x00"), "safety unlock")
            await asyncio.sleep(2)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    asyncio.run(main(sys.argv[1:]))
