"""CLI: сверка расчётного CAGR с заявленной годовой доходностью на карточке comon.ru.

Только по списку номеров: на каждую стратегию — заход на сайт (медленно).
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd

from analiz.forecast import parse_date_arg
from analiz.metrics import (
    cagr_claimed_delta,
    compute_strategy_metrics,
    is_cagr_mismatch,
    load_history_from_db,
)
from lib.browser import create_chrome_driver
from lib.csv_export import write_dataframe_csv
from lib.rate_limit import pause_between_strategies, pause_selenium_page
from lib.save import create_session
from lib.strategy import parse_annual_income_from_text
from lib.verify import wait_for_profit_calculator
from models.strategies import Strategy
from selenium.webdriver.common.by import By

REPORTS_DIR = Path('reports')
DEFAULT_THRESHOLD_PP = 10.0
STRATEGY_URL = 'https://www.comon.ru/strategies/{number}/'


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            'Сверка cagr_pct (история в БД) с среднегодовой доходностью на странице стратегии. '
            'Нужен явный список номеров: сайт дергается только по ним, не по всей базе.'
        ),
    )
    parser.add_argument(
        '-n', '--numbers',
        type=int,
        nargs='+',
        default=None,
        metavar='N',
        help='Номера стратегий (можно несколько)',
    )
    parser.add_argument(
        '--file',
        default=None,
        metavar='ФАЙЛ',
        help='Файл со списком номеров (по одному в строке; # — комментарий)',
    )
    parser.add_argument(
        '--threshold',
        type=float,
        default=DEFAULT_THRESHOLD_PP,
        metavar='ПП',
        help=f'Порог расхождения в процентных пунктах (по умолчанию {DEFAULT_THRESHOLD_PP:g})',
    )
    parser.add_argument(
        '--min-days',
        type=int,
        default=252,
        help='Пометить историю короче этого числа дней (по умолчанию 252)',
    )
    parser.add_argument(
        '--from-date',
        type=parse_date_arg,
        default=None,
        metavar='ДАТА',
        help='Начало периода для CAGR (ГГГГ-ММ-ДД или ДД.ММ.ГГГГ)',
    )
    parser.add_argument(
        '--to-date',
        type=parse_date_arg,
        default=None,
        metavar='ДАТА',
        help='Конец периода для CAGR',
    )
    parser.add_argument(
        '--output',
        default=None,
        metavar='ФАЙЛ',
        help='CSV (по умолчанию reports/check_cagr_<дата>.csv)',
    )
    return parser.parse_args()


def read_numbers_file(path: Path) -> list[int]:
    numbers = []
    for line in path.read_text(encoding='utf-8').splitlines():
        text = line.split('#', 1)[0].strip()
        if not text:
            continue
        numbers.append(int(text))
    return numbers


def collect_numbers(args) -> list[int]:
    numbers: list[int] = []
    if args.numbers:
        numbers.extend(args.numbers)
    if args.file:
        numbers.extend(read_numbers_file(Path(args.file)))
    if not numbers:
        raise ValueError(
            'Укажите номера: -n 112741 117907  или  --file numbers.txt. '
            'По всей базе скрипт не ходит — заход на сайт только по списку.',
        )
    seen = set()
    unique = []
    for number in numbers:
        if number not in seen:
            seen.add(number)
            unique.append(number)
    return unique


def strategy_url(number: int, link_text: str | None) -> str:
    if link_text:
        return link_text
    return STRATEGY_URL.format(number=number)


def fetch_annual_income_from_site(driver, url: str) -> float:
    driver.get(url)
    wait_for_profit_calculator(driver)
    pause_selenium_page()
    text = driver.find_element(By.TAG_NAME, 'body').text
    value = parse_annual_income_from_text(text)
    if value is None:
        raise ValueError('на странице нет «Среднегодовая доходность … %»')
    return value


def make_output_path(arg_value: str | None) -> Path:
    REPORTS_DIR.mkdir(exist_ok=True)
    if arg_value:
        return Path(arg_value)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    return REPORTS_DIR / f'check_cagr_{stamp}.csv'


def fmt(value, pattern: str) -> str:
    if value is None:
        return '—'
    return format(value, pattern)


def print_table(rows: list[dict], threshold: float) -> None:
    print()
    print(
        f"{'№':<10}{'CAGR':>8}{'сайт %':>9}{'Δ п.п.':>9}{'флаг':<12}{'дней':>6}  имя",
    )
    print('-' * 78)
    for row in rows:
        print(
            f"{row['number']:<10}"
            f"{fmt(row['cagr_pct'], '.1f'):>8}"
            f"{fmt(row['annual_income_site'], '.1f'):>9}"
            f"{fmt(row['delta_pp'], '.1f'):>9}"
            f"{str(row['flag']):<12}"
            f"{fmt(row['days'], 'd'):>6}  {row['name']}",
        )
    print()
    print(f'Флаг РАСХОЖДЕНИЕ: |CAGR − заявка с сайта| > {threshold:g} п.п.')


def main() -> int:
    args = parse_args()
    try:
        numbers = collect_numbers(args)
    except (ValueError, OSError) as exc:
        print(exc)
        return 1

    session = create_session()
    strategies_by_number = {}
    history_df = None
    try:
        rows_db = (
            session.query(Strategy)
            .filter(Strategy.number.in_(numbers))
            .all()
        )
        strategies_by_number = {row.number: row for row in rows_db}
        history_df = load_history_from_db(session, args.from_date, args.to_date)
    finally:
        session.close()

    cagr_by_id = {}
    days_by_id = {}
    if history_df is not None and not history_df.empty:
        for strategy_id, group in history_df.groupby('strategy_id'):
            metrics = compute_strategy_metrics(group['perc_income_day'].tolist())
            if metrics is None:
                continue
            cagr_by_id[strategy_id] = metrics['cagr_pct']
            days_by_id[strategy_id] = metrics['days']

    print(
        f'Сверка CAGR (БД) vs заявка на сайте, стратегий: {len(numbers)}, '
        f'порог {args.threshold:g} п.п.',
    )

    reports = []
    driver = None
    try:
        for i, number in enumerate(numbers):
            strategy = strategies_by_number.get(number)
            name = strategy.name if strategy is not None else '—'
            row = {
                'number': number,
                'name': name,
                'cagr_pct': None,
                'days': None,
                'annual_income_db': None,
                'annual_income_site': None,
                'delta_pp': None,
                'mismatch': 'нет',
                'flag': 'ОК',
                'error': '',
                'link': '',
            }
            if strategy is None:
                row['flag'] = 'НЕТ В БД'
                row['error'] = 'стратегия не найдена в базе'
                reports.append(row)
                print(f'№{number}: нет в БД, сайт пропущен')
                continue

            row['annual_income_db'] = strategy.annual_income
            row['link'] = strategy_url(number, strategy.link_text)
            row['cagr_pct'] = cagr_by_id.get(strategy.id)
            row['days'] = days_by_id.get(strategy.id)
            if row['days'] is None:
                row['flag'] = 'НЕТ ИСТОРИИ'
                row['error'] = 'нет истории в БД'
                reports.append(row)
                print(f'№{number} {name}: нет истории, сайт пропущен')
                continue

            if i > 0:
                pause_between_strategies()
            if driver is None:
                driver = create_chrome_driver()
            try:
                claimed = fetch_annual_income_from_site(driver, row['link'])
            except Exception as exc:
                row['flag'] = 'ОШИБКА САЙТА'
                row['error'] = str(exc)
                reports.append(row)
                print(f'№{number} {name}: не прочитана заявка с сайта — {exc}')
                continue

            row['annual_income_site'] = claimed
            row['delta_pp'] = cagr_claimed_delta(row['cagr_pct'], claimed)
            short = row['days'] < args.min_days
            mismatch = is_cagr_mismatch(row['cagr_pct'], claimed, args.threshold)
            if mismatch:
                row['mismatch'] = 'да'
                row['flag'] = 'КОРОТКАЯ+РАСХ' if short else 'РАСХОЖДЕНИЕ'
            elif short:
                row['flag'] = 'КОРОТКАЯ'
            reports.append(row)
            print(
                f'№{number} {name}: CAGR={fmt(row["cagr_pct"], ".1f")}%  '
                f'сайт={claimed:g}%  Δ={fmt(row["delta_pp"], ".1f")} п.п.  {row["flag"]}',
            )
    finally:
        if driver is not None:
            driver.quit()

    print_table(reports, args.threshold)
    output_path = make_output_path(args.output)
    write_dataframe_csv(pd.DataFrame(reports), output_path)
    print(f'CSV: {output_path.resolve()}')
    mismatches = sum(1 for row in reports if row['mismatch'] == 'да')
    print(f'Расхождений: {mismatches} из {len(reports)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
