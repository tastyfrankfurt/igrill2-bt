"""Alarm logic for fixed targets and ranges."""

from __future__ import annotations

from unittest.mock import MagicMock

from custom_components.igrill2_bt.binary_sensor import IGrillAlarmSensor
from custom_components.igrill2_bt.igrill_device import IGrillData


def _run(low: int | None, target: int, temps: list[int]) -> list[str | None]:
    def data(temp: int) -> IGrillData:
        return IGrillData("iGrill 2", None, True, None, [temp], [target], [low])

    coordinator = MagicMock(data=data(temps[0]))
    coordinator.entry.data = {"address": "AA:BB"}
    sensor = IGrillAlarmSensor(coordinator, 1)
    reasons = []
    for temp in temps:
        coordinator.data = data(temp)
        sensor._evaluate()
        reasons.append(sensor.extra_state_attributes["reason"])
    return reasons


def test_fixed_target() -> None:
    assert _run(None, 40, [39, 40, 41]) == [None, "reached", "reached"]


def test_range_alarms_outside_both_limits() -> None:
    assert _run(50, 100, [24, 50, 100, 101, 49]) == ["below", None, None, "above", "below"]
