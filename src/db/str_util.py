"""字符串与空值处理工具，对齐高级数据库实验 7/8 的清洗口径。

Steam 原始 JSON 里常见 ""、"None"、"null"、"undefined" 这类伪空值，
直接拼进 INSERT 会把空串写进库、也会让数值列报错。这里的工具把
它们统一判定为 SQL NULL，并负责把 Python 值安全地拼成 SQL 字面量。
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

NULL_TOKENS = {"", "none", "null", "undefined", "nan", "nat", "-"}


def check_null(data: Any) -> bool:
    """判断值是否为无意义内容（空串、None、null、undefined、nan）。

    :param data: 待检查的值
    :return: True 表示应视为空值
    """
    if data is None:
        return True
    if isinstance(data, float):
        # NaN 自身不相等，用这个特性识别
        return data != data
    return str(data).strip().lower() in NULL_TOKENS


def check_str_null_and_transform_to_sql_null(data: Any) -> str:
    """字符串列：空值返回 SQL 的 NULL 关键字，否则返回带单引号的字面量。

    :param data: 待转换的字符串
    :return: "NULL" 或 "'内容'"
    """
    if check_null(data):
        return "NULL"
    text = str(data).replace("\\", "\\\\").replace("'", "\\'")
    return f"'{text}'"


def check_number_null_and_transform_to_sql_null(data: Any) -> str:
    """数值列：空值返回 SQL 的 NULL 关键字，否则返回数值文本。

    :param data: 待转换的数值
    :return: "NULL" 或 "12.5"
    """
    if check_null(data):
        return "NULL"
    if isinstance(data, bool):
        return "1" if data else "0"
    if isinstance(data, (int, float, Decimal)):
        return str(data)
    try:
        return str(float(data))
    except (TypeError, ValueError):
        return "NULL"


def check_date_null_and_transform_to_sql_null(data: Any) -> str:
    """日期列：空值返回 NULL，否则返回 'YYYY-MM-DD HH:MM:SS'。

    :param data: datetime / date / 可解析字符串
    :return: "NULL" 或 "'2026-11-24 00:00:00'"
    """
    if check_null(data):
        return "NULL"
    if isinstance(data, datetime):
        return f"'{data:%Y-%m-%d %H:%M:%S}'"
    if isinstance(data, date):
        return f"'{data:%Y-%m-%d} 00:00:00'"
    return f"'{str(data).strip()}'"


def check_int_null_and_transform_to_sql_null(data: Any) -> str:
    """整数列：先按数值处理，再截断小数部分。

    :param data: 待转换的值
    :return: "NULL" 或整数文本
    """
    text = check_number_null_and_transform_to_sql_null(data)
    if text == "NULL":
        return "NULL"
    return str(int(float(text)))
