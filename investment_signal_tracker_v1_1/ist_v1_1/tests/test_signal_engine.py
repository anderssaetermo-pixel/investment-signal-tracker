import pandas as pd
import pytest
from src.signal_engine import calculate_metrics
from src.backtest import backtest_long_only


def test_uptrend_scores_positive():
    p = pd.Series([100 + i * 0.5 for i in range(260)], index=pd.date_range("2020-01-01", periods=260, freq="B"))
    result = calculate_metrics(p)
    assert result["Score"] == 4
    assert result["Signal"] == "KJØPSKANDIDAT"


def test_downtrend_scores_negative():
    p = pd.Series([300 - i * 0.5 for i in range(260)], index=pd.date_range("2020-01-01", periods=260, freq="B"))
    result = calculate_metrics(p)
    assert result["Score"] == -4
    assert result["Signal"] == "UNNGÅ / VURDER SALG"


def test_requires_minimum_history():
    with pytest.raises(ValueError):
        calculate_metrics(pd.Series(range(50)))


def test_backtest_returns_both_comparisons():
    p = pd.Series([100 + i * 0.2 for i in range(400)], index=pd.date_range("2020-01-01", periods=400, freq="B"))
    result = backtest_long_only(p)
    assert "Strategi" in result and "Kjøp og hold" in result
