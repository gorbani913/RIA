"""Read-only, deterministic discovery of the synthetic source package (stdlib only)."""

from __future__ import annotations

import argparse
import calendar
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

# Tolerances reflect source serialization: close=6dp, returns=10dp, indices=8dp.
RETURN_TOLERANCE = Decimal("0.000001")
INDEX_TOLERANCE = Decimal("0.000001")
HOLDING_WEIGHT_TOLERANCE = Decimal("0.000000001")
EXTREME_RETURN = Decimal("0.20")

SCHEMAS = {
    "securities.csv": (
        "security_id symbol name security_type asset_class currency "
        "inception_date exchange is_synthetic"
    ),
    "security_identifiers.csv": (
        "security_id provider identifier_type identifier valid_from valid_to"
    ),
    "daily_prices.csv": "security_id date open high low close volume currency source",
    "daily_total_returns.csv": "security_id date daily_total_return total_return_index methodology",
    "corporate_actions.csv": (
        "security_id ex_date action_type cash_amount_per_share currency split_ratio"
    ),
    "fundamentals_monthly.csv": (
        "security_id as_of_date expense_ratio_decimal aum_usd "
        "asset_class yield_percent duration_years"
    ),
    "fund_holdings_sample.csv": "security_id as_of_date constituent_id weight",
    "risk_free_daily.csv": "date annualized_risk_free_rate_decimal source",
    "model_portfolios.csv": "portfolio_id security_id target_weight",
}
KEYS = {
    "securities.csv": ("security_id",),
    "security_identifiers.csv": ("security_id", "provider", "identifier_type", "valid_from"),
    "daily_prices.csv": ("security_id", "date"),
    "daily_total_returns.csv": ("security_id", "date"),
    "corporate_actions.csv": ("security_id", "ex_date", "action_type"),
    "fundamentals_monthly.csv": ("security_id", "as_of_date"),
    "fund_holdings_sample.csv": ("security_id", "as_of_date", "constituent_id"),
    "risk_free_daily.csv": ("date",),
    "model_portfolios.csv": ("portfolio_id", "security_id"),
}
NUMERIC = {
    "open",
    "high",
    "low",
    "close",
    "volume",
    "daily_total_return",
    "total_return_index",
    "cash_amount_per_share",
    "split_ratio",
    "expense_ratio_decimal",
    "aum_usd",
    "yield_percent",
    "duration_years",
    "weight",
    "annualized_risk_free_rate_decimal",
    "target_weight",
}
# Must match the frozen initial PostgreSQL schema. Exact representability is
# checked before import so NUMERIC assignments cannot silently round values.
NUMERIC_STORAGE: dict[str, tuple[int, int]] = {
    **dict.fromkeys(
        ("open", "high", "low", "close", "cash_amount_per_share", "aum_usd", "total_return_index"),
        (30, 10),
    ),
    **dict.fromkeys(
        (
            "daily_total_return",
            "split_ratio",
            "expense_ratio_decimal",
            "yield_percent",
            "duration_years",
            "weight",
            "annualized_risk_free_rate_decimal",
            "target_weight",
        ),
        (24, 14),
    ),
    "volume": (24, 0),
}
DATES = {"date", "ex_date", "as_of_date", "inception_date", "valid_from", "valid_to"}
DESCRIPTIONS = {
    "security_id": "Canonical fictional security key; references securities.csv.",
    "symbol": "Fictional display symbol; never a live market identifier.",
    "name": "Fictional instrument name.",
    "security_type": "Observed category: ETF, Mutual Fund, Equity, Benchmark Proxy.",
    "asset_class": "Synthetic asset classification; not an independently verified exposure.",
    "currency": "ISO currency code; this package supports USD only.",
    "inception_date": "Synthetic inception date, YYYY-MM-DD.",
    "exchange": "SIMULATED venue in this package.",
    "is_synthetic": "Must be literal True; provenance classification.",
    "provider": "Synthetic provider identifier.",
    "identifier_type": "Provider identifier category (SYMBOL in this package).",
    "identifier": "Provider-specific fictional instrument identifier.",
    "valid_from": "Inclusive identifier effective start, YYYY-MM-DD.",
    "valid_to": "Identifier effective end; blank means open-ended. Endpoint convention unresolved.",
    "date": "Observation date on the synthetic Monday-Friday calendar.",
    "open": "Unadjusted synthetic opening price, USD per share, serialized to 6 decimals.",
    "high": "Unadjusted synthetic session high, USD per share.",
    "low": "Unadjusted synthetic session low, USD per share.",
    "close": "Unadjusted synthetic closing price, USD per share; distributions reduce price.",
    "volume": "Nonnegative integer synthetic trading volume in shares.",
    "source": "Source provenance, SYNTHETIC in this package.",
    "daily_total_return": (
        "Decimal simple total return; blank on each security's first observation."
    ),
    "total_return_index": (
        "Synthetic cumulative wealth index, initial level 100; serialized to 8 decimals."
    ),
    "methodology": "Return calculation version, synthetic_total_return_v1.",
    "ex_date": "Synthetic cash distribution ex-date.",
    "action_type": "CASH_DISTRIBUTION in this package; splits are not represented.",
    "cash_amount_per_share": "Nonnegative synthetic cash distribution, USD per share, 8 decimals.",
    "split_ratio": (
        "New shares / old shares; 1.0 means no split; other values require a new contract."
    ),
    "as_of_date": "Snapshot date, YYYY-MM-DD; monthly fundamentals use calendar month ends.",
    "expense_ratio_decimal": "Annual fund expense fraction; 0.002 means 0.2%.",
    "aum_usd": "Fabricated fund attribute in USD; never client AUM.",
    "yield_percent": "Artificial yield in percentage points; 1.5 means 1.5%.",
    "duration_years": "Artificial duration in years; no economic consistency guarantee.",
    "constituent_id": "Fictional SYNHOLD constituent, outside the security master.",
    "weight": "Placeholder constituent weight as a fraction; source rounding tolerance 1e-9.",
    "annualized_risk_free_rate_decimal": "Fabricated annualized decimal rate; no production use.",
    "portfolio_id": "Example model identifier; distinct from actual client accounts.",
    "target_weight": "Example model fraction, validated to sum exactly to Decimal(1).",
}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def numeric_fits_storage(value: Decimal, precision: int, scale: int) -> bool:
    """Inspect decimal digits exactly, independently of the Decimal context."""
    if not value.is_finite():
        return False
    if value.is_zero():
        return True
    components = value.as_tuple()
    exponent = components.exponent
    if not isinstance(exponent, int):
        return False
    digits = list(components.digits)
    while digits and digits[-1] == 0:
        digits.pop()
        exponent += 1
    integer_digits = max(len(digits) + exponent, 0)
    fractional_digits = max(-exponent, 0)
    return integer_digits <= precision - scale and fractional_digits <= scale


