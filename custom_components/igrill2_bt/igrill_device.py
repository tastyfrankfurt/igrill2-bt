"""Bluetooth client for Weber iGrill thermometers.

No Home Assistant imports here, so the same code runs in tools/igrill_probe.py.

Protocol notes (see PROTOCOL.md for the details and sources):

* After connecting, the app must pass a challenge/response "login" or the
  iGrill hides its temperatures. Writing 16 zero bytes as the app challenge
  means the device's encrypted reply can simply be written straight back, so
  no key is needed.
* Each model puts the same probe characteristics under its own service UUID,
  which is how the model is told apart.
* Temperatures are unsigned 16-bit little-endian whole degrees, in the unit
  the iGrill is set to (Celsius or Fahrenheit). 63536 means "no probe".
"""

from __future__ import annotations

import asyncio
import logging
import struct
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TypeVar

from bleak import BleakClient
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

_LOGGER = logging.getLogger(__name__)

T = TypeVar("T")

AUTH_SERVICE = "64ac0000-4a4b-4b58-9f37-94d3c52ffdf7"
FIRMWARE_VERSION = "64ac0001-4a4b-4b58-9f37-94d3c52ffdf7"
APP_CHALLENGE = "64ac0002-4a4b-4b58-9f37-94d3c52ffdf7"
DEVICE_CHALLENGE = "64ac0003-4a4b-4b58-9f37-94d3c52ffdf7"
DEVICE_RESPONSE = "64ac0004-4a4b-4b58-9f37-94d3c52ffdf7"

BATTERY_SERVICE = "0000180f-0000-1000-8000-00805f9b34fb"
BATTERY_LEVEL = "00002a19-0000-1000-8000-00805f9b34fb"

TEMPERATURE_UNIT = "06ef0001-2e06-4b79-9e33-fce2c42805ec"
PROBE_TEMPERATURE = [
    "06ef0002-2e06-4b79-9e33-fce2c42805ec",
    "06ef0004-2e06-4b79-9e33-fce2c42805ec",
    "06ef0006-2e06-4b79-9e33-fce2c42805ec",
    "06ef0008-2e06-4b79-9e33-fce2c42805ec",
]
# Target ("threshold") for each probe: the iGrill beeps when it is reached.
PROBE_TARGET = [
    "06ef0003-2e06-4b79-9e33-fce2c42805ec",
    "06ef0005-2e06-4b79-9e33-fce2c42805ec",
    "06ef0007-2e06-4b79-9e33-fce2c42805ec",
    "06ef0009-2e06-4b79-9e33-fce2c42805ec",
]

V202_MODEL = "iGrill 2 (v202)"

# Temperature service UUID -> (model name, number of probes)
MODELS: dict[str, tuple[str, int]] = {
    "a5c50000-f186-4bd6-97f2-7ebacba0d708": ("iGrill 2", 4),
    "ada7590f-2e6d-469e-8f7b-1822b386a5e9": (V202_MODEL, 4),
    "6e910000-58dc-41c7-943f-518b278cea88": ("iGrill 3", 4),
    "63c70000-4a82-4261-95ff-92cf32477861": ("iGrill mini", 1),
    "9d610c43-ae1d-41a9-9b09-3c7ecd5c6035": ("iGrill mini 2", 1),
    "19450000-9b05-40bb-80d8-7c85840aec34": ("iDevices Kitchen", 2),
    "7e920000-68dc-41c7-943f-518b278cea87": ("Pulse 1000", 2),
    "7e920000-68dc-41c7-943f-518b278cea88": ("Pulse 2000", 4),
}

NO_PROBE = 63536
# Bit 7 of byte 2 in a 3-byte probe reading is set when the payload is in Celsius.
PROBE_CELSIUS_BIT = 0x80

