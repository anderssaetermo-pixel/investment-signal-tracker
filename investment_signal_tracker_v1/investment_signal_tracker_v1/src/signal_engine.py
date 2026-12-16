"""Enkel og forklarbar signalmotor for historiske sluttkurser."""

import math
import pandas as pd


def calculate_signal(close: pd.Series) -> dict:
    """
    Beregner et enkelt signal fra daglige sluttkurser.

    Score:
      +1/-1 for kurs over/under SMA50
      +1/-1 for 20-dagers momentum
      +1/-1 for 60-dagers momentum
      +1/-1 for kort trend (SMA20 over/under SMA50)

    Dette er en heuristikk, ikke en statistisk sannsynlighet.
    """
    prices = pd.to_numeric(close, errors="coerce").dropna().astype(float)

    if len(prices) < 60:
        raise ValueError(
            f"For få observasjoner: trenger minst 60 handelsdager, fikk {len(prices)}."
        )
    if (prices <= 0).any():
        raise ValueError("Prisdata inneholder null eller negative verdier.")

    last = float(prices.iloc[-1])
    sma20 = float(prices.tail(20).mean())
    sma50 = float(prices.tail(50).mean())
    ret20 = float(last / prices.iloc[-21] - 1)
    ret60 = float(last / prices.iloc[-61] - 1) if len(prices) >= 61 else float("nan")

    daily_returns = prices.pct_change().dropna()
    vol20 = float(daily_returns.tail(20).std() * math.sqrt(252))

    score = 0
    score += 1 if last > sma50 else -1
    score += 1 if ret20 > 0 else -1
    score += 1 if ret60 > 0 else -1
    score += 1 if sma20 > sma50 else -1

    if score >= 2:
        signal = "Positivt"
    elif score <= -2:
        signal = "Negativt"
    else:
        signal = "Nøytralt"

    return {
        "Signal": signal,
        "Score": score,
        "Avkastning 20d": f"{ret20:.1%}",
        "Avkastning 60d": f"{ret60:.1%}" if not math.isnan(ret60) else "Ikke nok data",
        "Volatilitet 20d": f"{vol20:.1%}",
        "Over/under SMA50": "Over" if last > sma50 else "Under",
    }
