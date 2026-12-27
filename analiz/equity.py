"""CLI: кривая капитала и просадка стратегии по истории из БД."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt

from analiz.forecast import load_strategy_series, parse_date_arg
from analiz.metrics import compute_strategy_metrics, drawdown_curve, equity_curve
from lib.save import create_session


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            'График состояния портфеля (equity) и просадки от пика (drawdown) '
            'по дневной истории стратегии из БД'
        ),
    )
    parser.add_argument(
        '-n', '--number',
        type=int,
        required=True,
        help='Номер стратегии (поле number на comon.ru)',
    )
    parser.add_argument(
        '--from-date',
        type=parse_date_arg,
        default=None,
        metavar='ДАТА',
        help='Начало периода (ГГГГ-ММ-ДД или ДД.ММ.ГГГГ)',
    )
    parser.add_argument(
        '--to-date',
        type=parse_date_arg,
        default=None,
        metavar='ДАТА',
        help='Конец периода',
    )
    parser.add_argument(
        '--no-show',
        action='store_true',
        help='Не открывать окно matplotlib',
    )
    return parser.parse_args()


def plot_equity_drawdown(strategy, series, equity, drawdown) -> None:
    fig, axes = plt.subplots(
        2, 1, figsize=(14, 8), sharex=True,
        gridspec_kw={'height_ratios': [2, 1]},
    )

    axes[0].plot(series.index, equity, color='steelblue', linewidth=1.6, label='Equity (старт = 1)')
    axes[0].set_title(f'№{strategy.number} {strategy.name}: капитал и просадка')
    axes[0].set_ylabel('Состояние портфеля')
    axes[0].legend(loc='upper left')
    axes[0].grid(True)

    dd_pct = drawdown * 100.0
    axes[1].plot(series.index, dd_pct, color='firebrick', linewidth=1.2, label='Drawdown')
    axes[1].fill_between(series.index, dd_pct, 0.0, color='firebrick', alpha=0.25)
    axes[1].axhline(0.0, color='gray', linewidth=0.8)
    axes[1].set_xlabel('Дата')
    axes[1].set_ylabel('Просадка, %')
    axes[1].legend(loc='lower left')
    axes[1].grid(True)

    fig.tight_layout()
    plt.show()


def main() -> int:
    args = parse_args()
    session = create_session()
    try:
        strategy, series = load_strategy_series(session, args.number, args.from_date, args.to_date)
    except LookupError as exc:
        print(exc)
        return 1
    finally:
        session.close()

    if len(series) < 2:
        print(f'Недостаточно истории для №{strategy.number} ({strategy.name}).')
        return 1

    equity = equity_curve(series.to_numpy())
    drawdown = drawdown_curve(equity)
    metrics = compute_strategy_metrics(series.to_numpy())

    print(f'Стратегия №{strategy.number}: {strategy.name}')
    print(
        f'Период: {series.index.min():%d.%m.%Y} — {series.index.max():%d.%m.%Y}, '
        f'{len(series)} дней',
    )
    print(f'Equity на конец: {float(equity[-1]):.4f} (старт = 1)')
    if metrics:
        cagr = metrics['cagr_pct']
        mdd = metrics['max_drawdown_pct']
        print(f'CAGR: {cagr if cagr is not None else "—"}%')
        print(f'Max drawdown: {mdd if mdd is not None else "—"}%')
        print(f'Sharpe: {metrics["sharpe"] if metrics["sharpe"] is not None else "—"}')

    if not args.no_show:
        plot_equity_drawdown(strategy, series, equity, drawdown)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
