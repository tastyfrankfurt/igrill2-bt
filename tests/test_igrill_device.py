"""Protocol tests with a fake Bleak client."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from bleak.exc import BleakError

from custom_components.igrill2_bt import igrill_device as ig

V2_SERVICE = "a5c50000-f186-4bd6-97f2-7ebacba0d708"


def test_decode_temperature() -> None:
    assert ig.decode_temperature(bytes([0x17, 0x00])) == 23
    assert ig.decode_temperature(bytes([0x2C, 0x01])) == 300
    assert ig.decode_temperature(bytes([0x30, 0xF8])) is None
    assert ig.decode_temperature(b"\x01") is None


def test_target_round_trip() -> None:
    assert ig.encode_target(74) == bytes([0x30, 0xF8, 0x4A, 0x00])
    assert ig.decode_target(ig.encode_target(74)) == 74
    assert ig.decode_target(ig.encode_target(None)) is None
    with pytest.raises(ValueError):
        ig.encode_target(-1)


def test_detect_model() -> None:
    assert ig.detect_model({V2_SERVICE, ig.AUTH_SERVICE}) == (V2_SERVICE, "iGrill 2", 4)
    assert ig.detect_model({ig.AUTH_SERVICE}) is None


def _char(uuid: str) -> MagicMock:
    return MagicMock(uuid=uuid)


class FakeClient:
    """Enough of BleakClient for IGrillDevice."""

    def __init__(self, values: dict[str, bytes], service_uuid: str = V2_SERVICE) -> None:
        self.values = values
        self.writes: list[tuple[str, bytes]] = []
        self.is_connected = True
        self.disconnect = AsyncMock()
        self.pair = AsyncMock()
        chars = {
            u: _char(u) for u in [*ig.PROBE_TEMPERATURE, *ig.PROBE_TARGET, ig.TEMPERATURE_UNIT]
        }
        temp_service = MagicMock(uuid=service_uuid)
        temp_service.get_characteristic = chars.get
        battery_char = _char(ig.BATTERY_LEVEL)
        battery_service = MagicMock(uuid=ig.BATTERY_SERVICE)
        battery_service.get_characteristic = {ig.BATTERY_LEVEL: battery_char}.get
        auth_service = MagicMock(uuid=ig.AUTH_SERVICE)
        services = {s.uuid: s for s in (temp_service, battery_service, auth_service)}
        self.services = MagicMock()
        self.services.__iter__ = lambda _self: iter(services.values())
        self.services.get_service = services.get

    async def read_gatt_char(self, char) -> bytearray:
        uuid = char if isinstance(char, str) else char.uuid
        value = self.values[uuid]
        if isinstance(value, Exception):
            raise value
        return bytearray(value)

    async def write_gatt_char(self, char, data, response=False) -> None:
        uuid = char if isinstance(char, str) else char.uuid
        self.writes.append((uuid, bytes(data)))


def _values(**overrides) -> dict[str, bytes]:
    values = {
        ig.DEVICE_CHALLENGE: bytes(range(16)),
        ig.FIRMWARE_VERSION: b"1.6.2\x00\x00",
        ig.TEMPERATURE_UNIT: b"\x01",
        ig.BATTERY_LEVEL: b"\x57",
        ig.PROBE_TEMPERATURE[0]: bytes([0x17, 0x00]),
        ig.PROBE_TEMPERATURE[1]: bytes([0x30, 0xF8]),
        ig.PROBE_TEMPERATURE[2]: bytes([0x5A, 0x00]),
        ig.PROBE_TEMPERATURE[3]: bytes([0x30, 0xF8]),
    }
    for uuid in ig.PROBE_TARGET:
        values[uuid] = ig.encode_target(None)
    values[ig.PROBE_TARGET[0]] = ig.encode_target(74)
    values.update(overrides)
    return values


async def test_connect_logs_in_and_reads() -> None:
    client = FakeClient(_values())
    device = ig.IGrillDevice(MagicMock(address="AA:BB", name="iGrill_V2"))
    await device.connect(client)

    # Login: 16 zeros, then the device's challenge echoed back.
    assert client.writes[:2] == [
        (ig.APP_CHALLENGE, bytes(16)),
        (ig.DEVICE_RESPONSE, bytes(range(16))),
    ]
    assert device.model == "iGrill 2"
    assert device.firmware == "1.6.2"

    data = await device.read()
    assert data.celsius is True
    assert data.battery == 87
    assert data.probes == [23, None, 90, None]
    assert data.targets == [74, None, None, None]


async def test_fahrenheit() -> None:
    client = FakeClient(_values(**{ig.TEMPERATURE_UNIT: b"\x00"}))
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)
    assert (await device.read()).celsius is False


async def test_pairs_when_read_refused_after_login() -> None:
    values = _values(**{ig.TEMPERATURE_UNIT: BleakError("Insufficient authentication")})
    client = FakeClient(values)

    async def pair() -> None:
        values[ig.TEMPERATURE_UNIT] = b"\x01"

    client.pair = AsyncMock(side_effect=pair)
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)
    client.pair.assert_awaited_once()
    assert [w[0] for w in client.writes].count(ig.APP_CHALLENGE) == 2


async def test_unknown_device_is_rejected() -> None:
    client = FakeClient(_values(), service_uuid="0000abcd-0000-1000-8000-00805f9b34fb")
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    with pytest.raises(ig.IGrillError) as err:
        await device.connect(client)
    assert err.value.step == "model"
    client.disconnect.assert_awaited()


async def test_set_target() -> None:
    client = FakeClient(_values())
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)
    await device.set_target(2, 63)
    assert client.writes[-1] == (ig.PROBE_TARGET[1], bytes([0x30, 0xF8, 0x3F, 0x00]))
    with pytest.raises(ValueError):
        await device.set_target(5, 63)


async def test_pairs_when_challenge_write_refused() -> None:
    client = FakeClient(_values())
    real_write = client.write_gatt_char
    paired = False

    async def write(char, data, response=False) -> None:
        if char == ig.APP_CHALLENGE and not paired:
            raise BleakError("Insufficient authentication")
        await real_write(char, data, response)

    async def pair() -> None:
        nonlocal paired
        paired = True

    client.write_gatt_char = write
    client.pair = AsyncMock(side_effect=pair)
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)
    client.pair.assert_awaited_once()
    assert device.is_connected


async def test_pair_failure_is_reported() -> None:
    client = FakeClient(_values(**{ig.DEVICE_CHALLENGE: BleakError("Not permitted")}))
    client.pair = AsyncMock(side_effect=BleakError("Authentication Failed"))
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    with pytest.raises(ig.IGrillError) as err:
        await device.connect(client)
    assert err.value.step == "pair"
    assert "Not permitted" in str(err.value) and "Authentication Failed" in str(err.value)
    client.disconnect.assert_awaited()
