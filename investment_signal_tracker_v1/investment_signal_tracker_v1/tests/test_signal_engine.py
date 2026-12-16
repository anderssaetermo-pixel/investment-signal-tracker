import pandas as pd
import pytest
from src.signal_engine import calculate_signal


def test_uptrend_is_positive():
    prices = pd.Series([100 + i for i in range(100)])
    result = calculate_signal(prices)
    assert result["Signal"] == "Positivt"
    assert result["Score"] == 4


def test_downtrend_is_negative():
    prices = pd.Series([200 - i for i in range(100)])
    result = calculate_signal(prices)
    assert result["Signal"] == "Negativt"
    assert result["Score"] == -4


def test_requires_enough_data():
    with pytest.raises(ValueError):
        calculate_signal(pd.Series([100, 101, 102]))
