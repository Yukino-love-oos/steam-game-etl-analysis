"""把清洗后的数据通过 PyMySQL 写入 steam_dw 星型模型。

这是可独立运行的入仓脚本，后续 Kettle 转换与它形成互补：
- Kettle 负责 Excel→MySQL、MySQL→MySQL、Switch/Case 的实验展示；
- PyMySQL 负责 JSON 增量、维度映射、事务写入和 etl_log 记录。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.db.connection import get_connection

CLEAN_DIR = PROJECT_ROOT / "data" / "clean"
REGION_MAP = {
    "CN": ("中国区", "CNY"),
    "HK": ("香港区", "HKD"),
    "GLOBAL": ("全球区", "USD"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PyMySQL 写入 steam_dw")
    parser.add_argument("--batch-id", default=None, help="批次号，默认读取 crawl_summary.json")
    return parser.parse_args()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def to_date(value: Any) -> date | None:
    if value is None or value == "" or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return pd.to_datetime(value).date()
    except Exception:  # noqa: BLE001
        return None


def get_batch_id(explicit: str | None) -> str:
    if explicit:
        return explicit
    report_path = CLEAN_DIR / "data_quality_report.json"
    if report_path.exists():
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        if payload.get("batch_id"):
            return str(payload["batch_id"])
    return f"batch_pymysql_{datetime.now():%Y%m%d_%H%M%S}"


def ensure_named_dimension(
    cur,
    table: str,
    id_column: str,
    name_column: str,
    name: str | None,
    extra_column: str | None = None,
    extra_value: Any = None,
) -> int | None:
    if not name:
        return None
    if extra_column:
        cur.execute(
            f"""
            INSERT INTO {table} ({name_column}, {extra_column})
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE {name_column} = VALUES({name_column})
            """,
            (name, extra_value),
        )
    else:
        cur.execute(
            f"""
            INSERT INTO {table} ({name_column})
            VALUES (%s)
            ON DUPLICATE KEY UPDATE {name_column} = VALUES({name_column})
            """,
            (name,),
        )
    cur.execute(f"SELECT {id_column} FROM {table} WHERE {name_column} = %s", (name,))
    row = cur.fetchone()
    return int(row[id_column]) if row else None


def ensure_region(cur, region_code: str) -> int:
    region_name, currency = REGION_MAP.get(region_code, (region_code, "USD"))
    cur.execute(
        """
        INSERT INTO dim_region (region_code, region_name, currency)
        VALUES (%s, %s, %s)
        ON DUPLICATE KEY UPDATE region_name = VALUES(region_name), currency = VALUES(currency)
        """,
        (region_code, region_name, currency),
    )
    cur.execute("SELECT region_id FROM dim_region WHERE region_code = %s", (region_code,))
    return int(cur.fetchone()["region_id"])


def ensure_date(cur, value: date | None) -> int | None:
    if value is None:
        return None
    date_id = int(value.strftime("%Y%m%d"))
    iso = value.isocalendar()
    cur.execute(
        """
        INSERT INTO dim_date (date_id, date, year, month, day, week, quarter)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            date = VALUES(date), year = VALUES(year), month = VALUES(month),
            day = VALUES(day), week = VALUES(week), quarter = VALUES(quarter)
        """,
        (date_id, value.isoformat(), value.year, value.month, value.day, iso.week, (value.month - 1) // 3 + 1),
    )
    return date_id


def write_etl_log(batch_id: str, status: str, rows: int, start_time: datetime, message: str = "") -> None:
    conn = get_connection("steam_metadata")
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO etl_log
                    (batch_id, module, start_time, end_time, status, processed_rows, message)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    end_time = VALUES(end_time), status = VALUES(status),
                    processed_rows = VALUES(processed_rows), message = VALUES(message)
                """,
                (batch_id, "pymysql_load_dw", start_time, datetime.now(), status, rows, message[:2000]),
            )
    finally:
        conn.close()


