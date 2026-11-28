"""Steam 数据采集入口。

用法示例：
    python src/crawler/run_crawl.py --regions CN --limit 20 --reviews 0
    python src/crawler/run_crawl.py --regions CN,HK,GLOBAL --limit 50 --reviews 10 --review-delay 30
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.crawler.steam_api import (
    REGIONS,
    SteamClient,
    build_game_row,
    build_region_row,
    cents_to_float,
    write_json,
    write_jsonl,
)

LOGGER = logging.getLogger("steam_crawl")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="采集 Steam 热销榜、游戏详情、标签和评论")
    parser.add_argument("--regions", default="CN", help="CN,HK,GLOBAL 或 all")
    parser.add_argument("--source", choices=["search", "featured"], default="search", help="榜单来源：搜索页可抓 50 条，featured 只有 10 条")
    parser.add_argument("--limit", type=int, default=50, help="每个地区采集的热销榜数量")
    parser.add_argument("--reviews", type=int, default=0, help="每个地区采集评论的游戏数，0 表示不采集")
    parser.add_argument("--sleep", type=float, default=2.0, help="普通请求间隔秒数")
    parser.add_argument("--review-delay", type=float, default=30.0, help="评论请求间隔秒数")
    parser.add_argument("--snapshot-date", default=date.today().isoformat(), help="快照日期 YYYY-MM-DD")
    parser.add_argument("--batch-id", default=None, help="批次号，默认自动生成")
    parser.add_argument("--force", action="store_true", help="忽略缓存重新请求")
    parser.add_argument("--no-tags", action="store_true", help="不抓取商店页标签")
    parser.add_argument(
        "--merge-existing",
        action="store_true",
        help="把本次地区追加到已有 game_master.jsonl / region_sales.jsonl，而不是整体覆盖",
    )
    return parser.parse_args()


def setup_logging(snapshot_date: str) -> None:
    log_dir = PROJECT_ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_dir / f"crawl_{snapshot_date}.log", encoding="utf-8"),
        ],
    )


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_or_fetch_json(path: Path, force: bool, fetcher) -> Any:
    if path.exists() and not force:
        LOGGER.info("使用缓存 %s", path)
        return read_json(path)
    payload = fetcher()
    write_json(path, payload)
    LOGGER.info("已保存 %s", path)
    return payload


def load_or_fetch_tags(path: Path, force: bool, fetcher) -> list[str]:
    if path.exists() and not force:
        LOGGER.info("使用缓存 %s", path)
        cached = read_json(path)
        return cached if isinstance(cached, list) else []
    tags = fetcher()
    write_json(path, tags)
    LOGGER.info("已保存 %s", path)
    return tags


def main() -> int:
    args = parse_args()
    setup_logging(args.snapshot_date)

    if args.regions.lower() == "all":
        region_codes = list(REGIONS)
    else:
        region_codes = [item.strip().upper() for item in args.regions.split(",") if item.strip()]
    unknown = [item for item in region_codes if item not in REGIONS]
    if unknown:
        raise SystemExit(f"未知地区: {unknown}，可选: {list(REGIONS)}")

    batch_id = args.batch_id or f"batch_{datetime.now():%Y%m%d_%H%M%S}"
    crawl_time = datetime.now()
    root = PROJECT_ROOT / "data" / "raw" / "json" / args.snapshot_date
    client = SteamClient(sleep_seconds=args.sleep)

    game_rows: dict[int, dict[str, Any]] = {}
    region_rows: list[dict[str, Any]] = []
    summary: dict[str, Any] = {
        "batch_id": batch_id,
        "snapshot_date": args.snapshot_date,
        "regions": {},
        "failed_appdetails": [],
        "failed_tags": [],
        "failed_reviews": [],
        "merge_existing": args.merge_existing,
    }

    if args.merge_existing:
        for row in read_jsonl(root / "game_master.jsonl"):
            app_id = int(row["app_id"])
            game_rows[app_id] = row
        region_rows.extend(read_jsonl(root / "region_sales.jsonl"))
        summary["previous_game_rows"] = len(game_rows)
        summary["previous_region_rows"] = len(region_rows)
        LOGGER.info("载入已有快照：游戏 %s 条，榜单 %s 条", len(game_rows), len(region_rows))

    for region_code in region_codes:
        region_dir = root / region_code
        LOGGER.info("开始采集地区 %s", region_code)

        if args.source == "search":
            search_path = region_dir / "search_top_sellers.json"
            items = load_or_fetch_json(
                search_path,
                args.force,
                lambda: client.fetch_search_top_sellers(region_code, args.limit),
            )[: args.limit]
        else:
            featured_path = region_dir / "featured.json"
            featured = load_or_fetch_json(
                featured_path,
                args.force,
                lambda: client.fetch_featured(region_code),
            )
            items = []
            for rank, item in enumerate(featured.get("top_sellers", {}).get("items", [])[: args.limit], start=1):
                if not item.get("id"):
                    continue
                items.append(
                    {
                        "app_id": int(item["id"]),
                        "title": item.get("name", ""),
                        "rank": rank,
                        "discount": int(item.get("discount_percent") or 0),
                        "price": cents_to_float(item.get("final_price")),
                        "price_value": cents_to_float(item.get("original_price")),
                    }
                )
        region_rows_for_region: dict[int, dict[str, Any]] = {}

        for item in items:
            app_id = int(item.get("app_id") or item.get("id"))
            title = item.get("title") or item.get("name", "")
            rank = int(item.get("rank") or len(region_rows_for_region) + 1)

            details_path = region_dir / "appdetails" / f"{app_id}.json"
            try:
                details = load_or_fetch_json(
                    details_path,
                    args.force,
                    lambda app_id=app_id: client.fetch_appdetails(app_id, region_code),
                )
            except Exception as exc:  # noqa: BLE001
                LOGGER.error("appdetails 失败 appid=%s: %s", app_id, exc)
                summary["failed_appdetails"].append({"app_id": app_id, "region": region_code, "error": str(exc)})
                time.sleep(args.sleep)
                continue
            time.sleep(args.sleep)

            tags: list[str] = []
            if not args.no_tags:
                tags_path = region_dir / "tags" / f"{app_id}.json"
                try:
                    tags = load_or_fetch_tags(
                        tags_path,
                        args.force,
                        lambda app_id=app_id: client.fetch_tags(app_id, region_code),
                    )
                    time.sleep(args.sleep)
                except Exception as exc:  # noqa: BLE001
                    LOGGER.warning("标签抓取失败 appid=%s: %s", app_id, exc)
                    summary["failed_tags"].append({"app_id": app_id, "region": region_code, "error": str(exc)})

            row = build_game_row(app_id, details, tags, region_code, batch_id, crawl_time)
            if app_id not in game_rows:
                row["regions"] = [region_code]
                game_rows[app_id] = row
            else:
                game_rows[app_id].setdefault("regions", [game_rows[app_id]["region"]])
                if region_code not in game_rows[app_id]["regions"]:
                    game_rows[app_id]["regions"].append(region_code)
                if not game_rows[app_id].get("tags") and tags:
                    game_rows[app_id]["tags"] = tags

            price_overview = details.get("price_overview") or {}
            if details.get("is_free"):
                price = 0.0
                price_value = 0.0
                discount = 0
            else:
                price = cents_to_float(price_overview.get("final"))
                price_value = cents_to_float(price_overview.get("initial"))
                discount = int(price_overview.get("discount_percent") or item.get("discount") or 0)
            if price == 0.0 and item.get("price"):
                price = float(item["price"])
            if price_value == 0.0 and item.get("price_value"):
                price_value = float(item["price_value"])
            if discount == 0 and item.get("discount"):
                discount = int(item["discount"])

            region_rows_for_region[app_id] = build_region_row(
                {
                    "app_id": app_id,
                    "title": title,
                    "rank": rank,
                    "discount": discount,
                    "price": price,
                    "price_value": price_value,
                },
                region_code,
                args.snapshot_date,
                batch_id,
                crawl_time,
            )
            LOGGER.info("[%s %s/%s] %s %s", region_code, rank, len(items), app_id, title)

        region_rows.extend(region_rows_for_region.values())
        summary["regions"][region_code] = {
            "source": args.source,
            "candidates": len(items),
            "region_sales_rows": len(region_rows_for_region),
        }

        if args.reviews > 0:
            for item in items[: args.reviews]:
                app_id = int(item.get("app_id") or item.get("id"))
                review_path = region_dir / "reviews" / f"{app_id}.json"
                if review_path.exists() and not args.force:
                    LOGGER.info("使用缓存评论 %s", review_path)
                    continue
                try:
                    payload = client.fetch_reviews(app_id, num_per_page=100)
                    write_json(review_path, payload)
                    review_count = len(payload.get("reviews", []))
                    summary["regions"][region_code].setdefault("review_games", 0)
                    summary["regions"][region_code]["review_games"] += 1
                    summary["regions"][region_code].setdefault("review_rows", 0)
                    summary["regions"][region_code]["review_rows"] += review_count
                    LOGGER.info("评论 %s 写入 %s 条", app_id, review_count)
                except Exception as exc:  # noqa: BLE001
                    LOGGER.error("评论抓取失败 appid=%s: %s", app_id, exc)
                    summary["failed_reviews"].append({"app_id": app_id, "region": region_code, "error": str(exc)})
                finally:
                    time.sleep(args.review_delay)

    deduped_region_rows: dict[tuple[str, int], dict[str, Any]] = {}
    for row in region_rows:
        key = (str(row.get("region_code") or ""), int(row["app_id"]))
        deduped_region_rows[key] = row
    region_rows = list(deduped_region_rows.values())

    write_jsonl(root / "game_master.jsonl", list(game_rows.values()))
    write_jsonl(root / "region_sales.jsonl", region_rows)
    write_json(root / "crawl_summary.json", summary)

    LOGGER.info(
        "采集完成：游戏 %s 条，地区榜单 %s 条，输出目录 %s",
        len(game_rows),
        len(region_rows),
        root,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
