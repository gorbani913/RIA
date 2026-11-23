"""Independent deterministic financial oracles; every fixture is fabricated."""

import json
import math
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal, localcontext

import pytest

from ria_pipeline.analytics import Observation, calculate_research

D = Decimal


def weekdays(first: date, last: date) -> list[date]:
    result = []
    while first <= last:
        if first.weekday() < 5:
            result.append(first)
        first += timedelta(days=1)
    return result


def observations(returns: list[str], days: list[date] | None = None) -> list[Observation]:
    """Small synthetic total-return price fixtures; initial index is exactly100."""
    days = days or weekdays(date(2026, 11, 2), date(2026, 12, 31))[: len(returns) + 1]
    wealth = D(100)
    rows = [Observation(days[0], wealth, None, wealth)]
    with localcontext() as context:
        context.prec = 40
        for day, value in zip(days[1:], returns, strict=True):
            change = D(value)
            wealth *= 1 + change
            rows.append(Observation(day, wealth, change, wealth))
    return rows


def research(
    values: list[str] | None = None,
    benchmark: list[str] | None = None,
    **kwargs,
):
    rows = observations(values or ["0.01", "0.02", "-0.01", "0"])
    days = [row.date for row in rows]
    return calculate_research(
        rows,
        {day: D(0) for day in days},
        observations(benchmark, days) if benchmark is not None else None,
        as_of=days[-1],
        inception_date=days[0],
        calendar=days,
        minimum_observations=2,
        **kwargs,
    )


def value(result, name):
    metric = result["metrics"][name]
    assert metric["status"] == "available", metric
    assert metric["reason"] is None
    return float(metric["value"])


def test_hand_calculated_performance_and_risk_oracles():
    result = research(benchmark=["0.005", "0.01", "-0.005", "0"])
    # Four daily returns: mean .005 and sum of squared deviations .0005.
    # Sample variance .0005/3=1/6000. Downside RMS uses all four days.
    assert D(result["metrics"]["since_inception_return"]["value"]) == D("0.019898")
    assert value(result, "volatility") == pytest.approx(math.sqrt(0.042), rel=1e-13)
    assert value(result, "sharpe_ratio") == pytest.approx(0.005 * math.sqrt(1512000))
    assert value(result, "downside_deviation") == pytest.approx(0.005 * math.sqrt(252))
    assert value(result, "sortino_ratio") == pytest.approx(math.sqrt(252))
    assert value(result, "max_drawdown") == pytest.approx(-0.01)
    # Losses[-.02,-.01,0,.01], 95th-percentile linear rank2.85 -> .0085.
    assert value(result, "value_at_risk_95") == pytest.approx(0.0085)
    assert value(result, "expected_shortfall_95") == pytest.approx(0.01)


def test_hand_calculated_regression_and_active_risk_oracles():
    result = research(benchmark=["0.005", "0.01", "-0.005", "0"])
    assert value(result, "beta") == pytest.approx(2)
    assert value(result, "correlation") == pytest.approx(1)
    assert value(result, "r_squared") == pytest.approx(1)
    assert value(result, "jensens_alpha") == pytest.approx(0, abs=1e-12)
    assert value(result, "tracking_error") == pytest.approx(math.sqrt(0.042) / 2)
    assert value(result, "information_ratio") == pytest.approx(0.005 * math.sqrt(1512000))
    assert value(result, "excess_return") == pytest.approx(0.00992325)
    assert value(result, "relative_wealth") == pytest.approx(1.019898 / 1.00997475)
    assert value(result, "relative_max_drawdown") == pytest.approx(0.99 / 0.995 - 1)


def test_capture_uses_geometric_eligible_daily_returns():
    result = research(benchmark=["0.005", "0.01", "-0.005", "0"])
    # Two up days annualize their2-day growth over126 two-day blocks.
    up = (1.0302**126 - 1) / (1.01505**126 - 1)
    down = (0.99**252 - 1) / (0.995**252 - 1)
    assert value(result, "upside_capture") == pytest.approx(up, rel=1e-12)
    assert value(result, "downside_capture") == pytest.approx(down, rel=1e-12)
    assert result["metrics"]["upside_capture"]["observations"] == 2
    assert result["metrics"]["downside_capture"]["observations"] == 1


def test_relative_drawdown_includes_initial_relative_wealth():
    result = research(["0.1", "-0.1"], ["0.2", "-0.05"])
    assert value(result, "relative_wealth") == pytest.approx(0.99 / 1.14)
    assert value(result, "relative_max_drawdown") == pytest.approx(0.99 / 1.14 - 1)
    # It is not asset maxDD minus benchmark maxDD(-.10 - -.05).
    assert value(result, "relative_max_drawdown") != pytest.approx(-0.05)


