"""Independent architecture/QA oracles for period semantics and metric scope."""

import math
from datetime import date, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from ria_pipeline.analytics import Observation, calculate_research


def session_dates(first: date, last: date) -> list[date]:
    result = []
    while first <= last:
        if first.weekday() < 5:
            result.append(first)
        first += timedelta(days=1)
    return result


def fixture_rows(days: list[date], changes: list[Decimal] | None = None) -> list[Observation]:
    values = changes if changes is not None else [Decimal(0)] * (len(days) - 1)
    wealth = Decimal(100)
    rows = [Observation(days[0], wealth, None, wealth)]
    with localcontext() as context:
        context.prec = 50
        for day, change in zip(days[1:], values, strict=True):
            wealth *= 1 + change
            rows.append(Observation(day, wealth, change, wealth))
    return rows


@pytest.mark.parametrize("extend_calendar", [False, True])
@pytest.mark.parametrize(
    ("first", "as_of", "following", "kind"),
    [
        (date(2026, 9, 30), date(2026, 10, 30), date(2026, 11, 2), "monthly"),
        (date(2021, 12, 31), date(2022, 12, 30), date(2023, 1, 2), "calendar_year"),
    ],
)
def test_last_trading_friday_completes_period_ending_on_weekend(
    first: date, as_of: date, following: date, kind: str, extend_calendar: bool
) -> None:
    """Civil Saturday/Sunday does not make a complete weekday period partial."""
    calendar = session_dates(first, following if extend_calendar else as_of)
    rows = fixture_rows([day for day in calendar if day <= as_of])
    result = calculate_research(
        rows,
        {day: Decimal(0) for day in calendar},
        None,
        as_of=as_of,
        inception_date=first,
        calendar=calendar,
    )
    period = result["series"][kind][-1]
    assert period["end_date"] == as_of.isoformat()
    assert period["status"] == "available"
    assert Decimal(period["total_return"]) == 0
    assert period["partial"] is False


def test_midmonth_source_edge_remains_partial() -> None:
    calendar = session_dates(date(2026, 10, 30), date(2026, 11, 20))
    rows = fixture_rows(calendar)
    result = calculate_research(
        rows,
        {day: Decimal(0) for day in calendar},
        None,
        as_of=calendar[-1],
        inception_date=calendar[0],
        calendar=calendar,
    )
    assert result["series"]["monthly"][-1]["partial"] is True


def test_raw_beta_r_squared_and_excess_alpha_are_distinct_regressions() -> None:
    days = session_dates(date(2026, 11, 2), date(2026, 11, 6))
    rows = fixture_rows(days, list(map(Decimal, [".0031", ".0061", "-.0009", ".0021"])))
    benchmark = fixture_rows(days, list(map(Decimal, [".002", ".004", "0", ".002"])))
    with localcontext() as context:
        context.prec = 50
        risk_free = {
            day: (1 + daily) ** 252 - 1
            for day, daily in zip(
                days[1:], list(map(Decimal, [".001", ".002", ".001", ".002"])), strict=True
            )
        }
    result = calculate_research(
        rows,
        risk_free,
        benchmark,
        as_of=days[-1],
        inception_date=days[0],
        calendar=days,
        minimum_observations=2,
    )
    # Raw centered dot products: xy=.000014, yy=.000008, xx=.000025.
    # Raw beta=1.75 and R²=.98; excess-return beta=2 and intercept=.0001/day.
    metrics = result["metrics"]
    assert float(metrics["beta"]["value"]) == pytest.approx(1.75, abs=1e-13)
    assert float(metrics["r_squared"]["value"]) == pytest.approx(0.98, abs=1e-13)
    assert float(metrics["jensens_alpha"]["value"]) == pytest.approx(0.0252, abs=1e-11)


def test_rolling_window_minimum_is_distinct_from_summary_minimum() -> None:
    days = session_dates(date(2026, 1, 2), date(2026, 4, 30))[:64]
    rows = fixture_rows(days, list(map(Decimal, [".01", "-.01", ".02"] * 21)))
    result = calculate_research(
        rows,
        {day: Decimal(0) for day in days},
        None,
        as_of=days[-1],
        inception_date=days[0],
        calendar=days,
        rolling_windows=(63, 126, 252),
    )
    assert result["metrics"]["volatility"]["reason"] == "insufficient_history"
    assert len(result["series"]["rolling"]) == 1
    point = result["series"]["rolling"][0]
    # Pattern mean=1/150; sum squared deviations per triple=7/15000.
    expected_variance = Fraction(21 * 7, 15000 * 62)
    assert point["window"] == 63
    assert float(point["volatility"]) == pytest.approx(
        math.sqrt(float(expected_variance * 252)), rel=1e-12
    )


def test_old_gap_does_not_poison_independent_recent_period() -> None:
    calendar = session_dates(date(2026, 9, 1), date(2026, 11, 20))
    rows = [row for row in fixture_rows(calendar) if row.date != date(2026, 9, 15)]
    result = calculate_research(
        rows,
        {day: Decimal(0) for day in calendar},
        None,
        as_of=calendar[-1],
        inception_date=calendar[0],
        calendar=calendar,
        minimum_observations=2,
    )
    assert result["metrics"]["volatility"]["reason"] == "missing_observations"
    assert result["metrics"]["mtd"]["status"] == "available"
    assert Decimal(result["metrics"]["mtd"]["value"]) == 0
