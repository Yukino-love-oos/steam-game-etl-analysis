"""Steam 数据采集入口。

用法示例：
    python src/crawler/run_crawl.py --regions CN --limit 20 --reviews 0
    python src/crawler/run_crawl.py --regions CN --limit 50 --reviews 50 --max-per-game 20000
    python src/crawler/run_crawl.py --regions CN --reviews 1 --only-app-ids 1426210 --max-per-game 10000
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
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
_PROGRESS_STARTED: dict[int, float] = {}


def render_progress(app_id: int, title: str, page: int, fetched: int, target: int) -> None:
    """在命令行原地刷新抓取进度（不写日志），Windows 控制台同样可用。"""
    started = _PROGRESS_STARTED.setdefault(app_id, time.time())
    elapsed = max(time.time() - started, 0.001)
    rate = fetched / elapsed
    remain = max(target - fetched, 0)
    eta = remain / rate if rate > 0 else 0
    pct = min(fetched / target * 100, 100.0) if target else 0.0
    width = 24
    filled = int(width * pct / 100)
    bar = "=" * filled + (">" if filled < width else "") + "." * max(width - filled - 1, 0)
    name = (title or str(app_id))[:18]
    line = (
        f"\r  正在爬取 {name}  第 {page:>3} 页  [{bar}] {pct:5.1f}%  "
        f"{fetched:,}/{target:,} 条  {rate:5.1f} 条/秒  剩余 {int(eta // 60)}分{int(eta % 60):02d}秒"
    )
    sys.stdout.write(line[:150].ljust(150))
    sys.stdout.flush()


def finish_progress(app_id: int, title: str, fetched: int, target: int) -> None:
    elapsed = max(time.time() - _PROGRESS_STARTED.get(app_id, time.time()), 0.001)
    sys.stdout.write(
        f"\r  已完成 {(title or str(app_id))[:18]}：{fetched:,} 条，用时 {int(elapsed // 60)}分{int(elapsed % 60):02d}秒"
        .ljust(150) + "\n"
    )
    sys.stdout.flush()
    _PROGRESS_STARTED.pop(app_id, None)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="采集 Steam 热销榜、游戏详情、标签和评论")
    parser.add_argument("--regions", default="CN", help="CN,HK,GLOBAL 或 all")
    parser.add_argument("--source", choices=["search", "featured"], default="search", help="榜单来源：搜索页可抓 50 条，featured 只有 10 条")
    parser.add_argument("--limit", type=int, default=50, help="每个地区采集的热销榜数量")
    parser.add_argument("--reviews", type=int, default=0, help="每个地区采集评论的游戏数，0 表示不采集")
    parser.add_argument("--max-per-game", type=int, default=2000, help="单款游戏最多抓多少条评论")
    parser.add_argument("--only-app-ids", default="", help="只抓这些 app_id 的评论，逗号分隔，用于压测")
    parser.add_argument("--no-resume", action="store_true", help="忽略已抓页面，从头抓评论")
    parser.add_argument("--sleep", type=float, default=2.0, help="普通请求间隔秒数")
    parser.add_argument("--review-delay", type=float, default=0.5, help="评论每页之间的间隔秒数")
    parser.add_argument("--cooldown", type=float, default=300.0, help="某款评论抓取失败后，整批暂停多少秒再继续")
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


def dump_json(path: Path, payload: Any) -> None:
    """紧凑写 JSON，评论页和最终结果用它，避免 indent 把文件放大一倍。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def collect_review_pages(pages_dir: Path) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []
    for page_file in sorted(pages_dir.glob("*.json")):
        try:
            pages.append(json.loads(page_file.read_text(encoding="utf-8")))
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("评论页损坏，已忽略 %s: %s", page_file, exc)
    return pages


def assemble_reviews(pages: list[dict[str, Any]], max_per_game: int) -> dict[str, Any]:
    """把分页文件按 recommendationid 去重合并成一份结果。"""
    unique: dict[str, dict[str, Any]] = {}
    summary: dict[str, Any] = {}
    cursor = "*"
    for page in pages:
        if not summary and page.get("summary"):
            summary = page["summary"]
        for review in page.get("reviews") or []:
            review_id = str(review.get("recommendationid") or "")
            if review_id and review_id not in unique:
                unique[review_id] = review
        cursor = page.get("next_cursor") or cursor
    reviews = list(unique.values())[:max_per_game]
    return {
        "query_summary": summary,
        "reviews": reviews,
        "pages": len(pages),
        "fetched": len(reviews),
        "cursor": cursor,
        "truncated": len(reviews) >= max_per_game,
        "crawl_time": datetime.now().isoformat(timespec="seconds"),
    }


