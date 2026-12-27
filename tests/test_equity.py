"""Тесты кривой капитала и просадки — те же формулы, что в рейтинге."""

from __future__ import annotations

import numpy as np

from analiz.metrics import compute_strategy_metrics, drawdown_curve, equity_curve, max_drawdown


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
