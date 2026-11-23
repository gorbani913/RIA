"""Provider-independent security analytics with explicit unavailable results.

Prices and financial return identities use Decimal. Finite floating-point arrays
are used only for statistical moments and regression, never money or weights.
Every calculation is bounded by the supplied calendar and as-of date.
"""

from __future__ import annotations

import calendar as civil_calendar
import math
import statistics
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext
from typing import Any, cast

METHODOLOGY_VERSION = "security_research_v1"
SESSIONS_PER_YEAR = 252
ROLLING_WINDOWS = (63, 126, 252)
YEAR_DAYS = Decimal("365.25")


@dataclass(frozen=True, slots=True)
class Observation:
    date: date
    close: Decimal
    total_return: Decimal | None
    total_return_index: Decimal


def _string(value: Decimal | float | int) -> str | None:
    if isinstance(value, Decimal):
        return format(value, "f") if value.is_finite() else None
    if not math.isfinite(value):
        return None
    return format(value if value != 0 else 0, ".15g")


def _metric(
    value: Decimal | float | int | None,
    start: date | None,
    end: date,
    count: int,
    unit: str = "decimal_return",
    reason: str | None = None,
) -> dict[str, Any]:
    encoded = _string(value) if value is not None else None
    if encoded is None:
        if value is not None:
            reason = "invalid_numeric"
        elif reason is None:
            reason = "insufficient_history"
    return {
        "value": encoded,
        "status": "available" if encoded is not None else "unavailable",
        "reason": None if encoded is not None else reason,
        "start_date": start.isoformat() if start else None,
        "end_date": end.isoformat(),
        "observations": count,
        "unit": unit,
    }