def discover(root: Path) -> dict[str, Any]:
    """Inspect without executing source code or altering any source bytes."""
    root = root.resolve()
    findings: dict[tuple[str, str, str], dict[str, Any]] = {}

    def issue(code: str, filename: str, detail: str, severity: str = "error") -> None:
        key = (code, filename, severity)
        finding = findings.setdefault(
            key, {"code": code, "file": filename, "severity": severity, "count": 0, "examples": []}
        )
        finding["count"] += 1
        if len(finding["examples"]) < 5:
            finding["examples"].append(detail)

    files: dict[str, Any] = {}
    tables: dict[str, list[dict[str, str]]] = {}
    numeric_values: dict[str, dict[tuple[int, str], Decimal]] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        name = path.relative_to(root).as_posix()
        info: dict[str, Any] = {"bytes": path.stat().st_size, "sha256": digest(path)}
        files[name] = info
        if path.suffix.lower() != ".csv":
            info["classification"] = (
                "source documentation" if path.suffix == ".md" else "unexecuted source code"
            )
            continue
        if name not in SCHEMAS:
            issue("unrecognized_csv", name, "No approved schema; inventory only")
        try:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                columns = reader.fieldnames or []
                rows = list(reader)
        except (UnicodeError, csv.Error) as exc:
            issue("unreadable_csv", name, str(exc))
            continue
        info.update(
            {"columns": columns, "rows": len(rows), "missing_values": {}, "date_coverage": {}}
        )
        if not rows:
            issue("empty_dataset", name, "Required CSV has no data observations")
        if name in SCHEMAS and columns != SCHEMAS[name].split():
            issue("schema_mismatch", name, f"Actual columns: {columns}")
            continue
        # Malformed CSV rows remain counted as source observations and errors, but
        # cannot participate in calculations that assume the declared column shape.
        valid_rows = []
        for index, row in enumerate(rows):
            if None in row or any(value is None for value in row.values()):
                issue("malformed_row", name, f"CSV line {index + 2}")
            else:
                valid_rows.append(row)
        rows = valid_rows
        tables[name] = rows
        numbers: dict[tuple[int, str], Decimal] = {}
        numeric_values[name] = numbers
        seen: set[tuple[str, ...]] = set()
        duplicate_count = 0
        date_values: dict[str, list[str]] = defaultdict(list)
        nulls: Counter[str] = Counter()
        for index, row in enumerate(rows):
            if None in row or any(value is None for value in row.values()):
                issue("malformed_row", name, f"CSV line {index + 2}")
                continue
            if name in KEYS:
                key = tuple(row.get(column, "") for column in KEYS[name])
                if key in seen:
                    duplicate_count += 1
                    issue("duplicate_key", name, str(key))
                seen.add(key)
            for column in columns:
                value = row[column]
                if value == "":
                    nulls[column] += 1
                    if (name, column) not in {
                        ("security_identifiers.csv", "valid_to"),
                        ("daily_total_returns.csv", "daily_total_return"),
                    }:
                        issue("missing_value", name, f"line {index + 2}, {column}")
                    continue
                if column in DATES:
                    try:
                        parsed = date.fromisoformat(value)
                        if parsed.isoformat() != value:
                            raise ValueError("date must use YYYY-MM-DD")
                        date_values[column].append(value)
                    except ValueError:
                        issue("invalid_date", name, f"line {index + 2}, {column}: {value}")
                if column in NUMERIC:
                    try:
                        number = Decimal(value)
                        if not number.is_finite():
                            raise InvalidOperation
                        precision, scale = NUMERIC_STORAGE[column]
                        if not numeric_fits_storage(number, precision, scale):
                            issue(
                                "unrepresentable_numeric",
                                name,
                                f"line {index + 2}, {column}: {value}; "
                                f"requires exact NUMERIC({precision},{scale})",
                            )
                        numbers[index, column] = number
                    except InvalidOperation:
                        issue(
                            "nonfinite_or_invalid_number",
                            name,
                            f"line {index + 2}, {column}: {value}",
                        )
        info["duplicate_keys"] = duplicate_count
        info["missing_values"] = {column: nulls[column] for column in columns}
        info["date_coverage"] = {
            column: {"minimum": min(values), "maximum": max(values), "unique": len(set(values))}
            for column, values in sorted(date_values.items())
            if values
        }
        for column in (
            "security_type",
            "asset_class",
            "currency",
            "source",
            "provider",
            "methodology",
            "action_type",
            "is_synthetic",
        ):
            if column in columns:
                info.setdefault("categories", {})[column] = dict(
                    sorted(Counter(row.get(column, "") for row in rows).items())
                )
    for required in SCHEMAS:
        if required not in files:
            issue("missing_file", required, "Required synthetic source file absent")

    securities = {row.get("security_id", ""): row for row in tables.get("securities.csv", [])}
    for name, rows in tables.items():
        for index, row in enumerate(rows):
            sid = row.get("security_id")
            if sid is not None and sid not in securities:
                issue("unknown_security", name, f"line {index + 2}: {sid}")
            if "currency" in row and row["currency"] != "USD":
                issue("unsupported_currency", name, f"line {index + 2}: {row['currency']}")
            for column in ("source", "provider"):
                if column in row and row[column] != "SYNTHETIC":
                    issue("unexpected_provenance", name, f"line {index + 2}: {row[column]}")
            if "is_synthetic" in row and row["is_synthetic"] != "True":
                issue("not_classified_synthetic", name, f"line {index + 2}")
    prices: dict[str, dict[str, tuple[Decimal, dict[str, str]]]] = defaultdict(dict)
    for index, row in enumerate(tables.get("daily_prices.csv", [])):
        values = numeric_values["daily_prices.csv"]
        if not all(
            (index, column) in values for column in ("open", "high", "low", "close", "volume")
        ):
            continue
        opening, high, low, close, volume = (
            values[index, column] for column in ("open", "high", "low", "close", "volume")
        )
        if (
            min(opening, high, low, close) <= 0
            or not low <= min(opening, close) <= max(opening, close) <= high
        ):
            issue("invalid_ohlc", "daily_prices.csv", f"{row['security_id']} {row['date']}")
        if volume < 0 or volume != volume.to_integral_value():
            issue("invalid_volume", "daily_prices.csv", f"{row['security_id']} {row['date']}")
        prices[row["security_id"]][row["date"]] = close, row
    returns: dict[tuple[str, str], tuple[Decimal | None, Decimal | None]] = {}
    for index, row in enumerate(tables.get("daily_total_returns.csv", [])):
        values = numeric_values["daily_total_returns.csv"]
        returns[row["security_id"], row["date"]] = (
            values.get((index, "daily_total_return")),
            values.get((index, "total_return_index")),
        )
        if row.get("methodology") != "synthetic_total_return_v1":
            issue("unsupported_methodology", "daily_total_returns.csv", f"line {index + 2}")
    actions: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for index, row in enumerate(tables.get("corporate_actions.csv", [])):
        values = numeric_values["corporate_actions.csv"]
        amount = values.get((index, "cash_amount_per_share"))
        ratio = values.get((index, "split_ratio"))
        if row["action_type"] != "CASH_DISTRIBUTION" or ratio != Decimal(1):
            issue(
                "unsupported_action",
                "corporate_actions.csv",
                f"line {index + 2}; no split reconciliation assumed",
            )
        if amount is not None:
            if amount < 0:
                issue("negative_distribution", "corporate_actions.csv", f"line {index + 2}")
            actions[row["security_id"], row["ex_date"]] += amount
        if row["ex_date"] not in prices.get(row["security_id"], {}):
            issue("action_without_price", "corporate_actions.csv", f"line {index + 2}")
    all_dates = sorted({day for history in prices.values() for day in history})
    expected: set[str] = set()
    if all_dates:
        try:
            current, end = date.fromisoformat(all_dates[0]), date.fromisoformat(all_dates[-1])
            while current <= end:
                if current.weekday() < 5:
                    expected.add(current.isoformat())
                current += timedelta(days=1)
        except ValueError:
            pass
    calendar_report: dict[str, Any] = {
        "classification": "synthetic_weekday_calendar_not_exchange_sessions",
        "observed_sessions": len(all_dates),
        "expected_weekdays": len(expected),
        "minimum": all_dates[0] if all_dates else None,
        "maximum": all_dates[-1] if all_dates else None,
        "per_security": {},
    }
    maximum_return_error = Decimal(0)
    maximum_index_error = Decimal(0)
    reconciled = 0
    blank_initial = 0
    price_keys: set[tuple[str, str]] = set()
    for sid in sorted(securities):
        history = prices.get(sid, {})
        missing = sorted(expected - history.keys())
        extra = sorted(history.keys() - expected)
        calendar_report["per_security"][sid] = {
            "observations": len(history),
            "missing_weekdays": len(missing),
            "non_weekdays": len(extra),
        }
        if missing or extra or not history:
            issue(
                "calendar_gap_or_nonweekday",
                "daily_prices.csv",
                f"{sid}: missing={missing[:5]}, extra={extra[:5]}",
            )
        previous_close: Decimal | None = None
        previous_index: Decimal | None = None
        for day in sorted(history):
            close, _ = history[day]
            key = sid, day
            price_keys.add(key)
            if key not in returns:
                issue("missing_return_observation", "daily_total_returns.csv", str(key))
                previous_close = close
                previous_index = None
                continue
            daily_return, wealth_index = returns[key]
            if wealth_index is None or wealth_index <= 0:
                issue("invalid_wealth_index", "daily_total_returns.csv", str(key))
            if previous_close is None:
                if daily_return is not None or wealth_index != Decimal(100):
                    issue("invalid_initial_return", "daily_total_returns.csv", str(key))
                else:
                    blank_initial += 1
            elif daily_return is None:
                issue("unexpected_blank_return", "daily_total_returns.csv", str(key))
            elif previous_close > 0:
                computed = (close + actions.get(key, Decimal(0))) / previous_close - 1
                raw_price_return = close / previous_close - 1
                if abs(raw_price_return) > EXTREME_RETURN:
                    issue(
                        "extreme_price_movement",
                        "daily_prices.csv",
                        f"{key}: {raw_price_return}",
                        "warning",
                    )
                error = abs(computed - daily_return)
                maximum_return_error = max(maximum_return_error, error)
                reconciled += 1
                if error > RETURN_TOLERANCE:
                    issue(
                        "return_reconciliation",
                        "daily_total_returns.csv",
                        f"{key}: absolute error={error}",
                    )
                if abs(daily_return) > EXTREME_RETURN:
                    issue(
                        "extreme_daily_return",
                        "daily_total_returns.csv",
                        f"{key}: {daily_return}",
                        "warning",
                    )
                if daily_return <= -1:
                    issue("invalid_daily_return", "daily_total_returns.csv", str(key))
                if previous_index is not None and wealth_index is not None:
                    index_error = abs(previous_index * (1 + daily_return) - wealth_index)
                    maximum_index_error = max(maximum_index_error, index_error)
                    if index_error > INDEX_TOLERANCE:
                        issue(
                            "index_reconciliation",
                            "daily_total_returns.csv",
                            f"{key}: absolute error={index_error}",
                        )
            previous_close, previous_index = close, wealth_index
    for key in returns.keys() - price_keys:
        issue("return_without_price", "daily_total_returns.csv", str(key))
    risk_free_days = {row.get("date", "") for row in tables.get("risk_free_daily.csv", [])}
    if risk_free_days != expected:
        issue(
            "risk_free_calendar_mismatch",
            "risk_free_daily.csv",
            f"missing={len(expected - risk_free_days)}, extra={len(risk_free_days - expected)}",
        )
    for name, weight_column, group_columns, tolerance in (
        (
            "fund_holdings_sample.csv",
            "weight",
            ("security_id", "as_of_date"),
            HOLDING_WEIGHT_TOLERANCE,
        ),
        ("model_portfolios.csv", "target_weight", ("portfolio_id",), Decimal(0)),
    ):
        totals: dict[tuple[str, ...], Decimal] = defaultdict(Decimal)
        for index, row in enumerate(tables.get(name, [])):
            weight = numeric_values[name].get((index, weight_column))
            if weight is not None:
                if weight < 0 or weight > 1:
                    issue("invalid_weight", name, f"line {index + 2}")
                totals[tuple(row[column] for column in group_columns)] += weight
        files.get(name, {})["weight_sums"] = {
            "|".join(key): str(value) for key, value in sorted(totals.items())
        }
        for key, total in totals.items():
            if abs(total - 1) > tolerance:
                issue("weight_sum", name, f"{key}: {total}; tolerance={tolerance}")
    for index, row in enumerate(tables.get("fundamentals_monthly.csv", [])):
        try:
            snapshot = date.fromisoformat(row["as_of_date"])
            if snapshot.day != calendar.monthrange(snapshot.year, snapshot.month)[1]:
                issue("not_month_end", "fundamentals_monthly.csv", f"line {index + 2}")
        except ValueError:
            pass
        values = numeric_values["fundamentals_monthly.csv"]
        for column in ("expense_ratio_decimal", "aum_usd", "duration_years"):
            if values.get((index, column), Decimal(0)) < 0:
                issue(
                    "negative_fundamental",
                    "fundamentals_monthly.csv",
                    f"line {index + 2}, {column}",
                )
    for index, row in enumerate(tables.get("security_identifiers.csv", [])):
        if row.get("valid_to") and row["valid_to"] < row.get("valid_from", ""):
            issue("invalid_identifier_interval", "security_identifiers.csv", f"line {index + 2}")
    sorted_findings = [findings[key] for key in sorted(findings)]
    return {
        "report_schema_version": "1.0.0",
        "classification": "SYNTHETIC_DEVELOPMENT_ONLY",
        "files": files,
        "calendar": calendar_report,
        "reconciliation": {
            "method": "(close[t] + distribution[t]) / close[t-1] - 1; no splits",
            "arithmetic": "Python Decimal, default precision 28; no binary floats",
            "return_absolute_tolerance": str(RETURN_TOLERANCE),
            "index_absolute_tolerance": str(INDEX_TOLERANCE),
            "holding_weight_absolute_tolerance": str(HOLDING_WEIGHT_TOLERANCE),
            "model_weight_absolute_tolerance": "0",
            "maximum_return_absolute_error": str(maximum_return_error),
            "maximum_index_absolute_error": str(maximum_index_error),
            "compared_return_observations": reconciled,
            "expected_initial_blank_returns": blank_initial,
        },
        "findings": sorted_findings,
        "error_count": sum(
            item["count"] for item in sorted_findings if item["severity"] == "error"
        ),
        "warning_count": sum(
            item["count"] for item in sorted_findings if item["severity"] == "warning"
        ),
        "limitations": [
            "All prices, rates, performance, fund AUM, holdings, and benchmarks are fabricated.",
            "Monday-Friday calendar includes exchange holidays; not an exchange trading calendar.",
            "No split examples; split_ratio other than 1 is rejected rather than inferred.",
            "Constituent IDs are fictional placeholders outside the security master.",
            "Source model weights are examples; no actual client accounts or holdings exist.",
            "Validation findings are evidence, not data publication approval; "
            "no files are repaired.",
        ],
    }


