"""Forecast the next UCI system-wide rental count using completed hourly observations."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from sklearn.compose import ColumnTransformer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from scripts.forecast_demand import SEED, forest_model, historical_mean, scores


ROOT = Path(__file__).resolve().parent
CALENDAR = ["hr", "weekday", "workingday", "holiday", "season"]
CATEGORIES = [*CALENDAR, "weathersit_lag_1h"]
NUMERIC = ["temp_lag_1h", "cnt_lag_1h", "cnt_lag_24h"]
FEATURES = CATEGORIES + NUMERIC
LABELS = {
    "hr": "Hour of day", "weekday": "Day of week", "workingday": "Working day",
    "holiday": "Holiday", "season": "Season", "weathersit_lag_1h": "Last hour’s weather",
    "temp_lag_1h": "Last hour’s temperature", "cnt_lag_1h": "Rentals 1 hour ago",
    "cnt_lag_24h": "Rentals 24 hours ago",
}


def read_history(path):
    data = pd.read_csv(path, usecols=["dteday", "hr", "season", "holiday", "temp", "weathersit", "cnt"])
    if data.empty or data.isna().any().any() or not data.hr.isin(range(24)).all():
        raise ValueError("Expected complete UCI observations with an hour from 0 to 23")
    times = pd.to_datetime(data.pop("dteday"), format="%Y-%m-%d") + pd.to_timedelta(data.pop("hr"), unit="h")
    return data.set_index(times.rename("timestamp"), verify_integrity=True).sort_index()


def features_for(history, calendar):
    """Rows are indexed by target time t. Only calendar fields may come from t."""
    frame = calendar[["season", "holiday"]].copy()
    frame["hr"] = frame.index.hour
    frame["weekday"] = (frame.index.dayofweek + 1) % 7  # UCI Sunday = 0
    frame["workingday"] = ((frame.index.dayofweek < 5) & frame.holiday.eq(0)).astype(int)
    previous = history[["cnt", "weathersit", "temp"]].shift(freq="h").add_suffix("_lag_1h")
    yesterday = history.cnt.shift(freq="24h").rename("cnt_lag_24h")
    return frame.join(previous).join(yesterday)[FEATURES]


def backtest(history, features):
    quarters = history.index.to_period("Q")
    periods = quarters.unique()
    splitter = TimeSeriesSplit(n_splits=4, test_size=1)
    folds, predictions, importances = [], [], []
    for past, following in splitter.split(periods):
        train = features.loc[quarters.isin(periods[past])].dropna()
        test = features.loc[quarters.isin(periods[following])].dropna()
        if train.empty or test.empty:
            raise ValueError("Each fold needs observations with exact 1-hour and 24-hour history")
        actual = history.loc[train.index, "cnt"]
        ridge = make_pipeline(
            ColumnTransformer([
                ("categories", OneHotEncoder(handle_unknown="ignore"), CATEGORIES),
                ("numeric", StandardScaler(), NUMERIC),
            ]),
            Ridge(alpha=1.0, solver="lsqr"),
        ).fit(train, actual)
        forest = forest_model().fit(train, actual)
        # The benchmark can use every past count, even when that row lacks a lag.
        baseline_history = features.loc[quarters.isin(periods[past]), ["weekday", "hr"]].join(history.cnt)
        predicted = pd.DataFrame({
            "historical_mean": historical_mean(baseline_history, test),
            "ridge": np.maximum(0, ridge.predict(test)),
            "random_forest": forest.predict(test),
        }, index=test.index)
        observed = history.loc[test.index, "cnt"]
        importance = permutation_importance(forest, test, observed, n_repeats=5,
                                            scoring="neg_root_mean_squared_error", random_state=SEED)
        importances.append(importance.importances_mean)
        folds.append({
            "quarter": str(periods[following[0]]), "train_hours": len(train), "test_hours": len(test),
            "train_end": train.index.max().isoformat(), "test_start": test.index.min().isoformat(),
            "test_end": test.index.max().isoformat(), "observed_test_hours": int(quarters.isin(periods[following]).sum()),
            "scores": {name: scores(observed, predicted[name]) for name in predicted},
        })
        predictions.append(predicted)
    pooled = pd.concat(predictions)
    observed = history.loc[pooled.index, "cnt"]
    ranking = pd.Series(np.mean(importances, axis=0), index=FEATURES).sort_values(ascending=False)
    return {
        "target": "cnt", "horizon_hours": 1, "unit": "rides per hour", "held_out_hours": len(pooled),
        "pooled_scores": {name: scores(observed, pooled[name]) for name in pooled},
        "forest_permutation_mean_rmse_increase": ranking.round(4).to_dict(), "folds": folds,
    }


def save_chart(ranking, path):
    fig = Figure(figsize=(6.0, 3.75), layout="constrained", facecolor="#111a29")
    ax = fig.subplots()
    ax.set_facecolor("#111a29")
    bars = ax.barh([LABELS[key] for key in ranking], list(ranking.values()), height=0.55,
                   color=["#ff9a55", *(["#49c9d5"] * (len(ranking) - 1))])
    ax.invert_yaxis()
    ax.bar_label(bars, fmt="%.2f", padding=4, color="#e6edf7", fontsize=9)
    ax.axvline(0, color="#91a0b5", linewidth=0.7)
    ax.spines[:].set_visible(False)
    ax.tick_params(colors="#ccd7e8", length=0)
    ax.set_xlabel("Increase in held-out RMSE (rides per hour)", color="#ccd7e8", labelpad=8)
    ax.margins(x=0.15)
    fig.savefig(path, dpi=160)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hour", type=Path, default=ROOT / "bike+sharing+dataset" / "hour.csv")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "docs")
    parser.add_argument("--next-calendar", metavar=("SEASON", "HOLIDAY"), type=int, nargs=2,
                        help="Also predict the hour after the last observation using its UCI season and holiday flag")
    args = parser.parse_args()
    history = read_history(args.hour)
    features = features_for(history, history)
    if args.next_calendar:
        season, holiday = args.next_calendar
        if season not in range(1, 5) or holiday not in (0, 1):
            parser.error("SEASON must be 1–4 and HOLIDAY must be 0 or 1")
        time = history.index[-1] + pd.Timedelta(hours=1)
        calendar = pd.DataFrame({"season": [season], "holiday": [holiday]}, index=[time])
        next_hour = features_for(history, calendar)
        if next_hour.isna().any().any():
            parser.error("The next hour is missing an exact historical lag")
        train = features.dropna()
        model = forest_model().fit(train, history.loc[train.index, "cnt"])
        print(f"{time}: {model.predict(next_hour)[0]:.2f} expected rentals")
    report = backtest(history, features)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    save_chart(report["forest_permutation_mean_rmse_increase"], args.output_dir / "next_hour_importance.png")
    (args.output_dir / "next_hour_forecast.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(pd.DataFrame(report["pooled_scores"]).T.to_string(float_format="{:.2f}".format))


if __name__ == "__main__":
    main()