def _ratio(last: Decimal, first: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = 40
        return last / first - 1


def _annualized(last: Decimal, first: Decimal, start: date, end: date) -> Decimal:
    with localcontext() as context:
        context.prec = 34
        years = Decimal((end - start).days) / YEAR_DAYS
        return (last / first) ** (1 / years) - 1


def _months_before(day: date, months: int) -> date:
    year, month0 = divmod(day.year * 12 + day.month - 1 - months, 12)
    month = month0 + 1
    return date(year, month, min(day.day, civil_calendar.monthrange(year, month)[1]))


def _validate_observations(rows: list[Observation]) -> list[Observation]:
    result = sorted(rows, key=lambda row: row.date)
    if len({row.date for row in result}) != len(result):
        raise ValueError("Duplicate observation dates are not permitted")
    for row in result:
        if not row.close.is_finite() or row.close <= 0:
            raise ValueError("Prices must be finite positive Decimal values")
        if not row.total_return_index.is_finite() or row.total_return_index <= 0:
            raise ValueError("Total-return indices must be finite and positive")
        if row.total_return is not None and (
            not row.total_return.is_finite() or row.total_return <= -1
        ):
            raise ValueError("Total returns must be finite and greater than -1")
    return result


def _periods(
    rows: list[Observation],
    sessions: list[date],
    as_of: date,
    frequency: str,
) -> list[dict[str, Any]]:
    groups: dict[tuple[int, ...], list[Observation]] = defaultdict(list)
    dates = [row.date for row in rows]
    for row in rows:
        key = (
            (row.date.isocalendar().year, row.date.isocalendar().week)
            if frequency == "weekly"
            else (row.date.year, row.date.month)
            if frequency == "monthly"
            else (row.date.year,)
        )
        groups[key].append(row)
    output: list[dict[str, Any]] = []
    for values in groups.values():
        first_day, last_day = values[0].date, values[-1].date
        if frequency == "weekly":
            beginning = first_day - timedelta(days=first_day.weekday())
            ending = beginning + timedelta(days=4)
        elif frequency == "monthly":
            beginning = first_day.replace(day=1)
            ending = beginning.replace(
                day=civil_calendar.monthrange(beginning.year, beginning.month)[1]
            )
        else:
            beginning, ending = date(first_day.year, 1, 1), date(first_day.year, 12, 31)
        baseline = bisect_left(dates, beginning) - 1
        final_session_index = bisect_right(sessions, ending) - 1
        calendar_covers_period = bool(sessions) and sessions[-1] >= ending
        # At the edge of a weekday calendar, a Friday observation can close a
        # month/year ending on Saturday or Sunday. An unobserved future weekday
        # cannot be assumed to be a holiday or the end of a complete period.
        if sessions and sessions[-1] < ending:
            remaining = (ending - sessions[-1]).days
            calendar_covers_period = all(day.weekday() < 5 for day in sessions) and all(
                (sessions[-1] + timedelta(days=offset)).weekday() >= 5
                for offset in range(1, remaining + 1)
            )
        expected_final_session = (
            sessions[final_session_index] if final_session_index >= 0 else ending
        )
        partial = baseline < 0 or (
            last_day < expected_final_session if calendar_covers_period else as_of < ending
        )
        start_row = rows[baseline] if baseline >= 0 else values[0]
        expected = sessions[
            bisect_left(sessions, start_row.date) : bisect_right(sessions, last_day)
        ]
        actual = dates[bisect_left(dates, start_row.date) : bisect_right(dates, last_day)]
        complete = actual == expected and all(
            row.total_return is not None
            for row in rows[bisect_right(dates, start_row.date) : bisect_right(dates, last_day)]
        )
        value = (
            _ratio(values[-1].total_return_index, start_row.total_return_index)
            if complete and start_row.date < last_day
            else None
        )
        output.append(
            {
                "start_date": start_row.date.isoformat(),
                "end_date": last_day.isoformat(),
                "total_return": _string(value) if value is not None else None,
                "status": "available" if value is not None else "unavailable",
                "reason": None
                if value is not None
                else "missing_observations"
                if not complete
                else "insufficient_history",
                "partial": partial,
            }
        )
    return output


def _moments(x: list[float], y: list[float]) -> tuple[float, float | None, float | None]:
    variance = statistics.variance(y)
    beta = statistics.covariance(x, y) / variance if variance > 0 else None
    correlation = (
        statistics.correlation(x, y) if statistics.variance(x) > 0 and variance > 0 else None
    )
    return variance, beta, correlation


def _drawdown(wealth: list[Decimal]) -> Decimal:
    peak = wealth[0]
    result = Decimal(0)
    with localcontext() as context:
        context.prec = 40
        for value in wealth:
            peak = max(peak, value)
            result = min(result, value / peak - 1)
    return result


def _annual_geometric(values: list[float]) -> float | None:
    try:
        result = math.expm1(
            SESSIONS_PER_YEAR * math.fsum(math.log1p(value) for value in values) / len(values)
        )
    except (OverflowError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _prefix(values: list[float]) -> list[float]:
    output = [0.0]
    for value in values:
        output.append(output[-1] + value)
    return output


def _rolling(
    rows: list[Observation],
    benchmark: dict[date, Observation],
    sessions: list[date],
    windows: tuple[int, ...],
) -> list[dict[str, Any]]:
    if not rows:
        return []
    # Centering prevents constant-series variance from cancellation around a nonzero mean.
    raw_x = [float(row.total_return) if row.total_return is not None else 0.0 for row in rows]
    raw_y = [
        float(cast(Decimal, benchmark[row.date].total_return))
        if row.date in benchmark and benchmark[row.date].total_return is not None
        else 0.0
        for row in rows
    ]
    anchor_x = next(
        (x for x, row in zip(raw_x, rows, strict=True) if row.total_return is not None), 0
    )
    anchor_y = next(
        (
            raw_y[index]
            for index, row in enumerate(rows)
            if row.date in benchmark and benchmark[row.date].total_return is not None
        ),
        0,
    )
    x, y = [value - anchor_x for value in raw_x], [value - anchor_y for value in raw_y]
    sx, sy = _prefix(x), _prefix(y)
    sxx, syy = _prefix([value * value for value in x]), _prefix([value * value for value in y])
    sxy = _prefix([a * b for a, b in zip(x, y, strict=True)])
    bad_x = _prefix([float(row.total_return is None) for row in rows])
    bad_y = _prefix(
        [
            float(row.date not in benchmark or benchmark[row.date].total_return is None)
            for row in rows
        ]
    )
    session_indices = {day: index for index, day in enumerate(sessions)}
    output: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        for window in windows:
            if index < window:
                continue
            left, right = index - window + 1, index + 1
            complete = (
                session_indices[row.date] - session_indices[rows[index - window].date] == window
                and bad_x[right] == bad_x[left]
            )
            reasons: dict[str, str] = {}
            volatility: float | None = None
            beta: float | None = None
            squared: float | None = None
            total: Decimal | None = None
            if complete:
                total = _ratio(row.total_return_index, rows[index - window].total_return_index)
                sum_x = sx[right] - sx[left]
                centered_xx = max(0.0, sxx[right] - sxx[left] - sum_x * sum_x / window)
                volatility = math.sqrt(centered_xx / (window - 1) * SESSIONS_PER_YEAR)
                if bad_y[right] == bad_y[left]:
                    sum_y = sy[right] - sy[left]
                    centered_yy = max(0.0, syy[right] - syy[left] - sum_y * sum_y / window)
                    centered_xy = sxy[right] - sxy[left] - sum_x * sum_y / window
                    if centered_yy > 0:
                        beta = centered_xy / centered_yy
                    else:
                        reasons["beta"] = "zero_benchmark_variance"
                    if centered_xx > 0 and centered_yy > 0:
                        squared = min(1.0, max(0.0, centered_xy**2 / centered_xx / centered_yy))
                    else:
                        reasons["r_squared"] = "zero_variance"
                else:
                    reasons["beta"] = reasons["r_squared"] = (
                        "benchmark_unavailable" if not benchmark else "benchmark_misalignment"
                    )
            else:
                reasons = dict.fromkeys(
                    ("volatility", "beta", "r_squared", "total_return"), "missing_observations"
                )
            output.append(
                {
                    "date": row.date.isoformat(),
                    "start_date": rows[index - window].date.isoformat(),
                    "window": window,
                    "volatility": _string(volatility) if volatility is not None else None,
                    "beta": _string(beta) if beta is not None else None,
                    "r_squared": _string(squared) if squared is not None else None,
                    "total_return": _string(total) if total is not None else None,
                    "unavailable_reasons": reasons,
                }
            )
    return output


def calculate_research(
    observations: list[Observation],
    risk_free: dict[date, Decimal],
    benchmark: list[Observation] | None,
    *,
    as_of: date,
    inception_date: date,
    calendar: list[date],
    minimum_observations: int = 252,
    rolling_windows: tuple[int, ...] = ROLLING_WINDOWS,
) -> dict[str, Any]:
    """Calculate immutable-snapshot-ready metrics without provider or database dependencies.

    Returns on missing dates are never compressed into consecutive observations.
    Performance uses index endpoint ratios. Annualized performance uses ACT/365.25;
    risk uses 252 sessions, sample standard deviation, and a fully populated window.
    Statistical results and financial values are JSON strings, with explicit null reasons.
    """
    if minimum_observations < 2 or any(window < 2 for window in rolling_windows):
        raise ValueError("Statistical windows require at least two observations")
    sessions = sorted(calendar)
    if len(set(sessions)) != len(sessions):
        raise ValueError("Calendar must contain unique sessions")
    rows = _validate_observations([row for row in observations if row.date <= as_of])
    benchmark_rows = _validate_observations([row for row in benchmark or [] if row.date <= as_of])
    risk_free = {day: rate for day, rate in risk_free.items() if day <= as_of}
    calendar_set = set(sessions)
    if any(row.date not in calendar_set for row in rows + benchmark_rows):
        raise ValueError("Observation outside the declared calendar")
    if any(not value.is_finite() or value <= -1 for value in risk_free.values()):
        raise ValueError("Risk-free rates must be finite annual effective rates greater than -1")
    dates = [row.date for row in rows]
    bm = {row.date: row for row in benchmark_rows}
    if rows and rows[0].date < inception_date:
        raise ValueError("Observations cannot precede the declared security inception")
    if any(not math.isfinite(float(value)) or float(value) <= -1 for value in risk_free.values()):
        raise ValueError("Risk-free rate outside finite statistical range")
    end = rows[-1].date if rows else as_of
    start = rows[0].date if rows else None
    expected_end = (
        sessions[bisect_right(sessions, as_of) - 1] if sessions and sessions[0] <= as_of else None
    )
    at_expected_end = bool(rows) and end == expected_end
    metrics: dict[str, dict[str, Any]] = {}

    units = {
        "total_return_index": "index_level",
        "sharpe_ratio": "ratio",
        "sortino_ratio": "ratio",
        "value_at_risk_95": "decimal_loss",
        "expected_shortfall_95": "decimal_loss",
        "beta": "ratio",
        "r_squared": "ratio",
        "correlation": "ratio",
        "information_ratio": "ratio",
        "relative_wealth": "wealth_ratio",
        "upside_capture": "ratio",
        "downside_capture": "ratio",
    }

    def unavailable(name: str, reason: str, unit: str | None = None) -> None:
        metrics[name] = _metric(
            None,
            start,
            end,
            max(0, len(rows) - 1),
            unit or units.get(name, "decimal_return"),
            reason,
        )

    def period(name: str, boundary: date, annualize: bool = False) -> None:
        baseline = bisect_right(dates, boundary) - 1
        if baseline < 0 or len(rows) < 2 or baseline == len(rows) - 1:
            unavailable(name, "insufficient_history")
            return
        first = rows[baseline]
        expected = sessions[bisect_left(sessions, first.date) : bisect_right(sessions, end)]
        if (
            not at_expected_end
            or dates[baseline:] != expected
            or any(row.total_return is None for row in rows[baseline + 1 :])
        ):
            unavailable(name, "missing_observations")
            return
        value = (
            _annualized(rows[-1].total_return_index, first.total_return_index, first.date, end)
            if annualize
            else _ratio(rows[-1].total_return_index, first.total_return_index)
        )
        metrics[name] = _metric(value, first.date, end, len(rows) - baseline - 1)

    if rows:
        latest = rows[-1]
        metrics["total_return_index"] = _metric(
            latest.total_return_index, latest.date, end, 1, "index_level"
        )
        metrics["daily_total_return"] = _metric(latest.total_return, end, end, 1)
        price_return = None
        if len(rows) >= 2 and (
            bisect_left(sessions, rows[-1].date) - bisect_left(sessions, rows[-2].date) == 1
        ):
            price_return = _ratio(latest.close, rows[-2].close)
        metrics["daily_price_return"] = _metric(
            price_return, dates[-2] if len(rows) > 1 else None, end, 1
        )
    else:
        for name in ("total_return_index", "daily_total_return", "daily_price_return"):
            unavailable(name, "insufficient_history")
    period("mtd", end.replace(day=1) - timedelta(days=1))
    period("qtd", date(end.year, ((end.month - 1) // 3) * 3 + 1, 1) - timedelta(days=1))
    period("ytd", date(end.year, 1, 1) - timedelta(days=1))
    for months, name, annual in (
        (1, "trailing_1m", False),
        (3, "trailing_3m", False),
        (6, "trailing_6m", False),
        (12, "trailing_1y", False),
        (36, "trailing_3y_annualized", True),
        (60, "trailing_5y_annualized", True),
        (120, "trailing_10y_annualized", True),
    ):
        period(name, _months_before(end, months), annual)
    period("since_inception_return", inception_date)
    period("since_inception_annualized", inception_date, True)

    expected = sessions[bisect_left(sessions, start) : bisect_right(sessions, end)] if start else []
    history_complete = dates == expected and at_expected_end
    return_rows = rows[1:]
    valid_returns = all(row.total_return is not None for row in return_rows)
    n = len(return_rows)
    x = [float(row.total_return) for row in return_rows if row.total_return is not None]
    if any(not math.isfinite(value) for value in x):
        raise ValueError("Return outside finite statistical range")
    summary_reason = (
        "insufficient_history"
        if not rows
        else "missing_observations"
        if not history_complete or not valid_returns
        else "insufficient_history"
        if n < minimum_observations
        else None
    )
    risk_names = (
        "volatility",
        "sharpe_ratio",
        "sortino_ratio",
        "downside_deviation",
        "value_at_risk_95",
        "expected_shortfall_95",
    )
    for name in risk_names:
        unavailable(name, summary_reason or "risk_free_unavailable")
    if summary_reason is None:
        metrics["volatility"] = _metric(statistics.stdev(x) * math.sqrt(252), start, end, n)
        losses = sorted(-value for value in x)
        rank = (len(losses) - 1) * 0.95
        left = int(rank)
        quantile = losses[left] + (losses[min(left + 1, len(losses) - 1)] - losses[left]) * (
            rank - left
        )
        tail = [loss for loss in losses if loss >= quantile]
        metrics["value_at_risk_95"] = _metric(quantile, start, end, n, "decimal_loss")
        metrics["expected_shortfall_95"] = _metric(
            statistics.fmean(tail), start, end, n, "decimal_loss"
        )
        if all(row.date in risk_free for row in return_rows):
            rf = [math.expm1(math.log1p(float(risk_free[row.date])) / 252) for row in return_rows]
            excess = [value - rate for value, rate in zip(x, rf, strict=True)]
            deviation = statistics.stdev(excess)
            downside = math.sqrt(statistics.fmean(min(value, 0) ** 2 for value in excess))
            metrics["downside_deviation"] = _metric(downside * math.sqrt(252), start, end, n)
            metrics["sharpe_ratio"] = _metric(
                statistics.fmean(excess) / deviation * math.sqrt(252) if deviation > 0 else None,
                start,
                end,
                n,
                "ratio",
                "zero_excess_volatility" if deviation == 0 else None,
            )
            metrics["sortino_ratio"] = _metric(
                statistics.fmean(excess) / downside * math.sqrt(252) if downside > 0 else None,
                start,
                end,
                n,
                "ratio",
                "zero_downside_deviation" if downside == 0 else None,
            )
    metrics["max_drawdown"] = _metric(
        _drawdown([row.total_return_index for row in rows])
        if history_complete and valid_returns and n >= 1
        else None,
        start,
        end,
        n,
        reason="missing_observations"
        if not history_complete or not valid_returns
        else "insufficient_history",
    )

    relative_names = (
        "beta",
        "r_squared",
        "correlation",
        "jensens_alpha",
        "tracking_error",
        "information_ratio",
        "excess_return",
        "relative_wealth",
        "relative_max_drawdown",
        "upside_capture",
        "downside_capture",
    )
    benchmark_complete = bool(rows) and all(
        row.date in bm and (index == 0 or bm[row.date].total_return is not None)
        for index, row in enumerate(rows)
    )
    benchmark_reason = (
        "benchmark_unavailable"
        if not bm
        else "benchmark_misalignment"
        if not benchmark_complete
        else summary_reason
    )
    for name in relative_names:
        unavailable(name, benchmark_reason or "zero_variance")
    if benchmark_complete and history_complete and valid_returns and n >= 1:
        with localcontext() as context:
            context.prec = 40
            wealth = [
                (row.total_return_index / rows[0].total_return_index)
                / (bm[row.date].total_return_index / bm[rows[0].date].total_return_index)
                for row in rows
            ]
        metrics["relative_wealth"] = _metric(wealth[-1], start, end, n, "wealth_ratio")
        metrics["relative_max_drawdown"] = _metric(_drawdown(wealth), start, end, n)
        metrics["excess_return"] = _metric(
            _ratio(rows[-1].total_return_index, rows[0].total_return_index)
            - _ratio(bm[end].total_return_index, bm[rows[0].date].total_return_index),
            start,
            end,
            n,
        )
    if benchmark_complete and summary_reason is None:
        y = [float(cast(Decimal, bm[row.date].total_return)) for row in return_rows]
        if any(not math.isfinite(value) for value in y):
            raise ValueError("Benchmark return outside finite statistical range")
        _, beta, corr = _moments(x, y)
        metrics["beta"] = _metric(
            beta, start, end, n, "ratio", "zero_benchmark_variance" if beta is None else None
        )
        metrics["correlation"] = _metric(
            corr, start, end, n, "ratio", "zero_variance" if corr is None else None
        )
        metrics["r_squared"] = _metric(
            corr**2 if corr is not None else None,
            start,
            end,
            n,
            "ratio",
            "zero_variance" if corr is None else None,
        )
        active = [
            float(cast(Decimal, row.total_return) - cast(Decimal, bm[row.date].total_return))
            for row in return_rows
        ]
        active_std = statistics.stdev(active)
        metrics["tracking_error"] = _metric(active_std * math.sqrt(252), start, end, n)
        metrics["information_ratio"] = _metric(
            statistics.fmean(active) / active_std * math.sqrt(252) if active_std > 0 else None,
            start,
            end,
            n,
            "ratio",
            "zero_tracking_error" if active_std == 0 else None,
        )
        if all(row.date in risk_free for row in return_rows):
            rf = [math.expm1(math.log1p(float(risk_free[row.date])) / 252) for row in return_rows]
            excess_x = [value - rate for value, rate in zip(x, rf, strict=True)]
            excess_y = [value - rate for value, rate in zip(y, rf, strict=True)]
            _, excess_beta, _ = _moments(excess_x, excess_y)
            metrics["jensens_alpha"] = _metric(
                (statistics.fmean(excess_x) - excess_beta * statistics.fmean(excess_y)) * 252
                if excess_beta is not None
                else None,
                start,
                end,
                n,
                reason="zero_benchmark_excess_variance" if excess_beta is None else None,
            )
        else:
            unavailable("jensens_alpha", "risk_free_unavailable")
        for positive, name in ((True, "upside_capture"), (False, "downside_capture")):
            pairs = [(a, b) for a, b in zip(x, y, strict=True) if (b > 0 if positive else b < 0)]
            if not pairs:
                unavailable(name, "no_eligible_benchmark_periods", "ratio")
                continue
            fund_growth = _annual_geometric([a for a, _ in pairs])
            benchmark_growth = _annual_geometric([b for _, b in pairs])
            if fund_growth is None or benchmark_growth is None:
                raise ArithmeticError("Capture calculation exceeded finite statistical range")
            metrics[name] = _metric(
                fund_growth / benchmark_growth if benchmark_growth != 0 else None,
                start,
                end,
                len(pairs),
                "ratio",
                "zero_capture_denominator",
            )

    daily: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        previous = rows[index - 1] if index > 0 else None
        consecutive = previous is not None and (
            bisect_left(sessions, row.date) - bisect_left(sessions, previous.date) == 1
        )
        price_return = _ratio(row.close, previous.close) if consecutive and previous else None
        daily.append(
            {
                "date": row.date.isoformat(),
                "price_return": _string(price_return) if price_return is not None else None,
                "total_return": _string(row.total_return) if row.total_return is not None else None,
                "total_return_index": _string(row.total_return_index),
            }
        )
    return {
        "methodology_version": METHODOLOGY_VERSION,
        "parameters": {
            "annualization_sessions": 252,
            "annualized_return_year_fraction": "ACT/365.25",
            "minimum_observations": minimum_observations,
            "rolling_windows": list(rolling_windows),
            "rolling_minimum": "full_window",
            "risk_free_convention": "annual_effective_to_daily_effective_252",
            "downside_target": "daily_risk_free",
            "var_confidence": "0.95",
            "var_quantile": "linear",
            "expected_shortfall_tail": "loss_greater_than_or_equal_to_var",
            "capture_frequency": "daily_geometric_annualized_252",
            "jensens_alpha_annualization": "daily_excess_regression_intercept_times_252",
        },
        "coverage": {
            "requested_as_of": as_of.isoformat(),
            "observation_end": end.isoformat() if rows else None,
            "observations": len(rows),
            "return_observations": n,
            "calendar_complete": history_complete,
            "benchmark_aligned": benchmark_complete,
            "risk_free_complete": all(row.date in risk_free for row in return_rows)
            and bool(return_rows),
        },
        "metrics": metrics,
        "series": {
            "daily": daily,
            "weekly": _periods(rows, sessions, as_of, "weekly"),
            "monthly": _periods(rows, sessions, as_of, "monthly"),
            "calendar_year": _periods(rows, sessions, as_of, "calendar_year"),
            "rolling": _rolling(rows, bm, sessions, rolling_windows),
        },
    }
