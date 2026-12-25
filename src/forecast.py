"""Night orders for the next four weeks.

Only calendar features are used (night number and weekday). They are known in advance, so nothing
from the future can leak into training. Two simple baselines decide whether a model is worth using.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from src.config import LAST_DAY, LAUNCH

TEST_NIGHTS, HORIZON = 14, 28


def daily_night_orders(orders):
    night = orders[(orders["period"] == "night") & (orders["since_launch"] == 1)]
    return night.groupby("order_date").size().reindex(pd.date_range(LAUNCH, LAST_DAY), fill_value=0).astype(float)


def features(dates):
    table = pd.DataFrame({"night_number": (dates - LAUNCH).days}, index=dates)
    for day in range(7):
        table[f"weekday_{day}"] = (dates.day_of_week == day).astype(int)
    return table


def fit_predict(model, train, dates):
    return model.fit(features(train.index), train).predict(features(dates))


MODELS = {
    "Baseline: average of last 14 nights": lambda train, dates: np.repeat(train.iloc[-14:].mean(), len(dates)),
    "Baseline: same weekday last week": lambda train, dates: np.resize(train.iloc[-7:], len(dates)),
    "Linear Regression": lambda train, dates: fit_predict(LinearRegression(), train, dates),
    "Random Forest": lambda train, dates: fit_predict(
        RandomForestRegressor(n_estimators=200, min_samples_leaf=3, random_state=42), train, dates),
}


def backtest(series):
    """Train on the past, test on the next 14 nights. Done twice, so one lucky fortnight cannot decide."""
    rows, errors = [], {}
    for name, model in MODELS.items():
        mae, rmse, misses = [], [], []
        for cut in (len(series) - 2 * TEST_NIGHTS, len(series) - TEST_NIGHTS):
            train, test = series.iloc[:cut], series.iloc[cut:cut + TEST_NIGHTS]
            predicted = model(train, test.index)
            mae.append(mean_absolute_error(test, predicted))
            rmse.append(root_mean_squared_error(test, predicted))
            misses.append(test.to_numpy() - predicted)
        errors[name] = np.concatenate(misses)
        rows.append({"model": name, "MAE": np.mean(mae), "RMSE": np.mean(rmse)})
    return pd.DataFrame(rows).sort_values("MAE").reset_index(drop=True), errors


def forecast(orders):
    series = daily_night_orders(orders)
    scores, errors = backtest(series)
    best = scores["model"].iloc[0]
    dates = pd.date_range(LAST_DAY + pd.Timedelta(days=1), periods=HORIZON)
    predicted = np.maximum(MODELS[best](series, dates), 0)
    margin = 1.96 * np.sqrt(np.mean(errors[best] ** 2))
    daily = pd.DataFrame({"date": dates, "forecast": predicted, "low": np.maximum(predicted - margin, 0),
                          "high": predicted + margin})
    daily["week_no"] = 17 + np.arange(HORIZON) // 7
    return {"history": series, "scores": scores, "best": best, "daily": daily,
            "weekly": daily.groupby("week_no")["forecast"].sum()}
