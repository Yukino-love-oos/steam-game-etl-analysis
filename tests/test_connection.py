"""数据库连接测试。"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import load_db_config
from src.db.connection import get_connection


def main() -> None:
    cfg = load_db_config()
    print(f"连接目标: {cfg['host']}:{cfg['port']} / {cfg['user']}")
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT VERSION() AS version, @@port AS port, "
                "CURRENT_USER() AS current_user_name, @@character_set_server AS server_charset"
            )
            row = cur.fetchone()
            print("连接成功:", row)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
