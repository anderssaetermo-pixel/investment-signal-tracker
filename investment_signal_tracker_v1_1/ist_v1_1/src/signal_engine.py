"""Explainable trend/momentum ranking. Scores are not probabilities."""
from __future__ import annotations
import numpy as np
import pandas as pd

MIN_OBSERVATIONS = 210


def calculate_metrics(close: pd.Series) -> dict:
    prices = pd.to_numeric(close, errors="coerce").dropna().astype(float)
    prices = prices[~prices.index.duplicated(keep="last")].sort_index()
    if len(prices) < MIN_OBSERVATIONS:
        raise ValueError(f"Trenger minst {MIN_OBSERVATIONS} observasjoner; fikk {len(prices)}")
    if (prices <= 0).any():
        raise ValueError("Prisrekken inneholder ugyldige priser")

    last = float(prices.iloc[-1])
    sma50 = float(prices.tail(50).mean())
    sma200 = float(prices.tail(200).mean())
    mom20 = last / float(prices.iloc[-21]) - 1
    mom63 = last / float(prices.iloc[-64]) - 1
    mom126 = last / float(prices.iloc[-127]) - 1
    returns = prices.pct_change().dropna()
    vol = float(returns.tail(63).std(ddof=1) * np.sqrt(252))
    if not np.isfinite(vol) or vol <= 0:
        raise ValueError("Kan ikke beregne volatilitet")

    # Four transparent votes; no fitted or implied probability.
    votes = [last > sma200, sma50 > sma200, mom63 > 0, mom126 > 0]
    score = sum(1 if v else -1 for v in votes)
    risk_adjusted_momentum = mom126 / vol
    # Penalize high volatility; used only to order candidates, not as a return forecast.
    ranking_score = (0.65 * risk_adjusted_momentum) + (0.35 * (score / 4))

    if score >= 2 and last > sma50:
        signal = "KJØPSKANDIDAT"
    elif score <= -2 and last < sma50:
        signal = "UNNGÅ / VURDER SALG"
    else:
        signal = "AVVENT"

    return {
        "Signal": signal,
        "Score": int(score),
        "Rangeringsscore": float(ranking_score),
        "Momentum 20d": float(mom20),
        "Momentum 63d": float(mom63),
        "Momentum 126d": float(mom126),
        "Volatilitet 63d": float(vol),
        "Kurs over SMA200": bool(last > sma200),
        "SMA50 over SMA200": bool(sma50 > sma200),
        "Siste kurs": last,
        "Dato": prices.index[-1],
    }


def rank_universe(price_data: pd.DataFrame, names: dict[str, str]) -> tuple[pd.DataFrame, dict[str, str]]:
    rows, errors = [], {}
    for symbol in price_data.columns:
        series = price_data[symbol].dropna()
        try:
            metrics = calculate_metrics(series)
            metrics["Ticker"] = symbol
            metrics["Navn"] = names.get(symbol, symbol)
            rows.append(metrics)
        except Exception as exc:
            errors[symbol] = str(exc)
    if not rows:
        return pd.DataFrame(), errors
    result = pd.DataFrame(rows).sort_values("Rangeringsscore", ascending=False).reset_index(drop=True)
    return result, errors