def test_drawdown_includes_initial_wealth_before_first_loss():
    result = research(["-0.1", "0.05"])
    assert value(result, "max_drawdown") == pytest.approx(-0.1)


def test_zero_volatility_is_valid_but_undefined_ratios_are_unavailable():
    result = research(["0.01"] * 4, ["0.01"] * 4)
    assert value(result, "volatility") == 0
    for name, reason in {
        "sharpe_ratio": "zero_excess_volatility",
        "sortino_ratio": "zero_downside_deviation",
        "beta": "zero_benchmark_variance",
        "r_squared": "zero_variance",
        "correlation": "zero_variance",
        "information_ratio": "zero_tracking_error",
        "downside_capture": "no_eligible_benchmark_periods",
    }.items():
        metric = result["metrics"][name]
        assert metric["value"] is None
        assert metric["status"] == "unavailable"
        assert metric["reason"] == reason
    assert value(result, "tracking_error") == 0
    assert value(result, "relative_wealth") == 1


def test_constant_active_return_has_zero_tracking_error_and_unavailable_ir():
    result = research(["0.02", "0.03", "0", "0.01"], ["0.01", "0.02", "-0.01", "0"])
    assert value(result, "beta") == pytest.approx(1)
    assert value(result, "r_squared") == pytest.approx(1)
    assert value(result, "tracking_error") == 0
    assert result["metrics"]["information_ratio"]["reason"] == "zero_tracking_error"
    assert value(result, "jensens_alpha") == pytest.approx(2.52)


def test_risk_free_is_effective_daily_and_jensen_regresses_excess_returns():
    rows = observations(["0.0031", "0.0061", "-0.0009", "0.0021"])
    benchmark = observations(["0.002", "0.004", "0", "0.002"])
    # Benchmark excess returns[.001,.002,-.001,0], asset excess=2*b+.0001.
    with localcontext() as context:
        context.prec = 45
        rf = {
            row.date: (1 + rate) ** 252 - 1
            for row, rate in zip(
                rows[1:], [D(".001"), D(".002"), D(".001"), D(".002")], strict=True
            )
        }
    result = calculate_research(
        rows,
        rf,
        benchmark,
        as_of=rows[-1].date,
        inception_date=rows[0].date,
        calendar=[row.date for row in rows],
        minimum_observations=2,
    )
    assert value(result, "jensens_alpha") == pytest.approx(0.0252, abs=1e-11)


def test_missing_risk_free_is_never_zero_filled():
    rows = observations(["0.01", "0.02", "-0.01", "0"])
    rf = {row.date: D(0) for row in rows}
    del rf[rows[2].date]
    result = calculate_research(
        rows,
        rf,
        observations(["0.005", "0.01", "-0.005", "0"]),
        as_of=rows[-1].date,
        inception_date=rows[0].date,
        calendar=[row.date for row in rows],
        minimum_observations=2,
    )
    for name in ("sharpe_ratio", "sortino_ratio", "downside_deviation", "jensens_alpha"):
        assert result["metrics"][name]["reason"] == "risk_free_unavailable"
        assert result["metrics"][name]["value"] is None
    assert value(result, "volatility") > 0
    assert value(result, "beta") == pytest.approx(2)
    assert result["coverage"]["risk_free_complete"] is False


def test_missing_benchmark_assignment_is_explicit():
    result = research()
    for name in ("beta", "r_squared", "jensens_alpha", "relative_wealth"):
        assert result["metrics"][name]["value"] is None
        assert result["metrics"][name]["reason"] == "benchmark_unavailable"


def test_benchmark_misalignment_does_not_silently_shorten_the_window():
    rows = observations(["0.01", "0.02", "-0.01", "0"])
    benchmark = observations(["0.005", "0.01", "-0.005", "0"])
    del benchmark[2]
    result = calculate_research(
        rows,
        {row.date: D(0) for row in rows},
        benchmark,
        as_of=rows[-1].date,
        inception_date=rows[0].date,
        calendar=[row.date for row in rows],
        minimum_observations=2,
    )
    assert result["metrics"]["beta"]["reason"] == "benchmark_misalignment"
    assert result["metrics"]["relative_wealth"]["value"] is None
    assert value(result, "volatility") > 0


def test_calendar_gap_invalidates_returns_and_risk_without_compression():
    original = observations(["0.01", "0.02", "-0.01", "0"])
    rows = original[:2] + original[3:]
    result = calculate_research(
        rows,
        {row.date: D(0) for row in original},
        None,
        as_of=original[-1].date,
        inception_date=rows[0].date,
        calendar=[row.date for row in original],
        minimum_observations=2,
        rolling_windows=(2,),
    )
    for name in ("since_inception_return", "volatility", "max_drawdown"):
        assert result["metrics"][name]["reason"] == "missing_observations"
        assert result["metrics"][name]["value"] is None
    assert result["series"]["daily"][2]["price_return"] is None
    assert all(point["volatility"] is None for point in result["series"]["rolling"])


