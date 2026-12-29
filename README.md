# Weber iGrill Bluetooth for Home Assistant

[![CI](https://github.com/tastyfrankfurt/igrill2-bt/actions/workflows/ci.yml/badge.svg)](https://github.com/tastyfrankfurt/igrill2-bt/actions/workflows/ci.yml)
[![HACS](https://github.com/tastyfrankfurt/igrill2-bt/actions/workflows/hacs.yml/badge.svg)](https://github.com/tastyfrankfurt/igrill2-bt/actions/workflows/hacs.yml)
[![Hassfest](https://github.com/tastyfrankfurt/igrill2-bt/actions/workflows/hassfest.yml/badge.svg)](https://github.com/tastyfrankfurt/igrill2-bt/actions/workflows/hassfest.yml)
[![Security](https://github.com/tastyfrankfurt/igrill2-bt/actions/workflows/security.yaml/badge.svg)](https://github.com/tastyfrankfurt/igrill2-bt/actions/workflows/security.yaml)
[![Release](https://img.shields.io/github/v/release/tastyfrankfurt/igrill2-bt?sort=semver)](https://github.com/tastyfrankfurt/igrill2-bt/releases)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories/)
[![License: MIT](https://img.shields.io/github/license/tastyfrankfurt/igrill2-bt)](LICENSE)

Reads the probe temperatures and battery of a Weber iGrill 2 (and other iGrill
models) straight over Bluetooth, and lets you set each probe's target so the
iGrill beeps when your food is done. No cloud and no extra hardware: it uses
Home Assistant's own Bluetooth, including ESPHome Bluetooth proxies.

## What you get

For each iGrill:

- **Probe 1-4** temperature sensors. A probe shows as unavailable while it is unplugged.
- **Probe 1-4 target** numbers. Setting one stores the target on the iGrill itself.
- **Probe 1-4 lower limit** numbers, to set a temperature range as in the Weber app.
- **Probe 1-4 alarm** sensors: target reached, or above or below the range.
  "Below" only counts once the probe has been up to the lower limit, so cold
  food does not set it off.
- **Probe 1-4 color** selects, matching the sleeve on each probe.
- An **igrill2_bt.set_limits** action that sets a target or a whole range in one step.
- **Clear target** and **Acknowledge alarm** buttons.
- **Bluetooth connection** switch, to release the iGrill for the Weber app.
- **Battery** level.

Temperatures are in whatever unit the iGrill is set to (change it in the Weber
app). Home Assistant converts them to your display unit as usual.

## Install

### HACS

1. HACS → three dots → **Custom repositories** → add
   `https://github.com/tastyfrankfurt/igrill2-bt` as an **Integration**.
2. Install **Weber iGrill Bluetooth** and restart Home Assistant.

### Manual

Copy `custom_components/igrill2_bt` into your Home Assistant
`custom_components` folder and restart.

## Set up

1. Turn the iGrill on and **close the Weber app on your phone**. The iGrill
   only talks to one device at a time and stops advertising while connected.
2. Home Assistant should discover it under Settings → Devices & services. If
   not, add **Weber iGrill Bluetooth** by hand and pick it from the list.

Under **Configure** you can change how often it is read (default every 5 seconds).

## Dashboard card

The integration comes with an **iGrill** dashboard card. It shows each probe's
temperature, target and progress, plus the battery. Tap a probe to open a graph
of its last hour (from Home Assistant's history), with the target as a dashed
line; tap it again to close it.

In a probe's panel you can pick its colour (red, blue, green, yellow) to match
the sleeve on the probe. It is stored in Home Assistant, not on the iGrill.

The speaker button turns on an optional alarm sound, remembered per browser or
phone. It only plays while the card is open on screen; after reloading the page,
tap the card once. For alerts with the app closed, use a Home Assistant
automation on the alarm binary sensors.

A probe's panel also offers core temperatures by meat and doneness, taken from
the grill guide in Weber's app. Picking one fills the fields; **Set** sends it.

There is nothing extra to install: the integration loads the card for you.
After installing or updating, restart Home Assistant and refresh the browser
(on the phone app, pull down to refresh or clear the frontend cache).

To add it: edit a dashboard → **Add card** → search for **iGrill**. Or in YAML:

```yaml
type: custom:igrill-card
```

Options, all optional:

| Option | Default | What it does |
| --- | --- | --- |
| `device` | first iGrill | Device id of the iGrill, if you have more than one (the visual editor has a picker). |
| `title` | device name | Heading of the card. |
| `hours` | `1` | Hours of history in the graph. |
| `show_unplugged` | `true` | Show tiles for unplugged probes. |
| `probes` | found automatically | List of probes to show instead, each with `entity`, and optionally `target` and `name`. |
| `battery` | found automatically | Battery sensor to show. |

For example, to name the probes:

```yaml
type: custom:igrill-card
title: Smoker
probes:
  - entity: sensor.igrill_v2_probe_1
    target: number.igrill_v2_probe_1_target
    name: Brisket
  - entity: sensor.igrill_v2_probe_2
    target: number.igrill_v2_probe_2_target
    name: Pit
```

## Troubleshooting

- **Not found:** check the iGrill is on and in range of your Home Assistant
  host or a Bluetooth proxy, and that the Weber app isn't connected.
- **Connects but times out logging in:** the iGrill 2 only accepts the login on
  a paired (encrypted) link. The integration pairs before logging in; if the log
  says pairing failed, run `bluetoothctl pair <address>` once on the Home
  Assistant host, or switch the iGrill off and on and try again.
- **Check the iGrill outside Home Assistant:** `tools/igrill_probe.py` connects,
  logs in and prints every probe. See [PROTOCOL.md](PROTOCOL.md) for doing the
  same by hand with `bluetoothctl`.

Debug logging:

```yaml
logger:
  logs:
    custom_components.igrill2_bt: debug
```

## Credits

The protocol comes from community work in
[bendikwa/igrill](https://github.com/bendikwa/igrill),
[kins-dev/igrill-smoker](https://github.com/kins-dev/igrill-smoker) and
[bendikwa/esphome-igrill](https://github.com/bendikwa/esphome-igrill).
See [PROTOCOL.md](PROTOCOL.md).