# Seconds before a pairing attempt, or one round of GATT reads/writes, is given up.
PAIR_TIMEOUT = 20
STEP_TIMEOUT = 10
# Pause after pairing before the login, and before reconnecting with a fresh bond.
SETTLE_DELAY = 0.5
# How long the acknowledge flag stays set before it is cleared again.
ACK_DELAY = 1.0
REBOND_DELAY = 3


def _describe(err: BaseException) -> str:
    return str(err) or ("timed out" if isinstance(err, TimeoutError) else type(err).__name__)


class IGrillError(Exception):
    """Talking to the iGrill failed."""

    def __init__(self, step: str, message: str, *, stalled: bool = False) -> None:
        super().__init__(message)
        self.step = step
        # True when the iGrill never answered the first login write, which is
        # what a Bluetooth bond the iGrill no longer recognises looks like.
        self.stalled = stalled


@dataclass
class IGrillData:
    """One reading from the iGrill."""

    model: str
    firmware: str | None
    celsius: bool
    battery: int | None
    probes: list[int | None] = field(default_factory=list)
    targets: list[int | None] = field(default_factory=list)
    # Lower limit of a temperature range; None for a fixed target.
    lows: list[int | None] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.lows += [None] * (len(self.targets) - len(self.lows))


def decode_temperature(raw: bytes | bytearray) -> int | None:
    """Decode a probe reading; None when no probe is plugged in."""
    if len(raw) < 2:
        return None
    # Signed, as in the Weber app: it sends -2000 (63536 unsigned) for "no probe"
    # and treats anything below -500 that way.
    value = struct.unpack_from("<h", raw)[0]
    return None if value < -500 else value


class ProbeUnitConflict(IGrillError):
    """Probe readings in a single poll disagree about the temperature unit."""


def probe_unit(model: str, readings: list[bytearray]) -> bool | None:
    """Return True for Celsius, False for Fahrenheit, or None for the unit characteristic."""
    # Only the v202 has verified three-byte readings in both units. Remove this
    # guard if the other models confirm the same flag layout in both units.
    if model != V202_MODEL:
        return None

    connected = [raw for raw in readings if decode_temperature(raw) is not None]
    units = {bool(raw[2] & PROBE_CELSIUS_BIT) for raw in (connected or readings) if len(raw) == 3}
    if len(units) > 1:
        raise ProbeUnitConflict("read", "Conflicting iGrill probe temperature units")
    return next(iter(units), None)


def decode_limits(raw: bytes | bytearray) -> tuple[int | None, int | None]:
    """Decode (lower limit, target) from two LE uint16s.

    A fixed target is stored as (off, target). The Weber app stores a range as
    (lower, upper + 1): 50-100 is 32 00 65 00.
    """
    if len(raw) < 4:
        return None, None
    low, high = struct.unpack_from("<HH", raw)
    if high == NO_PROBE:
        return (None if low == NO_PROBE else low), None
    if low == NO_PROBE:
        return None, high
    return low, high - 1


def encode_limits(low: int | None, target: int | None) -> bytes:
    """Encode a fixed target (low is None) or a range, the way the Weber app does."""
    if low is not None and target is not None and low >= target:
        raise ValueError(f"Lower limit {low} must be below the upper limit {target}")
    high = NO_PROBE if target is None else int(target) + (low is not None)
    for value in (low, target):
        if value is not None and not 0 <= value < NO_PROBE:
            raise ValueError(f"Temperature {value} out of range")
    return struct.pack("<HH", NO_PROBE if low is None else int(low), high)


def detect_model(service_uuids: set[str]) -> tuple[str, str, int] | None:
    """Return (temperature service UUID, model name, probe count) for the device's services."""
    for uuid, (name, probes) in MODELS.items():
        if uuid in service_uuids:
            return uuid, name, probes
    return None


