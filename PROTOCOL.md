# iGrill Bluetooth protocol

What the integration relies on. None of this needed the Weber APK: it has been
worked out by the community, mainly
[bendikwa/igrill](https://github.com/bendikwa/igrill) (MIT),
[kins-dev/igrill-smoker](https://github.com/kins-dev/igrill-smoker) and
[bendikwa/esphome-igrill](https://github.com/bendikwa/esphome-igrill) (MIT).
If something here turns out wrong for your iGrill 2, that is when pulling the
APK apart would help.

## Login (challenge/response)

Until this is done the iGrill refuses or hides probe readings.

| Step | Characteristic | Action |
|---|---|---|
| 1 | `64ac0002-4a4b-4b58-9f37-94d3c52ffdf7` (app challenge) | write 16 zero bytes, with response |
| 2 | `64ac0003-4a4b-4b58-9f37-94d3c52ffdf7` (device challenge) | read 16 bytes |
| 3 | `64ac0004-4a4b-4b58-9f37-94d3c52ffdf7` (device response) | write back exactly the bytes from step 2 |

Normally the app would decrypt the device challenge with a shared key, check
the first 8 bytes match its own challenge, zero them and re-encrypt. With an
all-zero challenge those bytes are already zero, so echoing the device's
bytes back is a valid answer and no key is needed.

All of these live in the service `64ac0000-4a4b-4b58-9f37-94d3c52ffdf7`, which
also has `64ac0001-...` (firmware version, text).

## Model

Each model has the same probe characteristics under a different service:

| Service | Model | Probes |
|---|---|---|
| `a5c50000-f186-4bd6-97f2-7ebacba0d708` | iGrill 2 | 4 |
| `ada7590f-2e6d-469e-8f7b-1822b386a5e9` | iGrill 2 (v202) | 4 |
| `6e910000-58dc-41c7-943f-518b278cea88` | iGrill 3 | 4 |
| `63c70000-4a82-4261-95ff-92cf32477861` | iGrill mini | 1 |
| `9d610c43-ae1d-41a9-9b09-3c7ecd5c6035` | iGrill mini 2 | 1 |
| `7e920000-68dc-41c7-943f-518b278cea87/88` | Pulse 1000 / 2000 | 2 / 4 |

## Readings (inside the model's service)

| Characteristic | Meaning | Format |
|---|---|---|
| `06ef0001-2e06-4b79-9e33-fce2c42805ec` | unit | byte 0: `0` = Fahrenheit, `1` = Celsius; writing one byte switches the unit. An iGrill 2 v202 returned `00 0a 00 00 02` while in Celsius at connect. Byte 2: write `1` to silence the alarm (as the Weber app does), then `0` |
| `06ef0002` / `0004` / `0006` / `0008` `-2e06-4b79-9e33-fce2c42805ec` | probe 1-4 temperature | int16 little-endian, whole degrees; `-2000` (`0x30 0xf8`) = no probe. 3 bytes on iGrill 2 v202: the third is a flag byte with bit 7 (`0x80`) set for Celsius and clear for Fahrenheit. Other models and unrecognized payload lengths use the unit characteristic |
| `06ef0003` / `0005` / `0007` / `0009` `-2e06-...` | probe 1-4 target | two uint16 LE. Fixed target: `63536` (off), target. Range: lower limit, upper limit **+ 1** |
| `00002a19-0000-1000-8000-00805f9b34fb` (service `180f`) | battery | byte 0 = percent |

Writing a target makes the iGrill itself beep when the probe reaches it.

On the v202, use flags from connected probes. Only use empty sockets when
all probes are unplugged. If the selected group has no three-byte readings,
read the unit characteristic.
Conflicting flags within the selected group invalidate that poll because
Home Assistant needs a single unit for both readings and targets.

On an iGrill 2 v202, probe readings were `15 00 80` = 21 °C and
`30 f8 80` = no probe in Celsius, then `47 00 00` = 71 °F and
`30 f8 00` = no probe in Fahrenheit after writing `00` to the unit
characteristic. Writing `01` switched the unit characteristic and probes back
to Celsius. Targets remain bare numbers and do not change with the unit.

## Trying it by hand with bluetoothctl

Close the Weber app first. Replace `XX:XX:...` with your iGrill's address.

```
$ bluetoothctl
[bluetooth]# scan on                 # wait for "iGrill_V2 XX:XX:XX:XX:XX:XX"
[bluetooth]# scan off
[bluetooth]# connect XX:XX:XX:XX:XX:XX
[bluetooth]# pair XX:XX:XX:XX:XX:XX    # the iGrill 2 ignores the login on an unpaired link
[iGrill_V2]# menu gatt
[iGrill_V2]# list-attributes         # look for the a5c50000 service, which means iGrill 2

# Login
[iGrill_V2]# select-attribute 64ac0002-4a4b-4b58-9f37-94d3c52ffdf7
[iGrill_V2]# write "0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00"
[iGrill_V2]# select-attribute 64ac0003-4a4b-4b58-9f37-94d3c52ffdf7
[iGrill_V2]# read                    # prints 16 bytes, e.g. 0x8a 0x1f ...
[iGrill_V2]# select-attribute 64ac0004-4a4b-4b58-9f37-94d3c52ffdf7
[iGrill_V2]# write "0x8a 0x1f ..."   # paste the 16 bytes you just read

# Probe 1
[iGrill_V2]# select-attribute 06ef0002-2e06-4b79-9e33-fce2c42805ec
[iGrill_V2]# read                    # 0x17 0x00 = 23 degrees, 0x30 0xf8 = unplugged
```

The login has to be redone after every reconnect; pairing only once. Without
pairing first, the first login write just hangs until the iGrill disconnects
(seen on a real iGrill 2 behind BlueZ).

`tools/igrill_probe.py` does all of this for you and prints every probe.
