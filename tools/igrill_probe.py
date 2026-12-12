#!/usr/bin/env python3
"""Find an iGrill, log in to it and print what it reports.

Run it on any Linux box with Bluetooth near the grill (the Home Assistant host
is fine if you stop the integration first, or a laptop / Raspberry Pi):

    pip install bleak bleak-retry-connector
    python3 tools/igrill_probe.py            # scan and use the first iGrill found
    python3 tools/igrill_probe.py AA:BB:...  # use this address
    python3 tools/igrill_probe.py --watch    # keep printing every 5 seconds

Close the Weber app on your phone first: the iGrill only talks to one device.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import logging
import sys
from pathlib import Path

from bleak import BleakScanner

# Load the integration's protocol code without importing Home Assistant.
_PATH = Path(__file__).resolve().parent.parent / "custom_components/igrill2_bt/igrill_device.py"
_spec = importlib.util.spec_from_file_location("igrill_device", _PATH)
assert _spec and _spec.loader
igrill = importlib.util.module_from_spec(_spec)
sys.modules["igrill_device"] = igrill
_spec.loader.exec_module(igrill)


async def find(address: str | None, timeout: float):
    if address:
        device = await BleakScanner.find_device_by_address(address, timeout=timeout)
    else:
        print(f"Scanning {timeout:.0f}s for an iGrill...")
        device = await BleakScanner.find_device_by_filter(
            lambda d, _adv: (d.name or "").lower().startswith(("igrill", "pulse")),
            timeout=timeout,
        )
    if device is None:
        sys.exit("No iGrill found. Is it on, in range, and disconnected from the Weber app?")
    print(f"Found {device.name} at {device.address}")
    return device


def show(data) -> None:
    unit = "C" if data.celsius else "F"
    parts = []
    for i, (temp, target) in enumerate(zip(data.probes, data.targets, strict=True), start=1):
        reading = "unplugged" if temp is None else f"{temp}°{unit}"
        if target is not None:
            reading += f" (target {target}°{unit})"
        parts.append(f"probe {i}: {reading}")
    print(f"battery {data.battery}% | " + " | ".join(parts))


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("address", nargs="?", help="Bluetooth address of the iGrill")
    parser.add_argument("--watch", action="store_true", help="keep reading every 5 seconds")
    parser.add_argument("--services", action="store_true", help="list every GATT characteristic")
    parser.add_argument("--timeout", type=float, default=20)
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)

    ble_device = await find(args.address, args.timeout)
    device = igrill.IGrillDevice(ble_device)
    try:
        await device.connect()
    except igrill.IGrillError as err:
        sys.exit(f"Failed at step '{err.step}': {err}")
    try:
        print(
            f"Logged in. Model: {device.model}, firmware: {device.firmware}, "
            f"unit: {'Celsius' if device.celsius else 'Fahrenheit'}"
        )
        if args.services:
            for service in device._client.services:  # noqa: SLF001
                print(f"service {service.uuid}")
                for char in service.characteristics:
                    print(f"  char {char.uuid} {','.join(char.properties)}")
        while True:
            show(await device.read())
            if not args.watch:
                break
            await asyncio.sleep(5)
    except KeyboardInterrupt:
        pass
    finally:
        await device.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