def inventory_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Synthetic data inventory",
        "",
        "Generated by `python RIA-DataPipeline/scripts/discover_data.py`. "
        "All observations are **SYNTHETIC DEVELOPMENT ONLY**.",
        "Source files are read without modification; "
        "`starter_analytics.py` is hashed but never executed.",
        "",
        "Historical prompt counts are superseded by these observed counts.",
        "",
        "| File | Bytes | Data rows | Duplicate keys |",
        "|---|---:|---:|---:|",
    ]
    for name, info in report["files"].items():
        lines.append(
            f"| `{name}` | {info['bytes']:,} | {info.get('rows', '-')} | "
            f"{info.get('duplicate_keys', '-')} |"
        )
    lines += ["", "## Date and calendar coverage", ""]
    cal = report["calendar"]
    lines.append(
        f"Observed daily interval: {cal['minimum']} through {cal['maximum']}; "
        f"{cal['observed_sessions']:,} unique dates and "
        f"{cal['expected_weekdays']:,} expected weekdays."
    )
    lines.append(
        "This is a synthetic Monday-Friday calendar including exchange holidays. "
        "It is not evidence of actual trading sessions."
    )
    lines += [
        "",
        "| File | Date field | Minimum | Maximum | Unique dates |",
        "|---|---|---|---|---:|",
    ]
    for name, info in report["files"].items():
        for column, coverage in info.get("date_coverage", {}).items():
            lines.append(
                f"| `{name}` | `{column}` | {coverage['minimum']} | "
                f"{coverage['maximum']} | {coverage['unique']} |"
            )
    lines += ["", "## Classifications and provenance", ""]
    for name, info in report["files"].items():
        if "categories" in info:
            lines.append(f"- `{name}`: `{json.dumps(info['categories'], sort_keys=True)}`")
    lines += [
        "",
        "## Missing values",
        "",
        "All CSV columns were scanned. Fields omitted below have zero blanks.",
        "",
    ]
    for name, info in report["files"].items():
        blanks = {key: count for key, count in info.get("missing_values", {}).items() if count}
        if blanks:
            lines.append(f"- `{name}`: `{json.dumps(blanks, sort_keys=True)}`")
    lines += [
        "",
        "First-observation total returns are expected blanks; open-ended identifier "
        "valid_to values are expected blanks. Other missing fields fail validation.",
        "",
        "## Financial reconciliation",
        "",
    ]
    for key, value in report["reconciliation"].items():
        lines.append(f"- {key}: `{value}`")
    lines += [
        "",
        "Close prices are serialized to 6 decimals, returns to 10, and index levels to 8. "
        "A 1e-6 absolute tolerance is explicit and checked; any larger discrepancy fails "
        "validation. Decimal arithmetic avoids floating-point money calculations. "
        "Sample fund weights permit 1e-9 source-rounding error; model weights must "
        "sum exactly to 1. No normalization or correction occurs.",
        "",
        "## Data quality findings",
        "",
        f"Errors: **{report['error_count']}**. Warnings: **{report['warning_count']}**.",
        "",
    ]
    if not report["findings"]:
        lines.append(
            "No failing rules detected under the documented synthetic-data contract. "
            "This is not production-data approval."
        )
    for finding in report["findings"]:
        lines.append(
            f"- {finding['severity']}: `{finding['code']}` in `{finding['file']}` "
            f"({finding['count']}): {'; '.join(finding['examples'])}"
        )
    lines += ["", "## Limitations", ""] + [f"- {item}" for item in report["limitations"]]
    lines += ["", "## SHA-256 manifest", "", "| File | SHA-256 |", "|---|---|"]
    for name, info in report["files"].items():
        lines.append(f"| `{name}` | `{info['sha256']}` |")
    lines += [
        "",
        "Complete per-column null counts, per-security calendar coverage, weight totals, "
        "schema columns and findings are retained in "
        "`RIA-DataPipeline/docs/data-quality.json`.",
        "",
    ]
    return "\n".join(lines)


