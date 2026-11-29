"""事务、隔离级别与并发控制演示（连主库 3307）。

运行：python scripts/transaction_demo.py
演示内容：
1. 事务回滚：插入后回滚，计数不变；
2. REPEATABLE READ：同一事务内两次读到同一快照；
3. READ COMMITTED：同一事务内能看到其他事务已提交的新行；
4. 行锁冲突：SELECT ... FOR UPDATE 持有排他锁，另一事务更新等待超时（1205）。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pymysql  # noqa: E402

from src.db.connection import get_connection  # noqa: E402

BATCH = "batch_tx_demo"


def count_demo(conn) -> int:
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS cnt FROM steam_dw.fact_review WHERE batch_id=%s", (BATCH,))
    value = cur.fetchone()["cnt"]
    cur.close()
    return value


def cleanup():
    conn = get_connection("steam_dw")
    conn.cursor().execute("DELETE FROM steam_dw.fact_review WHERE batch_id=%s", (BATCH,))
    conn.commit()
    conn.close()


def insert_demo(conn, review_id: str):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO steam_dw.fact_review
        (review_id, game_id, region_id, date_id, voted_up, votes_up, playtime,
         language, review_length, review_text, source_url, batch_id, data_origin)
        VALUES (%s, 4, 1, 20261128, 1, 0, 60, 'schinese', 4, '事务演示', 'demo', %s, 'expanded')
        """,
        (review_id, BATCH),
    )
    cur.close()


def demo_rollback():
    print("\n[1] 事务回滚")
    cleanup()
    conn = get_connection("steam_dw", autocommit=False)
    before = count_demo(conn)
    insert_demo(conn, "TX_DEMO_ROLLBACK")
    inside = count_demo(conn)
    conn.rollback()
    after = count_demo(conn)
    conn.close()
    print(f"    插入前={before} 事务内={inside} 回滚后={after}  => {'PASS' if before == after and inside == before + 1 else 'FAIL'}")


def demo_isolation(level: str):
    print(f"\n[2] 隔离级别 {level}")
    cleanup()
    reader = get_connection("steam_dw", autocommit=False)
    writer = get_connection("steam_dw")
    cur = reader.cursor()
    cur.execute(f"SET SESSION TRANSACTION ISOLATION LEVEL {level}")
    cur.execute("START TRANSACTION")
    first = count_demo(reader)
    insert_demo(writer, f"TX_DEMO_{level.replace(' ', '_')}")
    writer.commit()
    second = count_demo(reader)
    reader.commit()
    third = count_demo(reader)
    reader.close()
    writer.close()
    print(f"    第一次读={first} 其他事务提交后同事务再读={second} 本事务提交后读={third}")
    if level == "REPEATABLE READ":
        print(f"    => {'PASS' if first == second and third == first + 1 else 'FAIL'}（可重复读，看不到未提交快照外的新行）")
    else:
        print(f"    => {'PASS' if second == first + 1 else 'FAIL'}（读已提交，能看到其他事务已提交的新行）")


def demo_lock():
    print("\n[3] 行锁冲突（SELECT ... FOR UPDATE）")
    holder = get_connection("steam_dw", autocommit=False)
    waiter = get_connection("steam_dw", autocommit=False)
    cur = holder.cursor()
    cur.execute("START TRANSACTION")
    cur.execute("SELECT game_id, title FROM steam_dw.dim_game WHERE game_id=4 FOR UPDATE")
    print("    事务A 已持有 game_id=4 的排他锁")
    wcur = waiter.cursor()
    wcur.execute("SET SESSION innodb_lock_wait_timeout=3")
    wcur.execute("START TRANSACTION")
    start = time.time()
    try:
        wcur.execute("UPDATE steam_dw.dim_game SET review_count=review_count+1 WHERE game_id=4")
        print("    => FAIL：事务B 未等待，锁未生效")
    except pymysql.err.OperationalError as e:
        code = e.args[0]
        print(f"    事务B 等待 {time.time() - start:.2f}s 后失败，错误码={code}（1205=锁等待超时）")
        print(f"    => {'PASS' if code == 1205 else 'FAIL'}")
    finally:
        waiter.rollback()
        holder.rollback()
        holder.close()
        waiter.close()


def main():
    print("MySQL 事务与并发控制演示，目标库 127.0.0.1:3307/steam_dw")
    demo_rollback()
    demo_isolation("REPEATABLE READ")
    demo_isolation("READ COMMITTED")
    demo_lock()
    cleanup()
    print("\n[done] 演示数据已清理")


if __name__ == "__main__":
    main()
