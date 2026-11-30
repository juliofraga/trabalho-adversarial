from __future__ import annotations

import pytest
from glpi_adversarial.rate_limit import RequestPacer

class FakeTime:
    """Simula a passagem do tempo sem aguardar de verdade."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_first_call_does_not_wait() -> None:
    fake = FakeTime()
    pacer = RequestPacer(
        1.0,
        clock=fake.clock,
        sleeper=fake.sleep,
    )

    result = pacer.wait_turn()

    assert result == 0.0
    assert fake.sleeps == []


def test_second_call_waits_full_interval() -> None:
    fake = FakeTime()
    pacer = RequestPacer(
        1.0,
        clock=fake.clock,
        sleeper=fake.sleep,
    )

    pacer.wait_turn()
    result = pacer.wait_turn()

    assert result == pytest.approx(1.0)
    assert fake.sleeps == [pytest.approx(1.0)]


def test_waits_only_remaining_interval() -> None:
    fake = FakeTime()
    pacer = RequestPacer(
        1.0,
        clock=fake.clock,
        sleeper=fake.sleep,
    )

    pacer.wait_turn()
    fake.advance(0.4)

    result = pacer.wait_turn()

    assert result == pytest.approx(0.6)
    assert fake.sleeps == [pytest.approx(0.6)]


def test_does_not_wait_when_interval_has_elapsed() -> None:
    fake = FakeTime()
    pacer = RequestPacer(
        1.0,
        clock=fake.clock,
        sleeper=fake.sleep,
    )

    pacer.wait_turn()
    fake.advance(1.5)

    result = pacer.wait_turn()

    assert result == 0.0
    assert fake.sleeps == []


def test_zero_interval_never_waits() -> None:
    fake = FakeTime()
    pacer = RequestPacer(
        0.0,
        clock=fake.clock,
        sleeper=fake.sleep,
    )

    pacer.wait_turn()
    result = pacer.wait_turn()

    assert result == 0.0
    assert fake.sleeps == []

def test_invalid_interval_raises_value_error() -> None:
    with pytest.raises(ValueError):
        RequestPacer(-1.0)
