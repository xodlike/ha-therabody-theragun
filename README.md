<img src="custom_components/therabody_theragun/brand/icon.png" alt="" width="96" align="right">

# Therabody Theragun for Home Assistant

Use a Theragun massage gun from Home Assistant over Bluetooth. See its battery,
charging and what it is doing; start, pause and stop the motor and set its
speed; set the heat, cold or vibration attachment; turn the LED light on or
off; and read your heart rate from the sensor in the handle. There is no
account, cloud or app in between: the gun talks to Home Assistant directly,
through a Bluetooth adapter or an ESPHome Bluetooth proxy.

This is a community project. It is
[not affiliated with Therabody](#not-affiliated-with-therabody).

> [!NOTE]
> **Status: early, and tested on one gun.** It was built and tested with one
> Theragun PRO Plus (firmware 1.0.4) through an ESPHome Bluetooth proxy, on
> Home Assistant 2026.11. Other models are [experimental](#supported-models).
> Please [open an issue](https://github.com/xodlike/ha-therabody-theragun/issues)
> with the integration's diagnostics if yours behaves differently.

## What you need

- Home Assistant 2026.11 or newer.
- Bluetooth that can make connections, within range of where you use the gun:
  a Bluetooth adapter on the Home Assistant machine, or an
  [ESPHome Bluetooth proxy](https://esphome.io/components/bluetooth_proxy.html)
  with `active: true`.
- A Theragun PRO Plus, or one of the [experimental models](#supported-models).
  No pairing, account or key is needed. Close the Therabody app first if it is
  connected to the gun.

<!-- ha-marketplace:exclude-start -->
## Install

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=xodlike&repository=ha-therabody-theragun&category=integration)

This integration is not in the Marketplace catalog yet, so you add it from a
link. Select the badge above, or:

1. Go to **Settings > Marketplace**. The first time, accept the warning.
2. In the upper-right corner, select **Add from link**.
3. Under **GitHub link**, enter `xodlike/ha-therabody-theragun`, then select
   **Add**. If you have not connected GitHub to the Marketplace yet, it asks
   you to now: adding a repository from a link needs a connection. Follow the
   steps it shows to approve it on GitHub.
4. Select **Therabody Theragun** in the list, then **Install**, and confirm
   with **Install**.

No restart is needed for the first install: the setup page opens when the
installation is done. If the gun is off, close it and set the gun up later as
described below.
<!-- ha-marketplace:exclude-end -->

## Set up

1. Switch the gun on with its power button.
2. Home Assistant discovers it as **Theragun PRO Plus**. Go to
   **Settings > Devices & services**, and select **Add** next to it under
   **Discovered**. If it does not show up, select **Add integration**, search
   for **Therabody Theragun**, and pick the gun from the list.
3. Choose an area, then select **Finish**.

[![Open your Home Assistant instance and start setting up Therabody Theragun.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=therabody_theragun)

## What you get

The device is named after the gun, so entity IDs look like
`sensor.theragun_pro_plus_battery`. If you chose an area during setup, they
start with the area instead, like `sensor.living_room_theragun_pro_plus_battery`.

| Entity | What it is |
| --- | --- |
| State | `standby`, `active` (anything running: motor, attachment or LED), `paused`, `routine` or `locked` |
| Battery, Charging | |
| Motor | Starts the motor at the **Speed level**. Turning it off stops only the motor: heat, cold, vibration and the LED keep going |
| Speed level | 1–5 (1750–2400 percussions per minute; 1–3 on the Minis). While the motor runs, it changes the speed. While it is stopped, it sets the speed the **Motor** switch starts at, and does not start the motor |
| Target speed | The exact speed of the running motor, 1750–2400 rpm in steps of 50, for speeds between the levels. Available while the motor runs |
| Motor speed | The measured speed, in rpm |
| Pause, Resume | Pause everything, and carry on where it left off. Each is available when it applies |
| Stop | Turns off everything: motor, attachment and LED |
| Force | How hard the gun is pressed against you, as the gun reports it (no unit) |
| Smart attachment | `heat`, `cold`, `vibration`, or `none` for the plain attachments |
| Heat level, Cold level, Vibration level | 0–3, where 0 is off. Each is available only while that attachment is fitted |
| LED light | The LED light therapy |
| Heart-rate monitor | Measures your heart rate. See [Heart rate](#heart-rate) |
| Heart rate | In beats per minute, while the monitor is on |
| Heart-rate signal | How well the sensor sees your fingertip, 0–100. A reading needs about 70 |
| Heart rate variability | HRV (RMSSD, in ms). Disabled by default |
| Lock | Locks the gun. Only on the experimental models that the Therabody app offers it for. Not on the PRO Plus: there the command doesn't reliably lock the gun, and disrupts its status reports |
| Problem | On when the gun reports a fault. The `errors` attribute lists them, such as `motor_overheat` |
| Connected | Whether Home Assistant holds the gun's connection |
| Auto-connect | Turn off to leave the gun free for the Therabody app |

Each gun only gets the entities its model has: see
[Supported models](#supported-models).

Like the Therabody app, the integration does not run the motor while the cold
or vibration attachment is fitted, so **Motor**, **Speed level** and **Target
speed** are unavailable then.

Changes made with the gun's own buttons show up too, within about a second.

> [!CAUTION]
> **Motor**, **Speed level** and **Resume** start the gun from Home Assistant.
> Make sure automations cannot start it when nobody is holding it: on a hard
> surface, a running massage gun can walk off the edge.

### Heart rate

The PRO Plus has a heart-rate sensor: a small window on the main handle.

1. Turn on **Heart-rate monitor**.
2. Rest a fingertip lightly on the sensor window and keep still. Don't tap it
   or press the gun's buttons.
3. Watch **Heart-rate signal**. It shows 0 while the sensor sees nothing, and
   the gun only works out a heart rate once it reaches about 70. If it stays
   lower, move your fingertip slightly and keep it still again.
4. **Heart rate** shows a value within about 15 seconds of a strong signal.
   The first values can be off and settle over the next 10 to 20 seconds: in
   testing, 120 settled to 75 bpm.
5. Turn the monitor off when you are done. Home Assistant does not let go of
   the gun while it is on.

You don't need the gun's own heart-rate screen, which opens when you
double-tap the sensor. Home Assistant gets the readings without it, and once
the gun stopped sending them after a double-tap. **Heart rate variability**
stayed unknown in testing, so it is disabled by default. Starting the motor
with the gun's button switched the monitor off.

### When the gun is off

While the gun is switched off, it does not use Bluetooth at all, so nothing can
reach it and its entities are unavailable. Home Assistant connects within a
few seconds of it being switched on. Home Assistant can't switch it on.

The gun never switches itself off while something is connected to it. So that
it still does, Home Assistant lets go of it after 3 minutes in standby, and
stays away until the gun has switched itself off, which takes about 12 more
minutes. If you pick the gun up again in that time, Home Assistant only sees it
the next time it is switched on. To have Home Assistant connect again right
away, turn **Auto-connect** off and back on.

### Using the Therabody app

The gun takes one Bluetooth connection at a time. To use the Therabody app,
turn off **Auto-connect** first: Home Assistant disconnects and stays away.
Turn it back on when you are done.

### Automation examples

You can paste these into the automation editor. Replace the entity IDs with
yours.

Remind yourself to charge the gun:

```yaml
alias: Theragun needs charging
triggers:
  - trigger: numeric_state
    entity_id: sensor.theragun_pro_plus_battery
    below: 20
conditions:
  - condition: state
    entity_id: binary_sensor.theragun_pro_plus_charging
    state: "off"
actions:
  - action: notify.notify
    data:
      message: >-
        The Theragun is at {{ states('sensor.theragun_pro_plus_battery') }}%.
        Put it on the charger.
```

Warm up the heat attachment as soon as the gun is switched on:

```yaml
alias: Warm up the Theragun
triggers:
  - trigger: state
    entity_id: binary_sensor.theragun_pro_plus_connected
    to: "on"
conditions:
  - condition: state
    entity_id: sensor.theragun_pro_plus_smart_attachment
    state: heat
actions:
  - action: number.set_value
    target:
      entity_id: number.theragun_pro_plus_heat_level
    data:
      value: 2
```

To track how long you use the gun each day, add a **History stats** helper for
the time **Motor** is on.

## Updates

New versions show up under **Settings > Updates**, next to Home Assistant's own
updates, with their release notes. After installing an update, restart Home
Assistant; a repair under **Settings > System > Repairs** reminds you and can
restart it for you.

## Troubleshooting

- **It is not discovered.** Switch the gun on, close the Therabody app, and
  check that a Bluetooth adapter or proxy that can make connections is in
  range. The gun stops advertising once it switches itself off.
- **Everything is unavailable.** The gun is off, or Home Assistant let go of it
  when it was idle (see [When the gun is off](#when-the-gun-is-off)). Switch it
  on, or turn **Auto-connect** off and on.
- **Something looks wrong.** Go to **Settings > Devices & services > Therabody
  Theragun**, open the three dots menu and select **Enable debug logging**, or
  **Download diagnostics**. The diagnostics include the last raw message of
  each kind from the gun, which helps with support for other firmware.

## Remove

1. Go to **Settings > Devices & services > Therabody Theragun**, open the three
   dots menu of the gun's entry and select **Delete**. Home Assistant then asks
   whether to uninstall the integration too.
2. Or, in **Settings > Marketplace**, open **Therabody Theragun**, open the
   three dots menu and select **Uninstall**. If the gun is still set up, select
   **Delete and uninstall**.

## Supported models

The Therabody app uses the same Bluetooth protocol for seven Theraguns. Only
the PRO Plus has been tried; the others are **experimental**. They are
discovered by the name they advertise, and get the entities the Therabody app
offers for them. The number of speed levels comes from each model's product
specifications.

| Model | Status | Speed levels | Smart attachments | LED | Heart rate | Lock |
| --- | --- | --- | --- | --- | --- | --- |
| Theragun PRO Plus | Tested | 5 | ✓ | ✓ | ✓ | |
| Theragun Prime Plus 6 | Experimental | 5 | ✓ | | | ✓ |
| Theragun G6 Prime | Experimental | 5 | | | | ✓ |
| Theragun SENSE | Experimental | 5 | | | ✓ | |
| Theragun SENSE2 | Experimental | 5 | | | ✓ | ✓ |
| Theragun Mini (3rd Gen) | Experimental | 3 | | | | ✓ |
| Theragun Mini Plus | Experimental | 3 | ✓ | | | ✓ |

If you have one of the experimental models, please
[open an issue](https://github.com/xodlike/ha-therabody-theragun/issues) and say
what works and what doesn't, with the integration's diagnostics attached (see
[Troubleshooting](#troubleshooting)). Older Theraguns, such as the 4th
generation PRO and Elite, use a different protocol and are not supported.

## Limitations

- Only the PRO Plus has been tested. See [Supported models](#supported-models).
- The gun's usage history is not read. It returned no records in testing.
- The cold and vibration attachments, heart rate variability, and the lock
  come from the Therabody app and were not tried on a real gun.

## Not affiliated with Therabody

This is an independent community project. It is not made, endorsed or
supported by Therabody, Inc. Therabody and Theragun are trademarks of
Therabody, Inc., used here only to say which device this integration works
with. Use it at your own risk; see the [license](LICENSE).

The Bluetooth protocol was worked out to make a device the author owns work
with Home Assistant: by watching the gun's Bluetooth messages, and by studying
how the official Android app talks to it. This repository holds only its own
code and the protocol notes below. It contains no code, firmware or files from
Therabody.

## Protocol notes

The protocol comes from the Therabody Android app (`com.g4app` 16.2.0), where
the PRO Plus is called `THERAGUN_F1` and uses the "TheragunF" protocol shared
with the models above. Captured from a PRO Plus with firmware 1.0.4.

The app recognizes each model by its advertised Bluetooth name, ignoring case,
which equals the app's model ID: `Theragun PRO Plus`, `Theragun Prime Plus 6`,
`Theragun G6 Prime`, `Theragun SENSE`, `Theragun SENSE2`, `Mini (3rd Gen)` and
`Mini Plus`.

### Discovery

The gun advertises as `Theragun PRO Plus` while it is on:

| Field | Value |
| --- | --- |
| Service UUID | `0000ffe0-…` |
| Manufacturer data | The gun's Bluetooth address, not a real company ID: for `AA:BB:CC:DD:EE:FF` it is "company" `0xBBAA` with data `cc dd ee ff` |
| Service data `0x2BEA` | `TB-TG-PRO6` in ASCII |

Home Assistant discovers it by its name.

The gun only advertises while it is switched on, and nothing was seen while a
Mac held its connection. It switches itself off about 12 minutes after the
last connection ends, but stayed on for the whole 12 minutes an idle
connection was held. The advertisement stays the same when the gun is running
or heating, so live state needs a connection.

### GATT

| Service | Characteristic | Use |
| --- | --- | --- |
| `0xFFE0` | `0xFFE1` notify | Replies and status reports. Reads fail with ATT error `0x80`. |
| `0xFFE0` | `0xFFE2` write-without-response | Commands |
| `0x180F` Battery | `0x2A19` | Unreliable (reads 0–3). Use the status battery byte instead. |

No pairing, bonding, PIN or application handshake is needed. Subscribe to
`FFE1` and write to `FFE2`.

### Framing

```text
command:  AA <sum> <cmd> <len> <payload…>
reply:    BB <sum> <cmd> <len> <payload…>
```

`<sum>` is the low byte of the sum of every byte after it. Multi-byte values
are big-endian.

### Commands

| Cmd | Name | Payload | Reply |
| --- | --- | --- | --- |
| `0x02` | Control | 9 bytes, see below | `BB 04 02 01 01` on success |
| `0x10` | Read status | none | Status frame |
| `0x20` | Read version | none | Version frame; firmware at offsets 12–13, so `104` is 1.0.4 |
| `0x41` | Usage records | `01 01 <index:u16> 00` | Record, or empty when none |
| `0x42` | Set clock | Unix seconds, 4 bytes | `BB 44 42 01 01`. The app sends it on every connect |
| `0x48` | Heart-rate reports | `01` on, `00` off | When on, heart-rate reports (below) every ~1.3 s; the first one is the reply. `00` when the sensor is off |
| `0x4E` | Read locale | none | `1` = English |
| `0x50` | Read profile count | none | |
| `0x55` | Auto status | `01` on, `00` off | Status pushes every ~300 ms while active, on change when idle |
| `0x56` | Lock | `01` lock, `00` unlock | No reply. The app only offers it on the Prime Plus 6, G6 Prime, SENSE2 and the Minis, and checks for state `5` in the status after it. See below for the PRO Plus |
| `0x57` | Configure | Same as control | Defined in the app, but nothing in the app calls it |

Usage-record operation `0xFF` deletes the gun's history. The tools never send it.

On the PRO Plus, `0x56 01` got no reply in three tries and did not reliably
lock the gun. Once the gun stopped answering altogether and its center button
did nothing, until reconnecting. Once the motor ran as usual while the gun sent
only state changes, with the motor speed at 0, until unlocking.

### Status frame (`0x10`, 29-byte payload)

Offsets count from the `BB` byte.

| Offset | Field |
| --- | --- |
| 4 | State: `0` standby, `1` any therapy active (motor, attachment or LED), `2` paused, `4` routine running, `5` locked |
| 5–6 | Measured motor RPM (the app ignores this) |
| 7–8 | Force applied |
| 9–10 | Run time (stayed `0` in free use) |
| 11 | Heart-rate sensor: `0` off, `1` on, `2` streaming |
| 12 | Error bits: 0 battery, 1 motor, 2 HR module, 3 LED, 4 cold, 5 vibration, 6 heat (bits 1, 3–6 are overheat) |
| 13–14 | Target RPM: levels 1–5 are 1750, 1900, 2100, 2200 and 2400 |
| 19 | Battery % in bits 0–6, charging in bit 7 |
| 20–24 | Buzzer, haptic groups 1–2, breathing phase and count |
| 25+ | Level bytes: high nibble is the kind, low nibble the level |

Level kinds are `1` motor, `2` LED, `4` cold, `6` vibration, `7` heat, `8`
haptic group 1, `9` buzzer, `A` heart-rate sensor and `F` haptic group 2. A
cold, vibration or heat level byte is present only while that smart
attachment is fitted.

### Control (`0x02`)

The payload is `<kind> <mode> 00 00 <hi> <lo> 00 00 <haptic>`:

| Action | Payload |
| --- | --- |
| Run at RPM, 1750–2400 | `01 00 00 00 <rpm:u16> 00 00 00` |
| Run at level 1–5, or `0` to stop the motor only | `01 01 00 00 00 <level> 00 00 00` |
| Heat level, `0` is off | `07 01 00 00 00 <level> 00 00 00` |
| Cold level | `04 01 00 00 00 <level> 00 00 00` |
| Vibration level | `06 01 00 00 00 <level> 00 00 00` |
| LED on/off | `02 01 00 00 00 <0/1> 00 00 00` |
| Heart-rate sensor on/off | `0A 00 00 00 00 <0/1> 00 00 00` |
| Resume / pause / stop everything | `FF FD …`, `FF FE …`, `FF FF …` (rest zero) |

Starting from standby with an RPM or level command starts the motor. An RPM
between levels shows as the nearest level: 2000 as level 2, 2350 as level 4.
Heat works without the motor running. Stop (`FF FF`) also turns off the heat
and the LED, while motor level `0` leaves them on. Everything except speed
level 5 by command and the cold and vibration levels was tried on a real
gun; level 5 was seen from the gun's own buttons.

### Heart rate (`0x48`, 88-byte payload)

The app switches the sensor on with control kind `0A`, then sends `0x48 01`.
The gun reports state `0` (standby) while it measures, with byte 11 of the
status at `2`.

| Offset | Field |
| --- | --- |
| 4–68 | 65 raw samples of the optical pulse signal |
| 69 | Heart rate, bpm. `0` until there is a reading; it then holds the last one |
| 71, 72 | Maximum and minimum heart rate |
| 80 | Signal strength, 0–100: `0` with nothing on the sensor. The gun only works out a heart rate at about 70 or more |
| 81 | HRV as RMSSD, ms. `0` until there is a reading |

The app also starts its "smart sense" haptics first (control
`08 03 00 00 00 66 00 00 00`), which pulse the handle with your heartbeat.
Readings come without them. Once, double-tapping the sensor to open the gun's
own heart-rate screen stopped the reports.

## Development

```sh
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements-test.txt
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest -q
```

GitHub Actions run the same checks, plus hassfest and the HACS action that
the Marketplace catalog requires, on every push.

The `tools/` directory has the scripts used to reverse engineer the gun. They
need [bleak](https://github.com/hbldh/bleak) and run on any computer with
Bluetooth. Turn off **Auto-connect** first if Home Assistant holds the gun.

- `tools/query.py [--auto] [--records N] [--listen S]` sends only read
  commands and decodes the replies.
- `tools/control.py STEP…` sends control commands, for example
  `control.py rpm=1750 sleep=4 level=3 sleep=4 stop`. It always sends stop
  before disconnecting when it has moved the motor.

Raw captures go in `tools/captures/`, which is gitignored.
