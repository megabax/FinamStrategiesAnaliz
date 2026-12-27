"""Парсинг заявленной доходности и флаг расхождения CAGR vs сайт."""

from __future__ import annotations

from pathlib import Path

import pytest

from analiz.check_cagr import collect_numbers, read_numbers_file
from analiz.metrics import cagr_claimed_delta, is_cagr_mismatch
from lib.strategy import parse_annual_income_from_text


def test_parse_annual_income_from_card_text():
    text = 'Консервативный\nСреднегодовая доходность\n110 %\nМинимальная сумма'
    assert parse_annual_income_from_text(text) == 110.0


def test_parse_annual_income_inline():
    assert parse_annual_income_from_text('среднегодовая доходность: 21,5 %') == 21.5


def test_parse_annual_income_missing():
    assert parse_annual_income_from_text('просто текст без метки') is None


def test_cagr_delta_and_mismatch_threshold():
    assert cagr_claimed_delta(25.0, 40) == -15.0
    assert is_cagr_mismatch(25.0, 40, threshold_pp=10.0)
    assert not is_cagr_mismatch(25.0, 28, threshold_pp=10.0)
    assert not is_cagr_mismatch(None, 40, threshold_pp=10.0)


def test_collect_numbers_requires_list():
    class Args:
        numbers = None
        file = None

    with pytest.raises(ValueError, match='Укажите номера'):
        collect_numbers(Args())


def test_read_numbers_file_skips_comments(tmp_path: Path):
    path = tmp_path / 'n.txt'
    path.write_text('112741\n# skip\n117907\n\n', encoding='utf-8')
    assert read_numbers_file(path) == [112741, 117907]
