"""Interval arithmetic: examples first, then the algebra checked by Hypothesis."""

from datetime import UTC, datetime, timedelta
from itertools import pairwise

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.intervals import Interval, IntervalSet

BASE = datetime(2026, 12, 7, tzinfo=UTC)


def at(minutes: int) -> datetime:
    return BASE + timedelta(minutes=minutes)


def iv(start: int, end: int) -> Interval:
    return Interval(at(start), at(end))


def ivs(*pairs: tuple[int, int]) -> IntervalSet:
    return IntervalSet(iv(start, end) for start, end in pairs)


def minutes_in(interval_set: IntervalSet) -> set[int]:
    """Each minute of the set, as a plain set: the reference model for the properties."""
    return {
        minute
        for interval in interval_set
        for minute in range(
            int((interval.start - BASE) / timedelta(minutes=1)),
            int((interval.end - BASE) / timedelta(minutes=1)),
        )
    }


class TestInterval:
    def test_needs_aware_datetimes(self) -> None:
        with pytest.raises(ValueError, match="aware"):
            Interval(datetime(2026, 12, 7), datetime(2026, 12, 8))

    @pytest.mark.parametrize("end", [0, -10])
    def test_must_not_be_empty(self, end: int) -> None:
        with pytest.raises(ValueError, match="end after"):
            iv(0, end)

    def test_half_open_neighbours_do_not_overlap(self) -> None:
        assert not iv(0, 60).overlaps(iv(60, 120))
        assert iv(0, 61).overlaps(iv(60, 120))

    def test_contains_and_expand(self) -> None:
        assert iv(0, 120).contains(iv(0, 120))
        assert not iv(0, 120).contains(iv(-1, 60))
        assert iv(60, 90).expand(timedelta(minutes=15), timedelta(minutes=30)) == iv(45, 120)
        assert iv(0, 90).duration == timedelta(minutes=90)


class TestIntervalSet:
    def test_normalizes_overlapping_and_touching(self) -> None:
        assert ivs((60, 120), (0, 30), (30, 45), (100, 150)).intervals == (
            iv(0, 45),
            iv(60, 150),
        )
        assert ivs((0, 100), (10, 20)).intervals == (iv(0, 100),)

    def test_empty(self) -> None:
        empty = IntervalSet()
        assert not empty
        assert len(empty) == 0
        assert empty.total == timedelta(0)
        assert not empty.overlaps(iv(0, 10))
        assert not empty.covers(iv(0, 10))

    def test_union_intersection_difference(self) -> None:
        a = ivs((0, 60), (120, 180))
        b = ivs((30, 150))
        assert (a | b) == ivs((0, 180))
        assert (a & b) == ivs((30, 60), (120, 150))
        assert (a - b) == ivs((0, 30), (150, 180))
        assert (b - a) == ivs((60, 120))

    def test_difference_splits_an_interval(self) -> None:
        assert ivs((0, 100)) - ivs((10, 20), (30, 40), (90, 200)) == ivs(
            (0, 10), (20, 30), (40, 90)
        )

    def test_expand_merges_what_now_touches(self) -> None:
        busy = ivs((0, 60), (90, 120))
        assert busy.expand(after=timedelta(minutes=30)) == ivs((0, 150))
        assert busy.expand(before=timedelta(minutes=10)) == ivs((-10, 60), (80, 120))

    def test_clip_and_complement(self) -> None:
        busy = ivs((-30, 30), (100, 200))
        assert busy.clip(iv(0, 150)) == ivs((0, 30), (100, 150))
        assert busy.complement(iv(0, 150)) == ivs((30, 100))

    def test_covers_and_overlaps(self) -> None:
        free = ivs((0, 60), (120, 240))
        assert free.covers(iv(120, 180))
        assert free.covers(iv(0, 60))
        assert not free.covers(iv(30, 150))
        assert not free.covers(iv(-10, 10))
        assert free.overlaps(iv(50, 70))
        assert not free.overlaps(iv(60, 120))
        assert not free.overlaps(iv(240, 300))
        assert not free.overlaps(iv(-60, 0))

    def test_total_equality_and_hash(self) -> None:
        a = ivs((0, 30), (60, 90))
        assert a.total == timedelta(minutes=60)
        assert a == ivs((60, 90), (0, 30))
        assert hash(a) == hash(ivs((60, 90), (0, 30)))
        assert a != "not a set"
        assert "IntervalSet" in repr(a)


# Property-based tests: an interval set behaves exactly like the set of minutes it covers.

pairs = st.tuples(st.integers(-300, 300), st.integers(1, 120)).map(
    lambda pair: iv(pair[0], pair[0] + pair[1])
)
sets = st.lists(pairs, max_size=8).map(IntervalSet)


def is_normalized(interval_set: IntervalSet) -> bool:
    items = interval_set.intervals
    return all(left.end < right.start for left, right in pairwise(items))


@given(sets, sets)
def test_operations_match_the_minute_model(a: IntervalSet, b: IntervalSet) -> None:
    assert minutes_in(a | b) == minutes_in(a) | minutes_in(b)
    assert minutes_in(a & b) == minutes_in(a) & minutes_in(b)
    assert minutes_in(a - b) == minutes_in(a) - minutes_in(b)


@given(sets, sets)
def test_results_are_always_normalized(a: IntervalSet, b: IntervalSet) -> None:
    for result in (a | b, a & b, a - b, a.expand(timedelta(minutes=5), timedelta(minutes=7))):
        assert is_normalized(result)


@given(sets, sets, sets)
def test_union_and_intersection_laws(a: IntervalSet, b: IntervalSet, c: IntervalSet) -> None:
    assert a | b == b | a
    assert a & b == b & a
    assert (a | b) | c == a | (b | c)
    assert a & (b | c) == (a & b) | (a & c)
    assert (a - b) & b == IntervalSet()
    assert (a - b) | (a & b) == a


@given(sets, pairs)
def test_complement_splits_the_window(a: IntervalSet, window: Interval) -> None:
    inside = a.clip(window)
    outside = a.complement(window)
    assert inside & outside == IntervalSet()
    assert inside | outside == IntervalSet([window])
    assert inside.total + outside.total == window.duration


@given(sets, pairs)
def test_covers_and_overlaps_match_the_minute_model(a: IntervalSet, probe: Interval) -> None:
    minutes = minutes_in(a)
    probe_minutes = minutes_in(IntervalSet([probe]))
    assert a.overlaps(probe) is bool(minutes & probe_minutes)
    # Covering by one interval: normalized sets have gaps between intervals, so a probe
    # inside the set's minutes is inside one interval.
    assert a.covers(probe) is (probe_minutes <= minutes)


@given(sets, st.integers(0, 60), st.integers(0, 60))
def test_expand_only_grows(a: IntervalSet, before: int, after: int) -> None:
    grown = a.expand(timedelta(minutes=before), timedelta(minutes=after))
    assert minutes_in(a) <= minutes_in(grown)
    assert grown.total <= a.total + timedelta(minutes=(before + after) * len(a))
