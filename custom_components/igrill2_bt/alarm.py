"""Alarm state of one probe, worked out from its reading and limits."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ProbeAlarm:
    """Remembers whether the range was reached and whether the alarm was acknowledged.

    Only fed with real readings, so a dropped Bluetooth link changes nothing.
    """

    # "reached", "above" or "below"; None when there is no alarm.
    reason: str | None = None
    acknowledged: bool = False
    # Food starts out colder than the range, so "below" only counts once the
    # probe has been up to the lower limit.
    _armed: bool = False
    _limits: tuple[int | None, int | None] = (None, None)

    def update(self, temp: int | None, low: int | None, target: int | None) -> None:
        if temp is None or (low, target) != self._limits:
            # Unplugged or new limits: start over.
            self._limits = (low, target)
            self._armed = False
            self.reason = None
            self.acknowledged = False
        reason = self._evaluate(temp, low, target)
        if reason != self.reason:
            self.reason = reason
            self.acknowledged = False

    def _evaluate(self, temp: int | None, low: int | None, target: int | None) -> str | None:
        if temp is None or target is None:
            return None
        if low is None:
            return "reached" if temp >= target else None
        if temp >= low:
            self._armed = True
        if temp > target:
            return "above"
        return "below" if temp < low and self._armed else None