def main() -> None:
    args = parse_args()
    batch_id = get_batch_id(args.batch_id)
    start_time = datetime.now()

    games = read_jsonl(CLEAN_DIR / "games.jsonl")
    regions = pd.read_csv(CLEAN_DIR / "region_sales.csv", encoding="utf-8-sig") if (CLEAN_DIR / "region_sales.csv").exists() else pd.DataFrame()
    reviews = pd.read_csv(CLEAN_DIR / "reviews.csv", encoding="utf-8-sig") if (CLEAN_DIR / "reviews.csv").exists() else pd.DataFrame()
    bridges_genre = pd.read_csv(CLEAN_DIR / "bridge_game_genre.csv", encoding="utf-8-sig") if (CLEAN_DIR / "bridge_game_genre.csv").exists() else pd.DataFrame()
    bridges_tag = pd.read_csv(CLEAN_DIR / "bridge_game_tag.csv", encoding="utf-8-sig") if (CLEAN_DIR / "bridge_game_tag.csv").exists() else pd.DataFrame()

    if not games:
        print("没有可写入的游戏数据，请先运行 src/clean/build_dataset.py")
        return

    conn = get_connection("steam_dw", autocommit=False)
    counts = {"dim_game": 0, "fact_region_sales": 0, "fact_review": 0, "bridge_genre": 0, "bridge_tag": 0}
    try:
        with conn.cursor() as cur:
            game_ids: dict[int, int] = {}
            review_score_map: dict[int, float] = {}

            for game in games:
                app_id = int(game["app_id"])
                currency = REGION_MAP.get(str(game.get("region") or "CN"), ("", "CNY"))[1]
                developer_id = ensure_named_dimension(
                    cur, "dim_developer", "developer_id", "developer_name", game.get("developer_name")
                )
                publisher_id = ensure_named_dimension(
                    cur, "dim_publisher", "publisher_id", "publisher_name", game.get("publisher_name")
                )
                cur.execute(
                    """
                    INSERT INTO dim_game
                        (app_id, title, type, release_date, price, currency, discount, review_score, review_count,
                         metascore, platforms, short_description, developer_id, publisher_id,
                         source_url, crawl_time, batch_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        title = VALUES(title), type = VALUES(type), release_date = VALUES(release_date),
                        price = VALUES(price), currency = VALUES(currency), discount = VALUES(discount),
                        review_score = VALUES(review_score),
                        review_count = VALUES(review_count), metascore = VALUES(metascore),
                        platforms = VALUES(platforms), short_description = VALUES(short_description),
                        developer_id = VALUES(developer_id), publisher_id = VALUES(publisher_id),
                        source_url = VALUES(source_url), crawl_time = VALUES(crawl_time), batch_id = VALUES(batch_id)
                    """,
                    (
                        app_id,
                        game.get("title"),
                        game.get("type"),
                        to_date(game.get("release_date")),
                        float(game.get("price") or 0),
                        currency,
                        int(game.get("discount") or 0),
                        float(game.get("review_score") or 0),
                        int(game.get("review_count") or 0),
                        int(game["metascore"]) if game.get("metascore") not in (None, "") and not pd.isna(game.get("metascore")) else None,
                        game.get("platforms") or "",
                        game.get("short_description") or "",
                        developer_id,
                        publisher_id,
                        game.get("source_url") or "",
                        game.get("crawl_time"),
                        batch_id,
                    ),
                )
                cur.execute("SELECT game_id FROM dim_game WHERE app_id = %s", (app_id,))
                game_id = int(cur.fetchone()["game_id"])
                game_ids[app_id] = game_id
                review_score_map[app_id] = float(game.get("review_score") or 0)
                counts["dim_game"] += 1

            for _, row in bridges_genre.iterrows():
                game_id = game_ids.get(int(row["app_id"]))
                if not game_id:
                    continue
                genre_id = ensure_named_dimension(
                    cur, "dim_genre", "genre_id", "genre_name", str(row["genre_name"])
                )
                if genre_id:
                    cur.execute(
                        """
                        INSERT INTO bridge_game_genre (game_id, genre_id)
                        VALUES (%s, %s)
                        ON DUPLICATE KEY UPDATE game_id = VALUES(game_id)
                        """,
                        (game_id, genre_id),
                    )
                    counts["bridge_genre"] += 1

            for _, row in bridges_tag.iterrows():
                game_id = game_ids.get(int(row["app_id"]))
                if not game_id:
                    continue
                tag_id = ensure_named_dimension(
                    cur, "dim_tag", "tag_id", "tag_name", str(row["tag_name"]), "category", "用户标签"
                )
                if tag_id:
                    cur.execute(
                        """
                        INSERT INTO bridge_game_tag (game_id, tag_id, weight)
                        VALUES (%s, %s, %s)
                        ON DUPLICATE KEY UPDATE weight = VALUES(weight)
                        """,
                        (game_id, tag_id, float(row.get("weight") or 1)),
                    )
                    counts["bridge_tag"] += 1

            for _, row in regions.iterrows():
                app_id = int(row["app_id"])
                game_id = game_ids.get(app_id)
                if not game_id:
                    continue
                region_id = ensure_region(cur, str(row["region_code"]))
                date_id = ensure_date(cur, to_date(row["snapshot_date"]))
                cur.execute(
                    """
                    INSERT INTO fact_region_sales
                        (game_id, region_id, date_id, rank_num, price, discount, rank_change,
                         heat_value, review_score, source_url, batch_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        rank_num = VALUES(rank_num), price = VALUES(price), discount = VALUES(discount),
                        rank_change = VALUES(rank_change), heat_value = VALUES(heat_value),
                        review_score = VALUES(review_score), source_url = VALUES(source_url), batch_id = VALUES(batch_id)
                    """,
                    (
                        game_id,
                        region_id,
                        date_id,
                        int(row["rank_num"]) if not pd.isna(row["rank_num"]) else None,
                        float(row["price"] or 0),
                        int(row["discount"] or 0),
                        int(row["rank_change"] or 0),
                        int(row["heat_value"] or 0),
                        review_score_map.get(app_id, 0),
                        row.get("source_url") or "",
                        batch_id,
                    ),
                )
                counts["fact_region_sales"] += 1

            for _, row in reviews.iterrows():
                app_id = int(row["app_id"])
                game_id = game_ids.get(app_id)
                if not game_id:
                    continue
                region_id = ensure_region(cur, str(row["region_code"]))
                date_id = ensure_date(cur, to_date(row["review_date"]))
                cur.execute(
                    """
                    INSERT INTO fact_review
                        (review_id, game_id, region_id, date_id, voted_up, votes_up, playtime,
                         language, review_length, review_text, source_url, batch_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        voted_up = VALUES(voted_up), votes_up = VALUES(votes_up), playtime = VALUES(playtime),
                        language = VALUES(language), review_length = VALUES(review_length),
                        review_text = VALUES(review_text), region_id = VALUES(region_id), date_id = VALUES(date_id)
                    """,
                    (
                        str(row["review_id"]),
                        game_id,
                        region_id,
                        date_id,
                        int(row["voted_up"]),
                        int(row["votes_up"]),
                        int(row["playtime"]),
                        row.get("language") or "",
                        int(row["review_length"]),
                        row.get("review_text") or "",
                        row.get("source_url") or "",
                        batch_id,
                    ),
                )
                counts["fact_review"] += 1

        conn.commit()
        message = json.dumps(counts, ensure_ascii=False)
        write_etl_log(batch_id, "success", sum(counts.values()), start_time, message)
        print(f"入仓完成: {counts}")
        print(f"批次: {batch_id}")
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        write_etl_log(batch_id, "failed", 0, start_time, str(exc))
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
