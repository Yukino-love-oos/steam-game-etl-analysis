"""入仓写入策略测试：幂等 upsert、事务回滚、失败日志。

使用独立的 steam_test 库，不触碰 steam_dw / steam_metadata 生产数据。
"""

from __future__ import annotations

from datetime import datetime

import pymysql
import pytest

from src.db.connection import get_connection

TEST_DB = "steam_test"

UPSERT_SQL = """
INSERT INTO dim_game (app_id, title, batch_id)
VALUES (%s, %s, %s)
ON DUPLICATE KEY UPDATE title = VALUES(title), batch_id = VALUES(batch_id)
"""


@pytest.fixture(scope="module")
def test_db():
    conn = get_connection(None, autocommit=True)
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS {TEST_DB} DEFAULT CHARSET utf8mb4")
    finally:
        conn.close()

    conn = get_connection(TEST_DB, autocommit=True)
    try:
        with conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS dim_game")
            cur.execute(
                """
                CREATE TABLE dim_game (
                    game_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                    app_id BIGINT NOT NULL,
                    title VARCHAR(255) NOT NULL,
                    batch_id VARCHAR(64) NULL,
                    PRIMARY KEY (game_id),
                    UNIQUE KEY uk_app_id (app_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            cur.execute("DROP TABLE IF EXISTS etl_log")
            cur.execute(
                """
                CREATE TABLE etl_log (
                    batch_id VARCHAR(64) NOT NULL,
                    module VARCHAR(50) NOT NULL,
                    start_time DATETIME NOT NULL,
                    end_time DATETIME NULL,
                    status VARCHAR(20) NOT NULL,
                    processed_rows INT NOT NULL DEFAULT 0,
                    message TEXT NULL,
                    PRIMARY KEY (batch_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
        yield conn
    finally:
        conn.close()


def _count(conn) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM dim_game")
        return int(cur.fetchone()["n"])


def test_upsert_is_idempotent(test_db):
    with test_db.cursor() as cur:
        cur.execute("TRUNCATE TABLE dim_game")

    conn = get_connection(TEST_DB, autocommit=False)
    try:
        with conn.cursor() as cur:
            cur.execute(UPSERT_SQL, (730, "CS2", "b1"))
            cur.execute(UPSERT_SQL, (730, "Counter-Strike 2", "b1"))
        conn.commit()
        assert _count(conn) == 1
        with conn.cursor() as cur:
            cur.execute("SELECT title FROM dim_game WHERE app_id = 730")
            assert cur.fetchone()["title"] == "Counter-Strike 2"
    finally:
        conn.close()


def test_rollback_discards_rows(test_db):
    with test_db.cursor() as cur:
        cur.execute("TRUNCATE TABLE dim_game")

    conn = get_connection(TEST_DB, autocommit=False)
    try:
        with conn.cursor() as cur:
            cur.execute(UPSERT_SQL, (570, "Dota 2", "b2"))
        conn.rollback()
        assert _count(conn) == 0
    finally:
        conn.close()


def test_failed_batch_is_logged(test_db):
    conn = get_connection(TEST_DB, autocommit=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO etl_log (batch_id, module, start_time, end_time, status, processed_rows, message)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE status = VALUES(status), message = VALUES(message)
                """,
                ("batch_test_failed", "pymysql_load_dw", datetime.now(), datetime.now(), "failed", 0, "模拟主键冲突"),
            )
        conn.commit()
        with conn.cursor() as cur:
            cur.execute("SELECT status, processed_rows FROM etl_log WHERE batch_id = %s", ("batch_test_failed",))
            row = cur.fetchone()
        assert row["status"] == "failed"
        assert row["processed_rows"] == 0
    finally:
        conn.close()
