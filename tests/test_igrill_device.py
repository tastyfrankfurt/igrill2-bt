"""Protocol tests with a fake Bleak client."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from bleak.exc import BleakError

from custom_components.igrill2_bt import igrill_device as ig

V2_SERVICE = "a5c50000-f186-4bd6-97f2-7ebacba0d708"
V202_SERVICE = "ada7590f-2e6d-469e-8f7b-1822b386a5e9"


def test_decode_temperature() -> None:
    assert ig.decode_temperature(bytes([0x17, 0x00])) == 23
    assert ig.decode_temperature(bytes([0x2C, 0x01])) == 300
    assert ig.decode_temperature(bytes([0x30, 0xF8])) is None
    assert ig.decode_temperature(bytes([0xFB, 0xFF])) == -5
    assert ig.decode_temperature(b"\x01") is None


@pytest.mark.parametrize(
    ("readings", "expected"),
    [
        (["30f800", "150080"], True),
        (["470000", "30f880"], False),
        (["30f880", "30f880"], True),
        (["30f800"], False),
        (["1500", "15000000"], None),
        (["1500", "30f800"], None),
        (["150080", "30f800"], True),
        ([], None),
    ],
)
def test_v202_probe_unit(readings: list[str], expected: bool | None) -> None:
    payloads = [bytearray.fromhex(raw) for raw in readings]
    assert ig.probe_unit(ig.V202_MODEL, payloads) is expected


def test_conflicting_connected_units() -> None:
    with pytest.raises(ig.ProbeUnitConflict):
        ig.probe_unit(ig.V202_MODEL, [bytearray.fromhex("150080"), bytearray.fromhex("470000")])


def test_limits_match_the_app() -> None:
    # Raw values captured from an iGrill 2 after setting them in the Weber app.
    for raw, limits in (
        ("32 00 65 00", (50, 100)),
        ("0a 00 29 00", (10, 40)),
        ("30 f8 28 00", (None, 40)),
    ):
        assert ig.decode_limits(bytes.fromhex(raw)) == limits
        assert ig.encode_limits(*limits) == bytes.fromhex(raw)
    assert ig.decode_limits(ig.encode_limits(None, None)) == (None, None)
    for bad in ((None, -1), (50, 40)):
        with pytest.raises(ValueError):
            ig.encode_limits(*bad)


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
        self.unpair = AsyncMock()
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

    async def write_gatt_char(self, char, data, response=None) -> None:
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
        values[uuid] = ig.encode_limits(None, None)
    values[ig.PROBE_TARGET[0]] = ig.encode_limits(None, 74)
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


@pytest.mark.parametrize("service", list(ig.MODELS))
async def test_unit_characteristic_fallback(service: str) -> None:
    # Non-v202 models may use a third byte for unrelated data.
    payload = b"\x15\x00" if service == V202_SERVICE else b"\x15\x00\x00"
    client = FakeClient(_values(**{ig.PROBE_TEMPERATURE[0]: payload}), service_uuid=service)
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)
    data = await device.read()
    assert data.celsius is True
    assert data.probes[0] == 21


async def test_v202_stale_unit_uses_celsius_probe_flag() -> None:
    client = FakeClient(
        _values(
            **{
                ig.TEMPERATURE_UNIT: bytes([0x00, 0x0A, 0x00, 0x00, 0x02]),
                ig.PROBE_TEMPERATURE[0]: bytes([0x15, 0x00, 0x80]),
                ig.PROBE_TEMPERATURE[1]: bytes([0x30, 0xF8, 0x80]),
                ig.PROBE_TEMPERATURE[2]: bytes([0x30, 0xF8, 0x80]),
                ig.PROBE_TEMPERATURE[3]: bytes([0x30, 0xF8, 0x80]),
            }
        ),
        service_uuid=V202_SERVICE,
    )
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)

    data = await device.read()
    assert data.celsius is True
    assert data.probes == [21, None, None, None]


async def test_probe_flag_overrides_unit_characteristic() -> None:
    client = FakeClient(
        _values(
            **{
                ig.TEMPERATURE_UNIT: b"\x01",
                ig.PROBE_TEMPERATURE[0]: bytes([0x47, 0x00, 0x00]),
                ig.PROBE_TEMPERATURE[1]: bytes([0x30, 0xF8, 0x00]),
                ig.PROBE_TEMPERATURE[2]: bytes([0x30, 0xF8, 0x00]),
                ig.PROBE_TEMPERATURE[3]: bytes([0x30, 0xF8, 0x00]),
            }
        ),
        service_uuid=V202_SERVICE,
    )
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)

    data = await device.read()
    assert data.celsius is False
    assert data.probes == [71, None, None, None]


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


async def test_pairs_before_login() -> None:
    client = FakeClient(_values())
    order: list[str] = []
    real_write = client.write_gatt_char

    async def write(char, data, response=None) -> None:
        order.append(f"write {char}")
        await real_write(char, data, response)

    client.write_gatt_char = write
    client.pair = AsyncMock(side_effect=lambda: order.append("pair"))
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)
    assert order[:2] == ["pair", f"write {ig.APP_CHALLENGE}"]


async def test_pair_failure_still_tries_login() -> None:
    client = FakeClient(_values())
    client.pair = AsyncMock(side_effect=BleakError("Authentication Failed"))
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)
    assert device.is_connected
    assert client.writes[0] == (ig.APP_CHALLENGE, bytes(16))


async def test_pair_not_supported_still_tries_login() -> None:
    client = FakeClient(_values())
    client.pair = AsyncMock(side_effect=NotImplementedError)
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)
    assert device.is_connected


async def test_hanging_login_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ig, "STEP_TIMEOUT", 0.05)
    client = FakeClient(_values())

    async def hang(char, data, response=None) -> None:
        await asyncio.sleep(10)

    client.write_gatt_char = hang
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    with pytest.raises(ig.IGrillError) as err:
        await device.connect(client)
    assert err.value.step == "authenticate"
    assert "write app challenge" in str(err.value)
    assert "timed out" in str(err.value)
    client.disconnect.assert_awaited()


async def test_stalled_login_removes_bond_and_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ig, "STEP_TIMEOUT", 0.05)
    monkeypatch.setattr(ig, "REBOND_DELAY", 0)
    stuck = FakeClient(_values())

    async def hang(char, data, response=None) -> None:
        await asyncio.sleep(10)

    stuck.write_gatt_char = hang
    stuck.unpair = AsyncMock()
    fresh = FakeClient(_values())
    connect = AsyncMock(side_effect=[stuck, fresh])
    monkeypatch.setattr(ig, "establish_connection", connect)

    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect()

    stuck.unpair.assert_awaited_once()
    stuck.disconnect.assert_awaited()
    fresh.pair.assert_awaited_once()
    assert connect.await_count == 2
    assert device.is_connected


async def test_rebond_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ig, "STEP_TIMEOUT", 0.05)
    monkeypatch.setattr(ig, "REBOND_DELAY", 0)

    def stuck_client() -> FakeClient:
        client = FakeClient(_values())

        async def hang(char, data, response=None) -> None:
            await asyncio.sleep(10)

        client.write_gatt_char = hang
        client.unpair = AsyncMock()
        return client

    connect = AsyncMock(side_effect=[stuck_client(), stuck_client()])
    monkeypatch.setattr(ig, "establish_connection", connect)
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    with pytest.raises(ig.IGrillError) as err:
        await device.connect()
    assert err.value.stalled
    assert connect.await_count == 2


async def test_range_is_kept_when_changing_one_limit() -> None:
    client = FakeClient(_values(**{ig.PROBE_TARGET[0]: ig.encode_limits(50, 100)}))
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)
    await device.set_target(1, 90)
    assert client.writes[-1][1] == ig.encode_limits(50, 90)
    await device.set_low(1, 60)
    assert client.writes[-1][1] == ig.encode_limits(60, 100)
    await device.set_low(1, None)
    assert client.writes[-1][1] == ig.encode_limits(None, 100)
    await device.set_target(1, None)
    assert client.writes[-1][1] == ig.encode_limits(None, None)
    with pytest.raises(ig.IGrillError):
        await device.set_low(2, 20)


async def test_acknowledge_sets_and_clears_the_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ig, "ACK_DELAY", 0)
    client = FakeClient(_values(**{ig.TEMPERATURE_UNIT: bytes([1, 0, 0, 0])}))
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)
    await device.acknowledge()
    assert client.writes[-2:] == [
        (ig.TEMPERATURE_UNIT, bytes([1, 0, 1, 0])),
        (ig.TEMPERATURE_UNIT, bytes([1, 0, 0, 0])),
    ]


@pytest.mark.parametrize(("flag", "unit"), [(0x80, 1), (0x00, 0)])
async def test_acknowledge_keeps_the_displayed_unit_on_v202(
    monkeypatch: pytest.MonkeyPatch, flag: int, unit: int
) -> None:
    monkeypatch.setattr(ig, "ACK_DELAY", 0)
    values = _values(**{ig.TEMPERATURE_UNIT: bytes.fromhex("000a000002")})
    for uuid in ig.PROBE_TEMPERATURE:
        values[uuid] = bytes([0x15, 0x00, flag])
    client = FakeClient(values, "ada7590f-2e6d-469e-8f7b-1822b386a5e9")
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)
    await device.acknowledge()
    # Byte 0 switches the unit, and the v202 can report it wrongly there.
    assert client.writes[-2:] == [
        (ig.TEMPERATURE_UNIT, bytes([unit, 0x0A, 1, 0, 2])),
        (ig.TEMPERATURE_UNIT, bytes([unit, 0x0A, 0, 0, 2])),
    ]


async def test_set_limits_replaces_both_in_one_write() -> None:
    client = FakeClient(_values(**{ig.PROBE_TARGET[0]: ig.encode_limits(50, 60)}))
    device = ig.IGrillDevice(MagicMock(address="AA:BB"))
    await device.connect(client)
    before = len(client.writes)
    await device.set_limits(1, 70, 90)
    assert client.writes[before:] == [(ig.PROBE_TARGET[0], ig.encode_limits(70, 90))]
    await device.set_limits(1, None, 40)
    assert client.writes[-1][1] == ig.encode_limits(None, 40)