def test_missing_noninitial_return_is_unavailable():
    rows = observations(["0.01", "0.02", "-0.01", "0"])
    rows[2] = replace(rows[2], total_return=None)
    result = calculate_research(
        rows,
        {row.date: D(0) for row in rows},
        None,
        as_of=rows[-1].date,
        inception_date=rows[0].date,
        calendar=[row.date for row in rows],
        minimum_observations=2,
    )
    assert result["metrics"]["volatility"]["reason"] == "missing_observations"
    assert result["metrics"]["since_inception_return"]["value"] is None


def test_summary_risk_default_minimum_is_252_observations():
    rows = observations(["0.01", "0.02", "-0.01", "0"])
    result = calculate_research(
        rows,
        {row.date: D(0) for row in rows},
        None,
        as_of=rows[-1].date,
        inception_date=rows[0].date,
        calendar=[row.date for row in rows],
    )
    assert result["metrics"]["volatility"]["reason"] == "insufficient_history"
    assert result["metrics"]["sharpe_ratio"]["value"] is None
    assert value(result, "since_inception_return") == pytest.approx(0.019898)


def test_strict_ten_year_window_and_calendar_period_boundaries():
    days = weekdays(date(2016, 11, 21), date(2026, 11, 20))
    rows = observations(["0.001"] * (len(days) - 1), days)
    result = calculate_research(
        rows,
        {day: D(0) for day in days},
        None,
        as_of=days[-1],
        inception_date=days[0],
        calendar=days,
    )
    assert result["metrics"]["trailing_10y_annualized"]["reason"] == "insufficient_history"
    assert value(result, "mtd") == pytest.approx(float(D("1.001") ** 15 - 1))
    assert value(result, "qtd") == pytest.approx(float(D("1.001") ** 37 - 1))
    assert value(result, "trailing_1m") == pytest.approx(float(D("1.001") ** 23 - 1))
    assert result["metrics"]["trailing_1m"]["start_date"] == "2026-10-20"
    assert result["series"]["weekly"][-1]["partial"] is False
    assert float(result["series"]["weekly"][-1]["total_return"]) == pytest.approx(1.001**5 - 1)
    assert result["series"]["monthly"][0]["partial"] is True
    assert result["series"]["monthly"][-1]["partial"] is True
    assert result["series"]["calendar_year"][0]["partial"] is True
    assert result["series"]["calendar_year"][1]["partial"] is False
    assert result["series"]["calendar_year"][-1]["partial"] is True
    # Exactly1year under the chosen ACT/365.25 convention is disclosed in metadata.
    start = date.fromisoformat(result["metrics"]["trailing_3y_annualized"]["start_date"])
    years = (days[-1] - start).days / 365.25
    count = result["metrics"]["trailing_3y_annualized"]["observations"]
    assert value(result, "trailing_3y_annualized") == pytest.approx(1.001 ** (count / years) - 1)


def test_cash_distribution_preparation_keeps_price_and_total_return_distinct():
    days = [date(2026, 11, 2), date(2026, 11, 3)]
    # Close falls100->99; cash distribution2 gives total growth(99+2)/100=1.01.
    rows = [
        Observation(days[0], D(100), None, D(100)),
        Observation(days[1], D(99), D(".01"), D(101)),
    ]
    result = calculate_research(
        rows,
        {day: D(0) for day in days},
        None,
        as_of=days[-1],
        inception_date=days[0],
        calendar=days,
    )
    assert D(result["metrics"]["daily_price_return"]["value"]) == D("-.01")
    assert D(result["metrics"]["daily_total_return"]["value"]) == D(".01")
    assert value(result, "since_inception_return") == pytest.approx(0.01)


def test_rolling_uses_full_windows_and_matches_hand_calculated_statistics():
    result = research(benchmark=["0.005", "0.01", "-0.005", "0"], rolling_windows=(2, 4))
    rolling = result["series"]["rolling"]
    assert len(rolling) == 4
    full = [point for point in rolling if point["window"] == 4][0]
    assert float(full["volatility"]) == pytest.approx(math.sqrt(0.042))
    assert float(full["beta"]) == pytest.approx(2)
    assert float(full["r_squared"]) == pytest.approx(1)
    assert D(full["total_return"]) == D(".019898")
    assert full["unavailable_reasons"] == {}


def test_constant_rolling_series_has_no_spurious_floating_variance():
    result = research(["0.01"] * 8, ["0.01"] * 8, rolling_windows=(2, 4))
    for point in result["series"]["rolling"]:
        assert float(point["volatility"]) == 0
        assert point["beta"] is None
        assert point["r_squared"] is None
        assert point["unavailable_reasons"]["beta"] == "zero_benchmark_variance"


