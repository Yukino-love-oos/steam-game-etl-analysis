"""Steam 数据采集客户端。

元数据优先使用 Steam Store 的公开 JSON 接口；
评论使用 2026 年替代 /appreviews 的 IUserReviewsService 接口。
接口失败时抛出原始异常，由上层决定跳过或使用备用数据集。
"""

from __future__ import annotations

import json
import logging
import random
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

import requests
from bs4 import BeautifulSoup

STORE_APPDETAILS = "https://store.steampowered.com/api/appdetails"
STORE_FEATURED = "https://store.steampowered.com/api/featuredcategories"
STORE_SEARCH = "https://store.steampowered.com/search/"
STORE_APP_PAGE = "https://store.steampowered.com/app/{app_id}/"
REVIEWS_API = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"

REGIONS: dict[str, dict[str, str]] = {
    "CN": {"cc": "cn", "name": "中国区", "currency": "CNY"},
    "HK": {"cc": "hk", "name": "香港区", "currency": "HKD"},
    "GLOBAL": {"cc": "us", "name": "全球区", "currency": "USD"},
}

LOGGER = logging.getLogger(__name__)


@dataclass
class SteamClient:
    timeout: int = 60
    sleep_seconds: float = 1.5
    max_retries: int = 3
    review_timeout: int = 25
    review_retries: int = 5
    session: requests.Session = field(init=False)

    def __post_init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            }
        )

    def _sleep(self, attempt: int) -> None:
        wait = min(30, self.sleep_seconds * (2 ** (attempt - 1))) + random.uniform(0, 1)
        time.sleep(wait)

    def _get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
                if response.status_code in (403, 429):
                    raise RuntimeError(f"HTTP {response.status_code}，触发限流")
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                if "json" not in content_type and not response.text.lstrip().startswith("{"):
                    raise ValueError(f"返回不是 JSON: {content_type}")
                return response.json()
            except Exception as exc:  # noqa: BLE001 - 网络异常统一重试
                last_error = exc
                LOGGER.warning("请求失败（%s/%s）%s: %s", attempt, self.max_retries, url, exc)
                if attempt < self.max_retries:
                    self._sleep(attempt)
        raise RuntimeError(f"请求最终失败: {url}") from last_error

    def _get_text(self, url: str, params: dict[str, Any] | None = None) -> str:
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
                response.raise_for_status()
                return response.text
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                LOGGER.warning("页面请求失败（%s/%s）%s: %s", attempt, self.max_retries, url, exc)
                if attempt < self.max_retries:
                    self._sleep(attempt)
        raise RuntimeError(f"页面请求最终失败: {url}") from last_error

    def fetch_featured(self, region_code: str) -> dict[str, Any]:
        region = REGIONS[region_code]
        payload = self._get_json(
            STORE_FEATURED,
            params={"cc": region["cc"], "l": "schinese"},
        )
        if not isinstance(payload, dict):
            raise ValueError("featuredcategories 返回结构异常")
        return payload

    def top_sellers(self, region_code: str, limit: int = 50) -> list[dict[str, Any]]:
        payload = self.fetch_featured(region_code)
        items = payload.get("top_sellers", {}).get("items", [])
        rows: list[dict[str, Any]] = []
        for rank, item in enumerate(items[:limit], start=1):
            app_id = item.get("id")
            if not app_id:
                continue
            rows.append(
                {
                    "app_id": int(app_id),
                    "title": item.get("name", ""),
                    "rank": rank,
                    "discount": int(item.get("discount_percent") or 0),
                    "price": cents_to_float(item.get("final_price")),
                    "price_value": cents_to_float(item.get("original_price")),
                    "currency": item.get("currency") or REGIONS[region_code]["currency"],
                }
            )
        return rows

    def fetch_search_top_sellers(self, region_code: str, limit: int = 50) -> list[dict[str, Any]]:
        """从 Steam 搜索页抓取热销榜 app_id 列表。

        featuredcategories 的 top_sellers 只有 10 条，搜索页 count=50 可用，
        因此正式采集以搜索页为主，featured 作为备用与价格参考。
        """
        region = REGIONS[region_code]
        html = self._get_text(
            STORE_SEARCH,
            params={
                "filter": "topsellers",
                "cc": region["cc"],
                "l": "schinese",
                "start": 0,
                "count": min(max(limit, 1), 100),
            },
        )
        soup = BeautifulSoup(html, "html.parser")
        rows: list[dict[str, Any]] = []
        seen: set[int] = set()
        for rank, node in enumerate(soup.select("a.search_result_row"), start=1):
            raw_app_id = (node.get("data-ds-appid") or "").split(",")[0].strip()
            if not raw_app_id.isdigit():
                continue
            app_id = int(raw_app_id)
            if app_id in seen:
                continue
            seen.add(app_id)
            title_node = node.select_one(".title")
            rows.append(
                {
                    "app_id": app_id,
                    "title": title_node.get_text(" ", strip=True) if title_node else "",
                    "rank": len(rows) + 1,
                }
            )
            if len(rows) >= limit:
                break
        return rows

    def fetch_appdetails(self, app_id: int, region_code: str) -> dict[str, Any]:
        region = REGIONS[region_code]
        payload = self._get_json(
            STORE_APPDETAILS,
            params={"appids": str(app_id), "l": "schinese", "cc": region["cc"]},
        )
        entry = payload.get(str(app_id), {}) if isinstance(payload, dict) else {}
        if not entry.get("success") or not entry.get("data"):
            raise ValueError(f"appdetails 无数据: {app_id}")
        return entry["data"]

    def fetch_tags(self, app_id: int, region_code: str) -> list[str]:
        region = REGIONS[region_code]
        html = self._get_text(
            STORE_APP_PAGE.format(app_id=app_id),
            params={"cc": region["cc"], "l": "schinese"},
        )
        soup = BeautifulSoup(html, "html.parser")
        tags: list[str] = []
        for node in soup.select(".app_tag"):
            text = node.get_text(" ", strip=True)
            if text and text != "+":
                tags.append(text)
        return tags

    def fetch_reviews_page(
        self,
        app_id: int,
        cursor: str = "*",
        num_per_page: int = 100,
        language: str = "all",
        day_range: int = 365,
    ) -> dict[str, Any]:
        """获取单页评论，cursor 传 "*" 表示第一页。

        新接口默认只返回最近 30 天，必须显式传 day_range（上限 365）才能拿到一年。
        新接口对匿名请求限流很严，使用独立连接并在失败时退避重试。
        """
        params = {
            "appid": app_id,
            "num_per_page": min(max(num_per_page, 1), 100),
            "languages[0]": language,
            "filter": "all",
            "review_type": "all",
            "purchase_type": "all",
            "day_range": min(max(day_range, 1), 365),
            "cursor": cursor or "*",
        }
        last_error: Exception | None = None
        for attempt in range(1, self.review_retries + 1):
            session = requests.Session()
            session.headers.update(
                {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
                    "Accept": "application/json",
                    "Connection": "close",
                }
            )
            try:
                response = session.get(REVIEWS_API, params=params, timeout=self.review_timeout)
                if response.status_code in (403, 429):
                    raise RuntimeError(f"HTTP {response.status_code}，评论接口限流")
                response.raise_for_status()
                if "json" not in response.headers.get("content-type", ""):
                    raise ValueError("评论接口返回不是 JSON")
                payload = response.json()
                return payload.get("response", payload)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                LOGGER.warning("评论请求失败（%s/%s）appid=%s cursor=%s: %s", attempt, self.review_retries, app_id, str(cursor)[:24], exc)
                if attempt < self.review_retries:
                    time.sleep(min(45, 5 * attempt) + random.uniform(0, 2))
            finally:
                session.close()
        raise RuntimeError(f"评论请求最终失败: {app_id}") from last_error

    def fetch_reviews(
        self,
        app_id: int,
        max_reviews: int = 100,
        num_per_page: int = 100,
        start_cursor: str = "*",
        page_delay: float = 0.0,
        on_page: Callable[[dict[str, Any]], None] | None = None,
        language: str = "all",
        day_range: int = 365,
    ) -> dict[str, Any]:
        """按 cursor 连续翻页抓取评论，直到达到上限或翻完。

        on_page 每页回调一次，参数含 page_index / cursor / next_cursor / reviews / summary，
        上层可用它把每页落盘，实现断点续抓。
        """
        reviews: list[dict[str, Any]] = []
        seen: set[str] = set()
        visited_cursors: set[str] = {start_cursor or "*"}
        summary: dict[str, Any] = {}
        cursor = start_cursor or "*"
        pages = 0
        truncated = False

        while True:
            page = self.fetch_reviews_page(
                app_id, cursor=cursor, num_per_page=num_per_page, language=language, day_range=day_range
            )
            pages += 1
            if not summary and isinstance(page.get("query_summary"), dict):
                summary = page["query_summary"]
            batch = page.get("reviews") or []
            for review in batch:
                review_id = str(review.get("recommendationid") or "")
                if review_id and review_id not in seen:
                    seen.add(review_id)
                    reviews.append(review)
            next_cursor = str(page.get("cursor") or "")
            if on_page is not None:
                on_page(
                    {
                        "page_index": pages,
                        "cursor": cursor,
                        "next_cursor": next_cursor,
                        "reviews": batch,
                        "summary": page.get("query_summary") or {},
                    }
                )
            if len(reviews) >= max_reviews:
                truncated = True
                break
            if not batch:
                break
            if not next_cursor or next_cursor == cursor or next_cursor in visited_cursors:
                break
            visited_cursors.add(next_cursor)
            cursor = next_cursor
            if page_delay > 0:
                time.sleep(page_delay + random.uniform(0, 0.2))

        return {
            "query_summary": summary,
            "reviews": reviews,
            "pages": pages,
            "fetched": len(reviews),
            "cursor": cursor,
            "truncated": truncated,
        }


