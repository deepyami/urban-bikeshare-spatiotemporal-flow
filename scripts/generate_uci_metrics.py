#!/usr/bin/env python3
"""Export browser-ready temporal metrics from the UCI Bike Sharing Dataset."""

import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read_csv(path, required_columns):
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        missing = set(required_columns) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path} is missing required columns: {', '.join(sorted(missing))}")
        return list(reader)


def mean_records(rows, group_column, value_columns):
    totals = defaultdict(lambda: {column: 0 for column in value_columns})
    counts = defaultdict(int)
    for row in rows:
        key = int(row[group_column])
        counts[key] += 1
        for column in value_columns:
            totals[key][column] += int(row[column])
    return [
        {
            group_column: key,
            **{column: round(totals[key][column] / counts[key], 1) for column in value_columns},
        }
        for key in sorted(totals)
    ]


def build_daily_demand(rows):
    daily = sorted(
        (
            {"date": row["dteday"], "cnt": int(row["cnt"])}
            for row in rows
        ),
        key=lambda row: row["date"],
    )
    result = []
    for index, row in enumerate(daily):
        history = [item["cnt"] for item in daily[max(0, index - 7):index]]
        baseline = round(statistics.median(history), 1) if len(history) == 7 else None
        is_anomaly = False
        if baseline is not None:
            deviations = [abs(value - baseline) for value in history]
            mad = statistics.median(deviations)
            threshold = max(3 * 1.4826 * mad, baseline * 0.35, 100)
            is_anomaly = abs(row["cnt"] - baseline) > threshold
        result.append(
            {
                **row,
                "baseline": baseline,
                "is_anomaly": is_anomaly,
            }
        )
    return result


def generate(hour_path, day_path, output_path):
    hour_rows = read_csv(
        hour_path,
        {"workingday", "hr", "casual", "registered", "cnt"},
    )
    day_rows = read_csv(
        day_path,
        {"dteday", "weathersit", "casual", "registered", "cnt"},
    )

    hourly_by_day = defaultdict(lambda: {column: 0 for column in ("casual", "registered", "cnt")})
    hourly_counts = defaultdict(int)
    for row in hour_rows:
        key = (int(row["workingday"]), int(row["hr"]))
        hourly_counts[key] += 1
        for column in ("casual", "registered", "cnt"):
            hourly_by_day[key][column] += int(row[column])
    hourly_stats = [
        {
            "workingday": workingday,
            "hr": hour,
            **{
                column: round(hourly_by_day[(workingday, hour)][column] / hourly_counts[(workingday, hour)], 1)
                for column in ("casual", "registered", "cnt")
            },
        }
        for workingday, hour in sorted(hourly_by_day)
    ]

    weather_stats = mean_records(day_rows, "weathersit", ("casual", "registered", "cnt"))
    daily_demand = build_daily_demand(day_rows)
    output = {
        "overview": {
            "total_rides": sum(int(row["cnt"]) for row in hour_rows),
            "registered_rides": sum(int(row["registered"]) for row in hour_rows),
            "casual_rides": sum(int(row["casual"]) for row in hour_rows),
            "date_range": [
                min(row["dteday"] for row in day_rows),
                max(row["dteday"] for row in day_rows),
            ],
        },
        "workingday_hourly": [row for row in hourly_stats if row["workingday"] == 1],
        "weekend_hourly": [row for row in hourly_stats if row["workingday"] == 0],
        "weather_impact": weather_stats,
        "daily_demand": daily_demand,
        "anomalies": [row for row in daily_demand if row["is_anomaly"]],
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as destination:
        json.dump(output, destination, ensure_ascii=False, indent=2)
        destination.write("\n")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hour", type=Path, default=ROOT / "bike+sharing+dataset" / "hour.csv")
    parser.add_argument("--day", type=Path, default=ROOT / "bike+sharing+dataset" / "day.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "uci_metrics.json")
    args = parser.parse_args()
    result = generate(args.hour, args.day, args.output)
    print(
        f"Generated {args.output}: {result['overview']['total_rides']:,} hourly rides, "
        f"{len(result['anomalies'])} flagged daily anomalies."
    )


if __name__ == "__main__":
    main()