def crawl_reviews_for_app(
    client: SteamClient,
    region_dir: Path,
    app_id: int,
    max_per_game: int,
    page_delay: float,
    force: bool,
    title: str = "",
) -> dict[str, Any]:
    """单款游戏翻页抓评论；每页落盘，进程中断后可续抓，完成后合并并清理分页。"""
    reviews_dir = region_dir / "reviews"
    pages_dir = reviews_dir / "_pages" / str(app_id)
    final_path = reviews_dir / f"{app_id}.json"

    if force and pages_dir.exists():
        shutil.rmtree(pages_dir)

    pages_dir.mkdir(parents=True, exist_ok=True)

    # 旧版单页结果（无分页目录）迁移成第 0 页，续抓时只多抓一页做去重
    if final_path.exists() and not any(pages_dir.glob("*.json")) and not force:
        try:
            old = read_json(final_path)
        except Exception:  # noqa: BLE001
            old = {}
        if old.get("reviews"):
            dump_json(
                pages_dir / "00000.json",
                {
                    "seq": 0,
                    "cursor": "*",
                    "next_cursor": old.get("cursor") or "*",
                    "reviews": old.get("reviews") or [],
                    "summary": old.get("query_summary") or {},
                },
            )

    pages = collect_review_pages(pages_dir)
    seen: set[str] = set()
    for page in pages:
        for review in page.get("reviews") or []:
            review_id = str(review.get("recommendationid") or "")
            if review_id:
                seen.add(review_id)
    total = len(seen)

    if total >= max_per_game and final_path.exists():
        LOGGER.info("评论已达单款上限 %s，跳过 appid=%s", total, app_id)
        return read_json(final_path)

    last = pages[-1] if pages else None
    start_cursor = str((last or {}).get("next_cursor") or "*")
    seq_start = int((last or {}).get("seq") or 0) + 1
    remaining = max_per_game - total

    if remaining <= 0 or (last and not str(last.get("next_cursor") or "").strip()):
        payload = assemble_reviews(pages, max_per_game)
        dump_json(final_path, payload)
        shutil.rmtree(pages_dir, ignore_errors=True)
        return payload

    def on_page(page: dict[str, Any]) -> None:
        seq = seq_start + int(page["page_index"]) - 1
        dump_json(
            pages_dir / f"{seq:05d}.json",
            {
                "seq": seq,
                "cursor": page["cursor"],
                "next_cursor": page["next_cursor"],
                "reviews": page["reviews"],
                "summary": page["summary"],
            },
        )
        for review in page["reviews"]:
            review_id = str(review.get("recommendationid") or "")
            if review_id:
                seen.add(review_id)
        LOGGER.info(
            "appid=%s 第 %s 页，累计 %s 条",
            app_id,
            page["page_index"],
            len(seen),
        )
        render_progress(app_id, title, int(page["page_index"]), len(seen), max_per_game)

    sys.stdout.write(
        f">>> 开始抓取 {(title or str(app_id))}（appid={app_id}）最近一年评论，目标 {max_per_game:,} 条\n"
    )
    sys.stdout.flush()
    client.fetch_reviews(
        app_id,
        max_reviews=remaining,
        start_cursor=start_cursor,
        page_delay=page_delay,
        on_page=on_page,
    )
    pages = collect_review_pages(pages_dir)
    payload = assemble_reviews(pages, max_per_game)
    dump_json(final_path, payload)
    finish_progress(app_id, title, len(payload.get("reviews") or []), max_per_game)
    shutil.rmtree(pages_dir, ignore_errors=True)
    try:
        pages_dir.parent.rmdir()
    except OSError:
        pass
    return payload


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

        if args.reviews > 0 or args.only_app_ids:
            if args.only_app_ids:
                review_app_ids = [int(value) for value in args.only_app_ids.split(",") if value.strip()]
            else:
                review_app_ids = [int(item.get("app_id") or item.get("id")) for item in items[: args.reviews]]
            for app_id in review_app_ids:
                try:
                    payload = crawl_reviews_for_app(
                        client,
                        region_dir,
                        app_id,
                        max_per_game=args.max_per_game,
                        page_delay=args.review_delay,
                        force=args.force or args.no_resume,
                        title=str((game_rows.get(app_id) or {}).get("title") or ""),
                    )
                    review_count = int(payload.get("fetched") or 0)
                    summary["regions"][region_code].setdefault("review_games", 0)
                    summary["regions"][region_code]["review_games"] += 1
                    summary["regions"][region_code].setdefault("review_rows", 0)
                    summary["regions"][region_code]["review_rows"] += review_count
                    LOGGER.info("评论 appid=%s 共 %s 条（%s 页）", app_id, review_count, payload.get("pages"))
                except Exception as exc:  # noqa: BLE001
                    LOGGER.error("评论抓取失败 appid=%s: %s", app_id, exc)
                    summary["failed_reviews"].append({"app_id": app_id, "region": region_code, "error": str(exc)})
                    if args.cooldown > 0:
                        LOGGER.info("冷却 %.0f 秒后继续下一款", args.cooldown)
                        time.sleep(args.cooldown)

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
