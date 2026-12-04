"""Interval arithmetic on aware datetimes: union, intersection, subtraction, buffers.

An `Interval` is half-open, [start, end): a lesson from 10:00 to 11:00 and one from
11:00 to 12:00 do not overlap. An `IntervalSet` is always normalized: sorted, without
overlaps and without touching neighbours, so two sets with the same time are equal.

The slot engine (app/domain/slots.py) is built on these operations; their algebraic
properties are checked with Hypothesis (tests/domain/test_intervals.py).
"""

from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True, order=True)
class Interval:
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("Intervals use aware datetimes")
        if self.end <= self.start:
            raise ValueError("An interval must end after it starts")

    @property
    def duration(self) -> timedelta:
        return self.end - self.start

    def overlaps(self, other: "Interval") -> bool:
        return self.start < other.end and other.start < self.end

    def contains(self, other: "Interval") -> bool:
        return self.start <= other.start and other.end <= self.end

    def expand(
        self, before: timedelta = timedelta(0), after: timedelta = timedelta(0)
    ) -> "Interval":
        return Interval(self.start - before, self.end + after)


class IntervalSet:
    """A set of moments in time, kept as sorted disjoint intervals."""

    __slots__ = ("_intervals", "_starts")

    def __init__(self, intervals: Iterable[Interval] = ()) -> None:
        self._intervals = _merge(sorted(intervals))
        self._starts = [interval.start for interval in self._intervals]

    @classmethod
    def _normalized(cls, intervals: list[Interval]) -> "IntervalSet":
        """Wrap intervals that are already sorted and disjoint."""
        result = cls.__new__(cls)
        result._intervals = tuple(intervals)
        result._starts = [interval.start for interval in intervals]
        return result

    @property
    def intervals(self) -> tuple[Interval, ...]:
        return self._intervals

    def __iter__(self) -> Iterator[Interval]:
        return iter(self._intervals)

    def __len__(self) -> int:
        return len(self._intervals)

    def __bool__(self) -> bool:
        return bool(self._intervals)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, IntervalSet) and self._intervals == other._intervals

    def __hash__(self) -> int:
        return hash(self._intervals)

    def __repr__(self) -> str:
        return f"IntervalSet({list(self._intervals)!r})"

    @property
    def total(self) -> timedelta:
        return sum((interval.duration for interval in self._intervals), timedelta(0))

    def __or__(self, other: "IntervalSet") -> "IntervalSet":
        return IntervalSet((*self._intervals, *other._intervals))

    def __and__(self, other: "IntervalSet") -> "IntervalSet":
        result = []
        mine, theirs = self._intervals, other._intervals
        i = j = 0
        while i < len(mine) and j < len(theirs):
            start = max(mine[i].start, theirs[j].start)
            end = min(mine[i].end, theirs[j].end)
            if start < end:
                result.append(Interval(start, end))
            # Move past whichever interval ends first.
            if mine[i].end <= theirs[j].end:
                i += 1
            else:
                j += 1
        return IntervalSet._normalized(result)

    def __sub__(self, other: "IntervalSet") -> "IntervalSet":
        result = []
        cuts = other._intervals
        j = 0
        for interval in self._intervals:
            start = interval.start
            # Cuts that end before this interval cannot touch it or anything after it.
            while j < len(cuts) and cuts[j].end <= start:
                j += 1
            k = j
            while k < len(cuts) and cuts[k].start < interval.end:
                if cuts[k].start > start:
                    result.append(Interval(start, cuts[k].start))
                start = max(start, cuts[k].end)
                k += 1
            if start < interval.end:
                result.append(Interval(start, interval.end))
        return IntervalSet._normalized(result)

    def expand(
        self, before: timedelta = timedelta(0), after: timedelta = timedelta(0)
    ) -> "IntervalSet":
        """Every interval widened: busy time plus a buffer around it."""
        return IntervalSet(interval.expand(before, after) for interval in self._intervals)

    def clip(self, window: Interval) -> "IntervalSet":
        return self & IntervalSet._normalized([window])

    def complement(self, window: Interval) -> "IntervalSet":
        """Time in the window that is not in the set."""
        return IntervalSet._normalized([window]) - self

    def _around(self, moment: datetime) -> int:
        """Index of the last interval that starts at or before `moment`, or -1."""
        return bisect_right(self._starts, moment) - 1

    def covers(self, interval: Interval) -> bool:
        """The whole interval lies in one interval of the set."""
        index = self._around(interval.start)
        return index >= 0 and self._intervals[index].contains(interval)

    def overlaps(self, interval: Interval) -> bool:
        # Only the last interval starting before `interval.end` can reach into it.
        index = bisect_left(self._starts, interval.end) - 1
        return index >= 0 and self._intervals[index].end > interval.start


def _merge(intervals: list[Interval]) -> tuple[Interval, ...]:
    """Sorted intervals → disjoint ones; overlapping or touching intervals become one."""
    merged: list[Interval] = []
    for interval in intervals:
        if merged and interval.start <= merged[-1].end:
            if interval.end > merged[-1].end:
                merged[-1] = Interval(merged[-1].start, interval.end)
        else:
            merged.append(interval)
    return tuple(merged)
