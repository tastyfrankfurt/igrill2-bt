"""Alarm logic for fixed targets and ranges."""

from __future__ import annotations

from custom_components.igrill2_bt.alarm import ProbeAlarm


def _run(low: int | None, target: int | None, temps: list[int | None]) -> list[str | None]:
    alarm = ProbeAlarm()
    reasons = []
    for temp in temps:
        alarm.update(temp, low, target)
        reasons.append(alarm.reason)
    return reasons


def test_fixed_target() -> None:
    assert _run(None, 40, [39, 40, 41]) == [None, "reached", "reached"]


def test_no_target_no_alarm() -> None:
    assert _run(None, None, [20, 200]) == [None, None]


def test_cold_food_does_not_alarm_until_it_has_reached_the_range() -> None:
    assert _run(50, 100, [5, 49, 50, 49, 100, 101]) == [None, None, None, "below", None, "above"]


def test_above_alarms_without_having_been_in_range() -> None:
    assert _run(50, 100, [5, 120, 40]) == [None, "above", "below"]


def test_unplugging_and_new_limits_start_over() -> None:
    assert _run(50, 100, [60, 40, None, 5]) == [None, "below", None, None]
    alarm = ProbeAlarm()
    alarm.update(60, 50, 100)
    alarm.update(60, 70, 100)
    assert alarm.reason is None


def test_acknowledged_until_the_alarm_ends() -> None:
    alarm = ProbeAlarm()
    alarm.update(40, None, 40)
    alarm.acknowledged = True
    alarm.update(41, None, 40)
    assert alarm.acknowledged
    alarm.update(39, None, 40)
    assert not alarm.acknowledged
    alarm.update(40, None, 40)
    assert (alarm.reason, alarm.acknowledged) == ("reached", False)
    alarm.acknowledged = True
    alarm.update(60, None, 50)
    assert (alarm.reason, alarm.acknowledged) == ("reached", False)
