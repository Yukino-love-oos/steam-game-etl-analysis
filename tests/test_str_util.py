"""str_util 的单元测试：覆盖伪空值、转义与数值/日期转换。"""

from datetime import date, datetime

import pytest

from src.db import str_util as su


@pytest.mark.parametrize(
    "value",
    [None, "", "  ", "None", "null", "undefined", "NaN", "-"],
)
def test_check_null_true(value):
    assert su.check_null(value) is True


@pytest.mark.parametrize("value", [0, "0", "Steam", "《双人成行》", 3.14])
def test_check_null_false(value):
    assert su.check_null(value) is False


def test_str_null_to_sql_null():
    assert su.check_str_null_and_transform_to_sql_null(None) == "NULL"
    assert su.check_str_null_and_transform_to_sql_null("null") == "NULL"
    assert su.check_str_null_and_transform_to_sql_null("It's") == "'It\\'s'"


def test_number_and_int_conversion():
    assert su.check_number_null_and_transform_to_sql_null("") == "NULL"
    assert su.check_number_null_and_transform_to_sql_null("12.5") == "12.5"
    assert su.check_int_null_and_transform_to_sql_null("9") == "9"
    assert su.check_int_null_and_transform_to_sql_null("9.7") == "9"
    assert su.check_int_null_and_transform_to_sql_null(None) == "NULL"


def test_date_conversion():
    assert su.check_date_null_and_transform_to_sql_null(None) == "NULL"
    assert su.check_date_null_and_transform_to_sql_null(date(2026, 11, 24)) == "'2026-11-24 00:00:00'"
    assert (
        su.check_date_null_and_transform_to_sql_null(datetime(2026, 11, 24, 13, 5, 9))
        == "'2026-11-24 13:05:09'"
    )
