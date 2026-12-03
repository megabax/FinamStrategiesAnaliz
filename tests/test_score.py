"""Тесты взвешенного score рейтинга."""

from __future__ import annotations

import pandas as pd
import pytest

from analiz.metrics import add_weighted_score, parse_score_weights


def _rows(*metrics: dict) -> pd.DataFrame:
    base = {
        'strategy_id': 0,
        'cagr_pct': 10.0,
        'max_drawdown_pct': -10.0,
        'sharpe': 1.0,
        'sortino': 1.0,
        'calmar': 1.0,
    }
    records = []
    for i, extra in enumerate(metrics, start=1):
        row = dict(base)
        row.update(extra)
        row['strategy_id'] = i
        records.append(row)
    return pd.DataFrame(records)


def test_parse_score_weights_default():
    weights = parse_score_weights(None)
    assert weights['sharpe'] == 0.35
    assert abs(sum(weights.values()) - 1.0) < 1e-9


def test_parse_score_weights_custom():
    weights = parse_score_weights('sharpe=0.4, calmar=0.6')
    assert weights == {'sharpe': 0.4, 'calmar': 0.6}


def test_parse_score_weights_rejects_unknown():
    with pytest.raises(ValueError, match='Неизвестная метрика'):
        parse_score_weights('foo=1')


def test_higher_sharpe_wins_when_others_equal():
    df = _rows({'sharpe': 0.2}, {'sharpe': 2.0})
    scored = add_weighted_score(df, {'sharpe': 1.0})
    assert scored.loc[scored['strategy_id'] == 2, 'score'].iloc[0] > \
        scored.loc[scored['strategy_id'] == 1, 'score'].iloc[0]


def test_shallower_drawdown_scores_higher():
    df = _rows({'max_drawdown_pct': -40.0}, {'max_drawdown_pct': -5.0})
    scored = add_weighted_score(df, {'drawdown': 1.0})
    assert scored.loc[scored['strategy_id'] == 2, 'score'].iloc[0] > \
        scored.loc[scored['strategy_id'] == 1, 'score'].iloc[0]


def test_score_is_100_for_best_on_all_metrics():
    df = _rows(
        {'sharpe': 0.1, 'calmar': 0.1, 'cagr_pct': 1.0, 'sortino': 0.1, 'max_drawdown_pct': -50.0},
        {'sharpe': 3.0, 'calmar': 4.0, 'cagr_pct': 40.0, 'sortino': 3.0, 'max_drawdown_pct': -3.0},
    )
    scored = add_weighted_score(df)
    assert scored.loc[scored['strategy_id'] == 2, 'score'].iloc[0] == 100.0
    assert scored.loc[scored['strategy_id'] == 1, 'score'].iloc[0] == 50.0


def test_nan_metric_renormalizes_remaining_weights():
    df = pd.DataFrame({
        'strategy_id': [1, 2],
        'sharpe': [1.0, 2.0],
        'calmar': [None, 1.0],
    })
    scored = add_weighted_score(df, {'sharpe': 0.5, 'calmar': 0.5})
    # у первой строки только sharpe: перцентиль 0.5 → score 50
    assert scored.loc[0, 'score'] == 50.0
    assert scored.loc[1, 'score'] == 100.0
