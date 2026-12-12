"""Backtest hourly UCI demand and optionally forecast supplied future hours."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


ROOT = Path(__file__).resolve().parents[1]
CATEGORICAL = ["hr", "weekday", "workingday", "season", "weathersit"]
FEATURES = [*CATEGORICAL, "temp"]
SEED = 42


def read_hours(path, *, training):
    columns = ["dteday", *FEATURES]
    if training:
        columns.append("cnt")
    data = pd.read_csv(path, usecols=columns)
    if data.empty or data[columns].isna().any().any():
        raise ValueError(f"{path} must contain complete hourly observations")
    if not data.hr.isin(range(24)).all():
        raise ValueError("hr must be an integer from 0 to 23")
    timestamps = pd.to_datetime(data.pop("dteday"), format="%Y-%m-%d") + pd.to_timedelta(data.hr, unit="h")
    return data.set_index(timestamps.rename("timestamp"), verify_integrity=True).sort_index()


def historical_mean(train, test):
    means = train.groupby(["weekday", "hr"]).cnt.mean()
    predictions = means.reindex(pd.MultiIndex.from_frame(test[["weekday", "hr"]])).to_numpy()
    by_hour = test.hr.map(train.groupby("hr").cnt.mean()).fillna(train.cnt.mean())
    return np.where(np.isnan(predictions), by_hour, predictions)


def forest_model():
    return RandomForestRegressor(n_estimators=120, min_samples_leaf=4, random_state=SEED, n_jobs=1)


def scores(actual, predicted):
    return {
        "rmse": round(float(np.sqrt(mean_squared_error(actual, predicted))), 4),
        "mae": round(float(mean_absolute_error(actual, predicted)), 4),
    }


def backtest(data):
    # Calendar boundaries keep whole days together even when UCI has missing hours.
    quarter = data.index.to_period("Q")
    test_quarters = quarter.unique()[-4:]
    if len(test_quarters) < 4 or quarter.min() >= test_quarters[0]:
        raise ValueError("Need training history before the four validation quarters")
    folds = []
    held_out = []
    importances = []
    for period in test_quarters:
        train = data.loc[quarter < period]
        test = data.loc[quarter == period]
        ridge = make_pipeline(
            ColumnTransformer([
                ("categories", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
                ("temperature", StandardScaler(), ["temp"]),
            ]),
            Ridge(alpha=1.0, solver="lsqr"),
        )
        ridge.fit(train[FEATURES], train.cnt)
        forest = forest_model().fit(train[FEATURES], train.cnt)
        predictions = pd.DataFrame({
            "historical_mean": historical_mean(train, test),
            "ridge": ridge.predict(test[FEATURES]).clip(min=0),
            "random_forest": forest.predict(test[FEATURES]),
        }, index=test.index)
        importance = permutation_importance(
            forest, test[FEATURES], test.cnt, scoring="neg_root_mean_squared_error",
            n_repeats=5, random_state=SEED,
        )
        importances.append(importance.importances_mean)
        folds.append({
            "validation_quarter": str(period),
            "train_start": train.index.min().isoformat(), "train_end": train.index.max().isoformat(),
            "test_start": test.index.min().isoformat(), "test_end": test.index.max().isoformat(),
            "train_hours": len(train), "test_hours": len(test),
            "scores": {name: scores(test.cnt, predictions[name]) for name in predictions},
        })
        held_out.append(predictions)
    predictions = pd.concat(held_out)
    actual = data.loc[predictions.index, "cnt"]
    ranking = pd.Series(np.mean(importances, axis=0), index=FEATURES).sort_values(ascending=False)
    return {
        "target": "cnt", "unit": "rides per hour", "features": FEATURES,
        "sklearn_version": sklearn.__version__, "held_out_hours": len(actual),
        "pooled_scores": {name: scores(actual, predictions[name]) for name in predictions},
        "forest_permutation_mean_rmse_increase": ranking.round(4).to_dict(),
        "folds": folds,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hour", type=Path, default=ROOT / "bike+sharing+dataset" / "hour.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "demand_forecast.json")
    parser.add_argument("--future", type=Path, help="CSV of future hours with calendar and weather inputs")
    parser.add_argument("--predictions", type=Path, help="Output CSV for --future")
    args = parser.parse_args()
    if bool(args.future) != bool(args.predictions):
        parser.error("supply --future and --predictions together")
    data = read_hours(args.hour, training=True)
    if args.future:
        future = read_hours(args.future, training=False)
        if future.index.min() <= data.index.max():
            parser.error("future hours must follow the training history")
        model = forest_model().fit(data[FEATURES], data.cnt)
        forecast = pd.Series(model.predict(future[FEATURES]), index=future.index, name="predicted_cnt")
        args.predictions.parent.mkdir(parents=True, exist_ok=True)
        forecast.to_csv(args.predictions)
    report = backtest(data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["pooled_scores"], indent=2))


if __name__ == "__main__":
    main()
