"""初始化 MySQL 数据库、表、视图和基础维度数据。"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import PROJECT_ROOT as ROOT
from src.db.connection import get_connection

SQL_DIR = ROOT / "sql"


def split_statements(sql_text: str) -> list[str]:
    """按分号拆分 SQL；忽略整行 -- 注释。"""
    lines: list[str] = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("--") or stripped.startswith("#"):
            continue
        lines.append(line)

    statements: list[str] = []
    for part in "\n".join(lines).split(";"):
        statement = part.strip()
        if statement:
            statements.append(statement)
    return statements


def seed_dates() -> int:
    """生成 2026-01-01 至 2026-12-31 的日期维度。"""
    start = dt.date(2026, 1, 1)
    end = dt.date(2026, 12, 31)
    rows = []
    current = start
    while current <= end:
        iso = current.isocalendar()
        rows.append(
            (
                int(current.strftime("%Y%m%d")),
                current.isoformat(),
                current.year,
                current.month,
                current.day,
                iso.week,
                (current.month - 1) // 3 + 1,
            )
        )
        current += dt.timedelta(days=1)

    conn = get_connection("steam_dw")
    try:
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO dim_date (date_id, date, year, month, day, week, quarter)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    date = VALUES(date),
                    year = VALUES(year),
                    month = VALUES(month),
                    day = VALUES(day),
                    week = VALUES(week),
                    quarter = VALUES(quarter)
                """,
                rows,
            )
    finally:
        conn.close()
    return len(rows)


def show_summary() -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT table_schema AS table_schema, COUNT(*) AS table_count
                FROM information_schema.tables
                WHERE table_schema IN ('steam_stage', 'steam_dw', 'steam_metadata')
                GROUP BY table_schema
                ORDER BY table_schema
                """
            )
            for row in cur.fetchall():
                print(f"  {row['table_schema']}: {row['table_count']} 张表/视图")

            cur.execute("USE steam_dw")
            cur.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM dim_game) AS dim_game,
                    (SELECT COUNT(*) FROM dim_region) AS dim_region,
                    (SELECT COUNT(*) FROM dim_genre) AS dim_genre,
                    (SELECT COUNT(*) FROM dim_tag) AS dim_tag,
                    (SELECT COUNT(*) FROM dim_date) AS dim_date
                """
            )
            print("  维度行数:", cur.fetchone())
    finally:
        conn.close()


def main() -> None:
    print(f"SQL 目录: {SQL_DIR}")
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            for sql_file in sorted(SQL_DIR.glob("*.sql")):
                statements = split_statements(sql_file.read_text(encoding="utf-8"))
                print(f"执行 {sql_file.name}（{len(statements)} 条语句）")
                for idx, statement in enumerate(statements, 1):
                    try:
                        cur.execute(statement)
                    except Exception as exc:
                        print(f"  第 {idx} 条失败: {statement[:120]}...")
                        raise exc
    finally:
        conn.close()

    date_rows = seed_dates()
    print(f"已生成/更新 dim_date：{date_rows} 天")
    show_summary()
    print("数据库初始化完成。")


if __name__ == "__main__":
    main()