class IGrillDevice:
    """A connection to one iGrill."""

    def __init__(
        self,
        ble_device: BLEDevice,
        disconnected_callback: Callable[[], None] | None = None,
    ) -> None:
        self.ble_device = ble_device
        self._client: BleakClient | None = None
        self._disconnected_callback = disconnected_callback
        self._lock = asyncio.Lock()
        self.model: str | None = None
        self.num_probes = 0
        self.firmware: str | None = None
        self.celsius = True
        self._probe_chars: list[BleakGATTCharacteristic] = []
        self._target_chars: list[BleakGATTCharacteristic | None] = []
        self._unit_char: BleakGATTCharacteristic | None = None
        self._battery_char: BleakGATTCharacteristic | None = None

    @property
    def address(self) -> str:
        return self.ble_device.address

    @property
    def is_connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    def _on_disconnect(self, _client: BleakClient) -> None:
        _LOGGER.debug("iGrill %s disconnected", self.address)
        if self._disconnected_callback:
            self._disconnected_callback()

    async def connect(self, client: BleakClient | None = None) -> None:
        """Connect, find the characteristics and log in. Raises IGrillError.

        If the iGrill ignores the login, the bond BlueZ holds is probably one
        the iGrill has forgotten (for example after it paired with the Weber
        app again). Then remove that bond and try once more with a fresh one.
        """
        async with self._lock:
            if self.is_connected:
                return
            try:
                await self._connect_and_login(client)
            except IGrillError as err:
                if not err.stalled or client is not None:
                    raise
                _LOGGER.warning(
                    "iGrill %s did not answer the login; removing its Bluetooth bond "
                    "and pairing again",
                    self.address,
                )
                await asyncio.sleep(REBOND_DELAY)
                await self._connect_and_login(None)

    async def _connect_and_login(self, client: BleakClient | None) -> None:
        if client is None:
            try:
                client = await establish_connection(
                    BleakClientWithServiceCache,
                    self.ble_device,
                    self.ble_device.name or self.address,
                    disconnected_callback=self._on_disconnect,
                )
            except (BleakError, TimeoutError) as err:
                raise IGrillError("connect", f"Could not connect: {_describe(err)}") from err
        self._client = client
        try:
            await self._login(client)
            self.firmware = await self._read_firmware()
        except IGrillError as err:
            if err.stalled:
                await self._unpair(client)
            await self._drop()
            raise

    async def _unpair(self, client: BleakClient) -> None:
        try:
            async with asyncio.timeout(PAIR_TIMEOUT):
                await client.unpair()
        except NotImplementedError:
            pass
        except (BleakError, TimeoutError) as err:
            _LOGGER.debug("Removing the bond with %s failed: %s", self.address, _describe(err))
        else:
            _LOGGER.debug("Removed the Bluetooth bond with iGrill %s", self.address)

    async def _login(self, client: BleakClient) -> None:
        """Pair, then do the challenge/response login.

        The iGrill 2 ignores the login write on an unencrypted link: the write
        just hangs until the iGrill drops the connection. So pair (which also
        encrypts the link) first, and time out every step instead of hanging.
        """
        self._find_characteristics()
        await self._pair(client)
        await self._authenticate()
        try:
            async with asyncio.timeout(STEP_TIMEOUT):
                await self._read_unit()
        except (BleakError, TimeoutError) as err:
            raise IGrillError(
                "authenticate", f"Logged in, but reading the unit failed: {_describe(err)}"
            ) from err

    async def _pair(self, client: BleakClient) -> None:
        """Pair/encrypt the link. Best effort: a failure is logged, then login is tried anyway."""
        loop_time = asyncio.get_running_loop().time
        started = loop_time()
        try:
            async with asyncio.timeout(PAIR_TIMEOUT):
                await client.pair()
        except NotImplementedError:
            _LOGGER.debug("Pairing not supported on this Bluetooth adapter or proxy")
        except (BleakError, TimeoutError) as err:
            _LOGGER.warning("Pairing with iGrill %s failed: %s", self.address, _describe(err))
        else:
            _LOGGER.debug("Paired with iGrill %s in %.1fs", self.address, loop_time() - started)
        # The ESP32 iGrill clients that work pause briefly between these steps.
        await asyncio.sleep(SETTLE_DELAY)

    def _find_characteristics(self) -> None:
        assert self._client is not None
        services = self._client.services
        found = detect_model({s.uuid.lower() for s in services})
        if found is None:
            raise IGrillError("model", "This device has no known iGrill temperature service")
        service_uuid, self.model, self.num_probes = found
        if _LOGGER.isEnabledFor(logging.DEBUG):
            for srv in services:
                for char in srv.characteristics:
                    _LOGGER.debug(
                        "iGrill %s service %s char %s handle %s: %s",
                        self.address,
                        srv.uuid,
                        char.uuid,
                        char.handle,
                        ",".join(char.properties),
                    )
        service = services.get_service(service_uuid)
        assert service is not None
        probes = []
        targets: list[BleakGATTCharacteristic | None] = []
        for i in range(self.num_probes):
            char = service.get_characteristic(PROBE_TEMPERATURE[i])
            if char is None:
                raise IGrillError("model", f"Probe {i + 1} characteristic missing")
            probes.append(char)
            targets.append(service.get_characteristic(PROBE_TARGET[i]))
        self._probe_chars = probes
        self._target_chars = targets
        self._unit_char = service.get_characteristic(TEMPERATURE_UNIT)
        battery = services.get_service(BATTERY_SERVICE)
        self._battery_char = battery.get_characteristic(BATTERY_LEVEL) if battery else None

    async def _authenticate(self) -> None:
        """Challenge/response login, one timed and logged step at a time."""
        client = self._client
        assert client is not None
        # response=None lets Bleak pick the write type the characteristic
        # advertises, rather than waiting for an acknowledgement it may never send.
        await self._login_step(
            "write app challenge", client.write_gatt_char(APP_CHALLENGE, bytes(16), None)
        )
        challenge = await self._login_step(
            "read device challenge", client.read_gatt_char(DEVICE_CHALLENGE)
        )
        await self._login_step(
            "write device response",
            client.write_gatt_char(DEVICE_RESPONSE, bytes(challenge), None),
        )
        _LOGGER.debug("Logged in to iGrill %s", self.address)

    async def _login_step(self, name: str, op: Awaitable[T]) -> T:
        _LOGGER.debug("iGrill %s login: %s", self.address, name)
        try:
            async with asyncio.timeout(STEP_TIMEOUT):
                result = await op
        except (BleakError, TimeoutError) as err:
            raise IGrillError(
                "authenticate",
                f"Login failed at '{name}': {_describe(err)}",
                stalled=isinstance(err, TimeoutError) and name == "write app challenge",
            ) from err
        _LOGGER.debug("iGrill %s login: %s done", self.address, name)
        return result

    async def _read_unit(self) -> None:
        assert self._client is not None
        if self._unit_char is None:
            return
        raw = await self._client.read_gatt_char(self._unit_char)
        self.celsius = bool(raw and raw[0] != 0)

    async def _read_firmware(self) -> str | None:
        assert self._client is not None
        try:
            raw = await self._client.read_gatt_char(FIRMWARE_VERSION)
        except BleakError:
            return None
        text = bytes(raw).split(b"\0", 1)[0].decode("ascii", "ignore").strip()
        return text or None

    async def read(self) -> IGrillData:
        """Read battery, probe temperatures and targets."""
        async with self._lock:
            client = self._require_client()
            try:
                async with asyncio.timeout(STEP_TIMEOUT):
                    battery = None
                    if self._battery_char is not None:
                        raw = await client.read_gatt_char(self._battery_char)
                        battery = raw[0] if raw else None
                    raw_probes = [await client.read_gatt_char(c) for c in self._probe_chars]
                    assert self.model is not None
                    celsius = probe_unit(self.model, raw_probes)
                    if celsius is None:
                        await self._read_unit()
                    else:
                        self.celsius = celsius
                    probes = [decode_temperature(raw) for raw in raw_probes]
                    targets = []
                    lows = []
                    for char in self._target_chars:
                        if char is None:
                            targets.append(None)
                            lows.append(None)
                            continue
                        raw = await client.read_gatt_char(char)
                        low, target = decode_limits(raw)
                        lows.append(low)
                        targets.append(target)
            except (BleakError, TimeoutError) as err:
                raise IGrillError("read", f"Reading the iGrill failed: {_describe(err)}") from err
        return IGrillData(
            model=self.model,
            firmware=self.firmware,
            celsius=self.celsius,
            battery=battery,
            probes=probes,
            targets=targets,
            lows=lows,
        )

    async def set_target(self, probe: int, value: int | None) -> None:
        """Set the target (or upper limit) of probe 1..n. None clears both limits."""

        def change(low: int | None, _target: int | None) -> tuple[int | None, int | None]:
            return (None, None) if value is None else (low, value)

        await self._change_limits(probe, change)

    async def set_low(self, probe: int, value: int | None) -> None:
        """Set the lower limit of a range; None goes back to a fixed target."""

        def change(_low: int | None, target: int | None) -> tuple[int | None, int | None]:
            if value is not None and target is None:
                raise IGrillError("write", "Set the target (upper limit) first")
            return value, target

        await self._change_limits(probe, change)

    async def set_limits(self, probe: int, low: int | None, target: int) -> None:
        """Replace both limits in one write; low None makes it a fixed target."""
        await self._change_limits(probe, lambda _low, _target: (low, target))

    async def _change_limits(
        self,
        probe: int,
        change: Callable[[int | None, int | None], tuple[int | None, int | None]],
    ) -> None:
        if not 1 <= probe <= self.num_probes:
            raise ValueError(f"No probe {probe}")
        async with self._lock:
            client = self._require_client()
            char = self._target_chars[probe - 1]
            if char is None:
                raise IGrillError("write", f"Probe {probe} has no target setting")
            try:
                async with asyncio.timeout(STEP_TIMEOUT):
                    current = decode_limits(await client.read_gatt_char(char))
                    payload = encode_limits(*change(*current))
                    await client.write_gatt_char(char, payload, response=True)
            except (BleakError, TimeoutError) as err:
                raise IGrillError("write", f"Setting the target failed: {_describe(err)}") from err

    async def acknowledge(self) -> None:
        """Silence the iGrill's alarm the way the Weber app does.

        Byte 2 of the configuration value (byte 0 is the unit) is the flag. It is
        cleared again so that the next acknowledge is a change.

        Writing byte 0 switches the unit, and the v202 can report the wrong one
        there, so on that model the unit comes from the probe readings instead.
        """
        async with self._lock:
            client = self._require_client()
            if self._unit_char is None:
                raise IGrillError("write", "This iGrill cannot acknowledge alarms")
            try:
                async with asyncio.timeout(STEP_TIMEOUT):
                    config = bytearray(await client.read_gatt_char(self._unit_char))
                    if len(config) < 3:
                        raise IGrillError("write", "This iGrill cannot acknowledge alarms")
                    if self.model == V202_MODEL:
                        celsius = probe_unit(
                            self.model, [await client.read_gatt_char(c) for c in self._probe_chars]
                        )
                        if celsius is not None:
                            config[0] = int(celsius)
                    for flag in (1, 0):
                        config[2] = flag
                        await client.write_gatt_char(self._unit_char, bytes(config), response=True)
                        if flag:
                            await asyncio.sleep(ACK_DELAY)
            except (BleakError, TimeoutError) as err:
                raise IGrillError("write", f"Acknowledging failed: {_describe(err)}") from err

    def _require_client(self) -> BleakClient:
        if self._client is None or not self._client.is_connected:
            raise IGrillError("read", "Not connected")
        return self._client

    async def _drop(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            try:
                await client.disconnect()
            except (BleakError, TimeoutError):
                pass

    async def disconnect(self) -> None:
        async with self._lock:
            await self._drop()