def dictionary_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Source data dictionary",
        "",
        "Observed CSV schemas, generated from the immutable synthetic package. "
        "All financial content is fabricated. Decimal fractions and percentage points "
        "are distinguished below.",
        "",
    ]
    for name, info in report["files"].items():
        if "columns" not in info:
            continue
        key = ", ".join(KEYS.get(name, ()))
        lines += [
            f"## {name}",
            "",
            f"Discovery key: `{key}`. This does not authorize production publication.",
            "",
            "| Column | Type | Meaning |",
            "|---|---|---|",
        ]
        for column in info["columns"]:
            dtype = "Decimal" if column in NUMERIC else "ISO date" if column in DATES else "string"
            if column == "volume":
                dtype = "integer"
            if column == "is_synthetic":
                dtype = "literal True"
            lines.append(
                f"| `{column}` | {dtype} | "
                f"{DESCRIPTIONS.get(column, 'Unrecognized field; requires review.')} |"
            )
        lines.append("")
    lines += [
        "## Non-CSV sources",
        "",
        "`README.md` documents provenance and financial conventions. "
        "`starter_analytics.py` is preserved source code, inventoried and hashed without "
        "execution. Its pandas/NumPy calculations are historical examples, "
        "not the validated application engine.",
        "",
        "## Interface boundary",
        "",
        "These are source-file schemas, not a stable application API. Phase 1 must stage, "
        "validate and explicitly publish versioned datasets. RIA-App must consume the "
        "pipeline's versioned API, never source CSVs or pipeline database tables.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    repo = Path(__file__).resolve().parents[3]
    parser.add_argument("--data-dir", type=Path, default=repo / "RIA-Data")
    parser.add_argument(
        "--output", type=Path, default=repo / "RIA-DataPipeline/docs/data-quality.json"
    )
    parser.add_argument("--inventory", type=Path, default=repo / "DATA_INVENTORY.md")
    parser.add_argument("--dictionary", type=Path, default=repo / "DATA_DICTIONARY.md")
    parser.add_argument(
        "--check", action="store_true", help="Compare regenerated reports without writing"
    )
    args = parser.parse_args()
    if not args.data_dir.is_dir():
        parser.error(f"Data directory does not exist: {args.data_dir}")
    source = args.data_dir.resolve()
    outputs = {
        args.output: "\n".join([json.dumps(discover(source), indent=2, sort_keys=True), ""]),
    }
    report = json.loads(outputs[args.output])
    outputs[args.inventory] = inventory_markdown(report)
    outputs[args.dictionary] = dictionary_markdown(report)
    mismatch = False
    for path, content in outputs.items():
        if path.resolve().is_relative_to(source):
            parser.error("Output paths must be outside the immutable data directory")
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                print(f"Report differs: {path}")
                mismatch = True
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
    print(
        f"Inspected {len(report['files'])} files; errors={report['error_count']}, "
        f"warnings={report['warning_count']}"
    )
    return 1 if report["error_count"] or mismatch else 0


if __name__ == "__main__":
    raise SystemExit(main())
