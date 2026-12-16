"""Simple historical diagnostic. Signals use data available at close; trades start next day."""
import numpy as np
import pandas as pd
from .signal_engine import MIN_OBSERVATIONS


def backtest_long_only(close: pd.Series, threshold: int = 2, cost_bps: float = 10) -> dict:
    p = pd.to_numeric(close, errors="coerce").dropna().astype(float).sort_index()
    if len(p) < MIN_OBSERVATIONS + 30:
        raise ValueError(f"Trenger minst {MIN_OBSERVATIONS + 30} observasjoner for test")
    r = p.pct_change()
    sma50 = p.rolling(50).mean()
    sma200 = p.rolling(200).mean()
    mom63 = p / p.shift(63) - 1
    mom126 = p / p.shift(126) - 1
    score = (
        (p > sma200).astype(int) * 2 - 1
        + (sma50 > sma200).astype(int) * 2 - 1
        + (mom63 > 0).astype(int) * 2 - 1
        + (mom126 > 0).astype(int) * 2 - 1
    )
    # Shift one day: today's close-derived signal is not allowed to earn today's return.
    position = (score >= threshold).astype(float).shift(1).fillna(0.0)
    turnover = position.diff().abs().fillna(position.abs())
    strategy = position * r - turnover * (cost_bps / 10000)
    strategy = strategy.dropna()
    benchmark = r.reindex(strategy.index).fillna(0)
    if strategy.empty:
        raise ValueError("Ingen gyldige testobservasjoner")

    def stats(series):
        wealth = (1 + series).cumprod()
        years = max(len(series) / 252, 1 / 252)
        cagr = float(wealth.iloc[-1] ** (1 / years) - 1)
        vol = float(series.std(ddof=1) * np.sqrt(252)) if len(series) > 1 else 0.0
        sharpe = float(series.mean() / series.std(ddof=1) * np.sqrt(252)) if series.std(ddof=1) > 0 else 0.0
        dd = wealth / wealth.cummax() - 1
        return {"Totalavkastning": float(wealth.iloc[-1] - 1), "Årlig avkastning (CAGR)": cagr,
                "Årlig volatilitet": vol, "Sharpe (enkel)": sharpe,
                "Maks. fall": float(dd.min())}

    return {"Strategi": stats(strategy), "Kjøp og hold": stats(benchmark),
            "Antall dager investert": int(position.reindex(strategy.index).sum()),
            "Antall posisjonsendringer": int(turnover.reindex(strategy.index).gt(0).sum()),
            "Start": str(strategy.index[0].date()), "Slutt": str(strategy.index[-1].date())}
