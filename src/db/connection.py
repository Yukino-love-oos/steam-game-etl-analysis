"""MySQL 连接封装。"""

from __future__ import annotations

from typing import Any

import pymysql
from pymysql.cursors import DictCursor

from src.config import load_db_config


def get_connection(
    database: str | None = None,
    *,
    autocommit: bool = True,
    dict_cursor: bool = True,
) -> pymysql.connections.Connection:
    """创建 PyMySQL 连接。

    database 为空时不指定库，用于建库阶段。
    """
    cfg = load_db_config()
    params: dict[str, Any] = {
        "host": cfg["host"],
        "port": cfg["port"],
        "user": cfg["user"],
        "password": cfg["password"],
        "charset": cfg["charset"],
        "autocommit": autocommit,
        "connect_timeout": 10,
        "read_timeout": 30,
        "write_timeout": 30,
    }
    if database:
        params["database"] = database
    if dict_cursor:
        params["cursorclass"] = DictCursor
    return pymysql.connect(**params)