def cents_to_float(value: Any) -> float:
    if value in (None, ""):
        return 0.0
    return float((Decimal(int(value)) / Decimal(100)).quantize(Decimal("0.01")))


def normalize_review_score(value: Any) -> float:
    """把 Steam 的 0-10 分制统一成 0-100。"""
    try:
        score = float(value)
    except (TypeError, ValueError):
        return 0.0
    if score <= 10:
        score *= 10
    return round(score, 2)


def parse_release_date(value: str | None) -> str | None:
    if not value:
        return None
    text = str(value).strip()
    if "即将" in text or "coming soon" in text.lower():
        return None

    match = re.search(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", text)
    if match:
        year, month, day = map(int, match.groups())
        return date(year, month, day).isoformat()

    match = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if match:
        year, month, day = map(int, match.groups())
        return date(year, month, day).isoformat()

    match = re.search(r"(\d{1,2})\s+([A-Za-z]+),\s+(\d{4})", text)
    if match:
        day, month_name, year = match.groups()
        month = datetime.strptime(month_name, "%b").month
        return date(int(year), month, int(day)).isoformat()
    return None


def build_game_row(
    app_id: int,
    details: dict[str, Any],
    tags: list[str],
    region_code: str,
    batch_id: str,
    crawl_time: datetime,
) -> dict[str, Any]:
    price_overview = details.get("price_overview") or {}
    reviews = details.get("reviews") if isinstance(details.get("reviews"), dict) else {}
    recommendations = details.get("recommendations") or {}
    platforms = details.get("platforms") or {}
    genres = details.get("genres") or []
    categories = details.get("categories") or []

    final_price = 0.0 if details.get("is_free") else cents_to_float(price_overview.get("final"))
    return {
        "app_id": int(app_id),
        "title": details.get("name", ""),
        "type": details.get("type", ""),
        "release_date": parse_release_date((details.get("release_date") or {}).get("date")),
        "price": final_price,
        "discount": int(price_overview.get("discount_percent") or 0),
        "review_score": normalize_review_score(
            reviews.get("review_score", recommendations.get("review_score"))
        ),
        "review_count": int(
            reviews.get("total_reviews")
            or recommendations.get("total")
            or 0
        ),
        "metascore": (details.get("metacritic") or {}).get("score"),
        "platforms": ",".join(
            name for name, enabled in (("windows", platforms.get("windows")), ("mac", platforms.get("mac")), ("linux", platforms.get("linux"))) if enabled
        ),
        "genres": [item.get("description", "") for item in genres if item.get("description")],
        "tags": tags,
        "categories": [item.get("description", "") for item in categories if item.get("description")],
        "developers": details.get("developers") or [],
        "publishers": details.get("publishers") or [],
        "short_description": details.get("short_description", ""),
        "source_url": STORE_APP_PAGE.format(app_id=app_id),
        "crawl_time": crawl_time.isoformat(timespec="seconds"),
        "batch_id": batch_id,
        "region": region_code,
    }


def build_region_row(
    item: dict[str, Any],
    region_code: str,
    snapshot_date: str,
    batch_id: str,
    crawl_time: datetime,
) -> dict[str, Any]:
    return {
        "app_id": int(item["app_id"]),
        "title": item.get("title", ""),
        "region_code": region_code,
        "rank_num": int(item["rank"]),
        "price": float(item.get("price") or 0),
        "price_value": float(item.get("price_value") or 0),
        "discount": int(item.get("discount") or 0),
        "rank_change": 0,
        "heat_value": 0,
        "snapshot_date": snapshot_date,
        "source_url": STORE_FEATURED,
        "crawl_time": crawl_time.isoformat(timespec="seconds"),
        "batch_id": batch_id,
    }


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
