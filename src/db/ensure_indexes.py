"""为百万级评论表补齐查询覆盖索引（幂等）。

在 bootstrap 的入仓/扩样之后执行；已存在的索引会跳过。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.db.connection import get_connection  # noqa: E402

INDEXES = [
    ("idx_fact_review_game_up", "ALTER TABLE steam_dw.fact_review ADD KEY idx_fact_review_game_up (game_id, voted_up)"),
    ("idx_fact_review_game_up_playtime", "ALTER TABLE steam_dw.fact_review ADD KEY idx_fact_review_game_up_playtime (game_id, voted_up, playtime)"),
    ("idx_fact_review_date_up", "ALTER TABLE steam_dw.fact_review ADD KEY idx_fact_review_date_up (date_id, voted_up)"),
]


def index_exists(cur, table: str, name: str) -> bool:
    cur.execute(
        "SELECT COUNT(*) AS cnt FROM information_schema.statistics "
        "WHERE table_schema='steam_dw' AND table_name=%s AND index_name=%s",
        (table, name),
    )
    return cur.fetchone()["cnt"] > 0


def main() -> None:
    conn = get_connection("steam_dw")
    cur = conn.cursor()
    for name, ddl in INDEXES:
        if index_exists(cur, "fact_review", name):
            print(f"[skip] {name} 已存在")
            continue
        print(f"[add ] {name}")
        cur.execute(ddl)
        conn.commit()
    cur.close()
    conn.close()
    print("[done] 索引检查完成")


if __name__ == "__main__":
    main()