@pytest.mark.parametrize("bad", [D("NaN"), D("Infinity"), D(0), D(-1)])
def test_invalid_prices_are_rejected_without_repair(bad):
    rows = observations(["0.01", "0.02"])
    rows[1] = replace(rows[1], close=bad)
    with pytest.raises(ValueError, match="Prices"):
        calculate_research(
            rows,
            {},
            None,
            as_of=rows[-1].date,
            inception_date=rows[0].date,
            calendar=[row.date for row in rows],
        )


def test_duplicate_dates_and_nontrading_observations_are_rejected():
    rows = observations(["0.01", "0.02"])
    days = [row.date for row in rows]
    with pytest.raises(ValueError, match="Duplicate"):
        calculate_research(
            rows + [rows[-1]], {}, None, as_of=days[-1], inception_date=days[0], calendar=days
        )
    rows[-1] = replace(rows[-1], date=date(2026, 11, 7))
    with pytest.raises(ValueError, match="outside the declared calendar"):
        calculate_research(
            rows, {}, None, as_of=rows[-1].date, inception_date=days[0], calendar=days
        )


def test_as_of_excludes_future_observations_and_is_deterministic():
    rows = observations(["0.01", "0.02", "-0.01", "0"])
    days = [row.date for row in rows]
    kwargs = dict(as_of=days[2], inception_date=days[0], calendar=days, minimum_observations=2)
    result = calculate_research(rows, {day: D(0) for day in days}, None, **kwargs)
    again = calculate_research(list(reversed(rows)), {day: D(0) for day in days}, None, **kwargs)
    assert result == again
    assert value(result, "since_inception_return") == pytest.approx(0.0302)
    assert len(result["series"]["daily"]) == 3
    json.dumps(result, allow_nan=False)


def test_missing_latest_session_is_not_silently_treated_as_current():
    rows = observations(["0.01", "0.02", "-0.01", "0"])
    days = [row.date for row in rows]
    result = calculate_research(
        rows[:-1],
        {day: D(0) for day in days},
        None,
        as_of=days[-1],
        inception_date=days[0],
        calendar=days,
        minimum_observations=2,
    )
    assert result["coverage"]["calendar_complete"] is False
    assert result["metrics"]["since_inception_return"]["reason"] == "missing_observations"


def test_empty_history_has_explicit_unavailable_metrics():
    result = calculate_research(
        [], {}, None, as_of=date(2026, 11, 20), inception_date=date(2026, 1, 1), calendar=[]
    )
    assert result["metrics"]["volatility"]["reason"] == "insufficient_history"
    assert all(metric["value"] is None for metric in result["metrics"].values())
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("bad", [D("NaN"), D("Infinity"), D("-1"), D("-1.01")])
def test_invalid_total_returns_are_rejected(bad):
    rows = observations(["0.01", "0.02"])
    rows[1] = replace(rows[1], total_return=bad)
    with pytest.raises(ValueError, match="Total returns"):
        calculate_research(
            rows,
            {},
            None,
            as_of=rows[-1].date,
            inception_date=rows[0].date,
            calendar=[row.date for row in rows],
        )


def test_future_risk_free_values_cannot_change_a_historical_snapshot():
    rows = observations(["0.01", "0.02", "-0.01", "0"])
    days = [row.date for row in rows]
    rf = {day: D(0) for day in days}
    kwargs = dict(as_of=days[2], inception_date=days[0], calendar=days, minimum_observations=2)
    initial = calculate_research(rows, rf, None, **kwargs)
    rf[days[-1]] = D("NaN")
    assert calculate_research(rows, rf, None, **kwargs) == initial


def test_data_correction_changes_metrics_without_mutating_the_inputs():
    rows = observations(["0.01", "0.02", "-0.01", "0"])
    corrected = observations(["0.01", "0.02", "-0.01", "0.01"])
    days = [row.date for row in rows]
    kwargs = dict(as_of=days[-1], inception_date=days[0], calendar=days, minimum_observations=2)
    initial = calculate_research(rows, {}, None, **kwargs)
    updated = calculate_research(corrected, {}, None, **kwargs)
    assert value(initial, "since_inception_return") == pytest.approx(0.019898)
    assert value(updated, "since_inception_return") == pytest.approx(0.03009698)
    assert rows[-1].total_return == D(0)
    assert initial == calculate_research(rows, {}, None, **kwargs)


def test_empty_or_zero_denominator_capture_is_unavailable_but_overflow_is_a_defect():
    result = research(["0.01", "0.02"], ["0", "0"])
    assert result["metrics"]["upside_capture"]["reason"] == "no_eligible_benchmark_periods"
    # These finite daily returns cannot produce a finite annualized capture.
    # The calculation must fail rather than publish an invented zero/null coverage.
    with pytest.raises(ArithmeticError, match="Capture calculation"):
        research(["100", "101"], ["0.01", "0.02"])
