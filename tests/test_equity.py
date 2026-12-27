"""Тесты кривой капитала и просадки — те же формулы, что в рейтинге."""

from __future__ import annotations

import numpy as np
import pandas as pd

from analiz.metrics import (
    compute_strategy_metrics,
    drawdown_curve,
    equity_curve,
    intersect_indexes,
    max_drawdown,
)


def test_equity_curve_compounds_daily_pct():
    np.testing.assert_allclose(equity_curve([10.0, 10.0]), [1.1, 1.21])


def test_drawdown_is_zero_on_new_highs():
    equity = np.array([1.0, 1.2, 1.5])
    np.testing.assert_allclose(drawdown_curve(equity), [0.0, 0.0, 0.0])


def test_drawdown_from_peak():
    equity = np.array([1.0, 1.2, 0.9])
    dd = drawdown_curve(equity)
    np.testing.assert_allclose(dd, [0.0, 0.0, 0.9 / 1.2 - 1.0])
    assert max_drawdown(equity) == dd.min()


def test_max_drawdown_matches_rank_metric():
    returns = [10.0, -50.0, 10.0]
    equity = equity_curve(returns)
    metrics = compute_strategy_metrics(returns)
    assert metrics['max_drawdown_pct'] == round(max_drawdown(equity) * 100.0, 3)


def test_intersect_indexes_keeps_only_shared_sorted_dates():
    a = pd.date_range('2024-01-01', periods=5, freq='D')
    b = pd.date_range('2024-01-03', periods=5, freq='D')
    c = pd.date_range('2024-01-04', periods=4, freq='D')
    common = intersect_indexes([a, b, c])
    assert list(common) == list(pd.date_range('2024-01-04', periods=2, freq='D'))


def test_intersect_indexes_empty_on_no_overlap():
    a = pd.date_range('2024-01-01', periods=2, freq='D')
    b = pd.date_range('2024-02-01', periods=2, freq='D')
    assert len(intersect_indexes([a, b])) == 0
