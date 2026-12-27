"""CLI: несколько стратегий на одном графике — equity и drawdown."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt
import pandas as pd

from analiz.forecast import load_strategy_series, parse_date_arg
from analiz.metrics import (
    compute_strategy_metrics,
    drawdown_curve,
    equity_curve,
    intersect_indexes,
)
from lib.save import create_session
from models.strategies import Strategy


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            'Сравнение нескольких стратегий на одном графике: кривые капитала и просадки. '
            'Номера задаются через -n (минимум два).'
        ),
    )
    parser.add_argument(
        '-n', '--numbers',
        type=int,
        nargs='+',
        required=True,
        metavar='N',
        help='Номера стратегий на comon.ru (два или больше)',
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
        '--overlap-only',
        action='store_true',
        help='Только пересечение дат всех стратегий (капитал стартует с 1 в общий первый день)',
    )
    parser.add_argument(
        '--risk-free-rate',
        type=float,
        default=0.0,
        metavar='RATE',
        help='Безрисковая ставка годовых, доля (например 0.16 для 16%%)',
    )
    parser.add_argument(
        '--no-show',
        action='store_true',
        help='Не открывать окно matplotlib',
    )
    return parser.parse_args()


def fmt(value, pattern: str) -> str:
    if value is None:
        return '—'
    return format(value, pattern)


def print_table(rows: list[dict]) -> None:
    print()
    print(
        f"{'№':<10}{'имя':<28}{'дней':>6}{'CAGR %':>10}{'MDD %':>10}{'Sharpe':>10}{'итого %':>10}",
    )
    print('-' * 84)
    for row in rows:
        name = row['name']
        if len(name) > 26:
            name = name[:25] + '…'
        print(
            f"{row['number']:<10}{name:<28}{row['days']:>6}"
            f"{fmt(row['cagr_pct'], '.2f'):>10}"
            f"{fmt(row['max_drawdown_pct'], '.2f'):>10}"
            f"{fmt(row['sharpe'], '.3f'):>10}"
            f"{fmt(row['total_return_pct'], '.2f'):>10}",
        )


def plot_overlay(prepared: list[dict]) -> None:
    fig, axes = plt.subplots(
        2, 1, figsize=(14, 8), sharex=True,
        gridspec_kw={'height_ratios': [2, 1]},
    )
    for i, item in enumerate(prepared):
        color = f'C{i % 10}'
        label = f"№{item['strategy'].number} {item['strategy'].name}"
        axes[0].plot(item['equity'].index, item['equity'].to_numpy(), color=color, linewidth=1.5, label=label)
        dd_pct = item['drawdown'].to_numpy() * 100.0
        axes[1].plot(item['drawdown'].index, dd_pct, color=color, linewidth=1.2, label=label)

    axes[0].set_title('Капитал (старт = 1) и просадка — несколько стратегий')
    axes[0].set_ylabel('Состояние портфеля')
    axes[0].legend(loc='upper left')
    axes[0].grid(True)

    axes[1].axhline(0.0, color='gray', linewidth=0.8)
    axes[1].set_xlabel('Дата')
    axes[1].set_ylabel('Просадка, %')
    axes[1].legend(loc='lower left')
    axes[1].grid(True)

    fig.tight_layout()
    plt.show()


def main() -> int:
    args = parse_args()
    numbers = args.numbers
    if len(numbers) < 2:
        print('Нужны минимум два номера стратегий.')
        return 1
    if len(set(numbers)) != len(numbers):
        print('Номера стратегий не должны повторяться.')
        return 1

    loaded: list[tuple[Strategy, pd.Series]] = []
    session = create_session()
    try:
        for number in numbers:
            loaded.append(load_strategy_series(session, number, args.from_date, args.to_date))
    except LookupError as exc:
        print(exc)
        return 1
    finally:
        session.close()

    series_list = [series for _, series in loaded]
    overlap_note = ''
    if args.overlap_only:
        common = intersect_indexes([s.index for s in series_list])
        if len(common) < 2:
            print('Недостаточно общих дат для сравнения (--overlap-only).')
            return 1
        series_list = [s.loc[common] for s in series_list]
        overlap_note = (
            f'метрики и график по пересечению дат: '
            f'{common.min():%d.%m.%Y} — {common.max():%d.%m.%Y} ({len(common)} дней)'
        )

    prepared = []
    rows = []
    for (strategy, _), series in zip(loaded, series_list):
        if len(series) < 2:
            print(f'Недостаточно истории для №{strategy.number} ({strategy.name}).')
            return 1
        equity = pd.Series(equity_curve(series.to_numpy()), index=series.index)
        drawdown = pd.Series(drawdown_curve(equity.to_numpy()), index=series.index)
        metrics = compute_strategy_metrics(
            series.to_numpy(),
            risk_free_rate=args.risk_free_rate,
        )
        if metrics is None:
            print(f'Недостаточно истории для №{strategy.number} ({strategy.name}).')
            return 1
        prepared.append({'strategy': strategy, 'equity': equity, 'drawdown': drawdown})
        rows.append({
            'number': strategy.number,
            'name': strategy.name,
            **metrics,
        })

    print('Сравнение стратегий: ' + ', '.join(f'№{n}' for n in numbers))
    if overlap_note:
        print(overlap_note)
    print_table(rows)

    if not args.no_show:
        plot_overlay(prepared)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
