"""Steam 游戏市场分析系统 Flask 入口。"""

from __future__ import annotations

import json
import math
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from flask import Flask, abort, jsonify, render_template, request, send_from_directory

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.web.db import query, query_one, scalar

CHART_DIR = PROJECT_ROOT / "data" / "charts"
CLEAN_DIR = PROJECT_ROOT / "data" / "clean"
PAGE_SIZE = 12
CURRENCY_SYMBOLS = {"CNY": "¥", "HKD": "HK$", "USD": "$"}
REGION_NOTES = {
    "CN": ("人民币计价", "中国区榜单，价格以 CNY 结算，适合作为主分析口径。"),
    "HK": ("港币计价", "香港区榜单，价格以 HKD 结算，可观察同一款游戏的区域定价差异。"),
    "GLOBAL": ("美元计价", "全球区榜单，价格以 USD 结算，反映 Steam 美区热销结构。"),
}

app = Flask(__name__, template_folder="templates", static_folder="static")


@app.template_filter("money")
def money_filter(value: Any, currency: str = "CNY") -> str:
    try:
        amount = float(value or 0)
    except (TypeError, ValueError):
        amount = 0.0
    if amount <= 0:
        return "免费"
    symbol = CURRENCY_SYMBOLS.get((currency or "CNY").upper(), "¥")
    return f"{symbol}{amount:,.2f}"



def load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_charts() -> list[dict[str, str]]:
    payload = load_json(CHART_DIR / "chart_index.json")
    return payload if isinstance(payload, list) else []


def load_quality() -> dict[str, Any]:
    return load_json(CLEAN_DIR / "data_quality_report.json")


_ANALYSIS_CACHE: dict[str, Any] = {"at": 0.0, "data": None}
_ANALYSIS_TTL = 120


def build_analysis_payload() -> dict[str, Any]:
    """分析页数据缓存 120 秒，避免百万评论聚合被反复触发。"""
    now = time.time()
    if _ANALYSIS_CACHE["data"] is not None and now - _ANALYSIS_CACHE["at"] < _ANALYSIS_TTL:
        return _ANALYSIS_CACHE["data"]
    payload = _compute_analysis_payload()
    _ANALYSIS_CACHE["data"] = payload
    _ANALYSIS_CACHE["at"] = now
    return payload


def _compute_analysis_payload() -> dict[str, Any]:
    """把九张静态图背后的数据整理成 Chart.js 可直接消费的结构。"""
    genres = query(
        """
        SELECT genre_name AS name, game_count AS value, share
        FROM v_genre_share
        WHERE game_count > 0
        ORDER BY game_count DESC, genre_name
        LIMIT 12
        """
    )
    tags = query(
        """
        SELECT tag_name AS name, game_count AS value, share
        FROM v_tag_demand
        WHERE game_count > 0
        ORDER BY game_count DESC, tag_name
        LIMIT 20
        """
    )
    price_bands = query("SELECT price_band AS band, game_count AS value, share FROM v_price_bands")
    discount_bands = query(
        "SELECT discount_band AS band, game_count AS value, avg_discount FROM v_discount_analysis"
    )
    region_rows = query(
        """
        SELECT r.region_code AS code, r.region_name AS name, r.currency,
               f.rank_num AS rank_no, g.game_id, g.title, f.price, f.discount
        FROM fact_region_sales f
        JOIN dim_game g ON g.game_id = f.game_id
        JOIN dim_region r ON r.region_id = f.region_id
        ORDER BY r.region_id, f.rank_num
        """
    )
    regions: dict[str, dict[str, Any]] = {}
    for row in region_rows:
        code = row["code"]
        bucket = regions.setdefault(
            code,
            {
                "code": code,
                "name": row["name"],
                "currency": row["currency"],
                "symbol": CURRENCY_SYMBOLS.get(row["currency"], "¥"),
                "rows": [],
            },
        )
        bucket["rows"].append(
            {
                "rank": int(row["rank_no"] or 0),
                "game_id": int(row["game_id"]),
                "title": row["title"],
                "price": float(row["price"] or 0),
                "discount": int(row["discount"] or 0),
            }
        )

    sentiment_games = query(
        """
        SELECT g.title, COUNT(*) AS total,
               SUM(CASE WHEN fr.voted_up = 1 THEN 1 ELSE 0 END) AS positive,
               ROUND(AVG(fr.playtime), 1) AS avg_playtime
        FROM fact_review fr
        JOIN dim_game g ON g.game_id = fr.game_id
        GROUP BY g.game_id, g.title
        ORDER BY total DESC
        """
    )
    sentiment_total = sum(int(row["total"] or 0) for row in sentiment_games)
    sentiment_positive = sum(int(row["positive"] or 0) for row in sentiment_games)

    timeline_rows = query(
        """
        SELECT d.date,
               SUM(CASE WHEN fr.voted_up = 1 THEN 1 ELSE 0 END) AS positive,
               SUM(CASE WHEN fr.voted_up = 0 THEN 1 ELSE 0 END) AS negative,
               COUNT(*) AS total
        FROM fact_review fr
        JOIN dim_date d ON d.date_id = fr.date_id
        GROUP BY d.date
        ORDER BY d.date
        """
    )
    timeline = [
        {
            "date": str(row["date"]),
            "positive": int(row["positive"] or 0),
            "negative": int(row["negative"] or 0),
            "total": int(row["total"] or 0),
        }
        for row in timeline_rows
    ]

    developers = query(
        """
        SELECT developer_name AS name, game_count AS value, avg_review_score
        FROM v_developer_output
        WHERE game_count > 0
        ORDER BY game_count DESC, developer_name
        LIMIT 10
        """
    )
    price_rank = query(
        """
        SELECT g.title, g.price, g.discount, MIN(f.rank_num) AS rank_no
        FROM dim_game g
        JOIN fact_region_sales f ON f.game_id = g.game_id
        JOIN dim_region r ON r.region_id = f.region_id
        WHERE r.region_code = 'CN'
        GROUP BY g.game_id, g.title, g.price, g.discount
        ORDER BY rank_no ASC
        """
    )

    for collection in (genres, tags, price_bands, discount_bands, developers):
        for row in collection:
            row["value"] = int(row["value"] or 0)
            if "share" in row:
                row["share"] = float(row["share"] or 0)
            if "avg_discount" in row:
                row["avg_discount"] = float(row["avg_discount"] or 0)
            if "avg_review_score" in row:
                row["avg_review_score"] = float(row["avg_review_score"] or 0)

    positive_rate = round(sentiment_positive / sentiment_total * 100, 1) if sentiment_total else 0.0
    def band_value(*bands: str) -> int:
        return sum(row["value"] for row in price_bands + discount_bands if row.get("band") in bands)

    insights = {
        "free": band_value("免费"),
        "cny_games": sum(row["value"] for row in price_bands),
        "high_price": band_value("100+"),
        "heavy_discount": band_value("50-74%", "75%+"),
        "positive_rate": positive_rate,
    }

    return {
        "summary": {
            "games": int(scalar("SELECT COUNT(*) AS n FROM dim_game") or 0),
            "sales": int(scalar("SELECT COUNT(*) AS n FROM fact_region_sales") or 0),
            "reviews": int(scalar("SELECT COUNT(*) AS n FROM fact_review") or 0),
            "genres": int(scalar("SELECT COUNT(*) AS n FROM dim_genre") or 0),
            "tags": int(scalar("SELECT COUNT(*) AS n FROM dim_tag") or 0),
            "regions": int(scalar("SELECT COUNT(*) AS n FROM dim_region") or 0),
            "positive": sentiment_positive,
            "total_reviews": sentiment_total,
            "positive_rate": positive_rate,
        },
        "insights": insights,
        "genres": genres,
        "tags": tags,
        "price_bands": price_bands,
        "discount_bands": discount_bands,
        "regions": list(regions.values()),
        "sentiment": {
            "positive": sentiment_positive,
            "negative": sentiment_total - sentiment_positive,
            "total": sentiment_total,
            "games": [
                {
                    "title": row["title"],
                    "total": int(row["total"] or 0),
                    "positive": int(row["positive"] or 0),
                    "avg_playtime": float(row["avg_playtime"] or 0),
                }
                for row in sentiment_games
            ],
        },
        "timeline": timeline,
        "developers": developers,
        "price_rank": [
            {
                "title": row["title"],
                "price": float(row["price"] or 0),
                "discount": int(row["discount"] or 0),
                "rank": int(row["rank_no"] or 0),
            }
            for row in price_rank
        ],
    }


@app.context_processor
def inject_common() -> dict[str, Any]:
    quality = load_quality()
    return {
        "snapshot": quality.get("snapshot", "2026-11-24"),
        "batch_id": quality.get("batch_id", ""),
        "current_year": datetime.now().year,
        "currency_symbols": CURRENCY_SYMBOLS,
        "region_notes": REGION_NOTES,
    }


@app.get("/")
def index():
    stats = {
        "games": int(scalar("SELECT COUNT(*) AS n FROM dim_game") or 0),
        "sales": int(scalar("SELECT COUNT(*) AS n FROM fact_region_sales") or 0),
        "reviews": int(scalar("SELECT COUNT(*) AS n FROM fact_review") or 0),
        "tags": int(scalar("SELECT COUNT(*) AS n FROM dim_tag WHERE tag_id IN (SELECT tag_id FROM bridge_game_tag)") or 0),
        "regions": int(scalar("SELECT COUNT(*) AS n FROM dim_region") or 0),
        "genres": int(scalar("SELECT COUNT(*) AS n FROM dim_genre") or 0),
    }
    avg_price = scalar("SELECT AVG(price) AS v FROM dim_game WHERE currency = 'CNY'") or 0
    stats["avg_price"] = round(float(avg_price), 1)
    stats["free"] = int(scalar("SELECT COUNT(*) AS n FROM dim_game WHERE price = 0") or 0)

    top_games = query(
        """
        SELECT f.rank_num, g.game_id, g.title, f.price, f.discount, r.currency
        FROM fact_region_sales f
        JOIN dim_game g ON g.game_id = f.game_id
        JOIN dim_region r ON r.region_id = f.region_id
        WHERE r.region_code = 'CN'
        ORDER BY f.rank_num
        LIMIT 6
        """
    )
    top_genres = query(
        """
        SELECT genre_name, game_count, share
        FROM v_genre_share
        WHERE game_count > 0
        ORDER BY game_count DESC, genre_name
        LIMIT 6
        """
    )
    region_cards = query(
        """
        SELECT r.region_code, r.region_name, r.currency, COUNT(*) AS sale_count,
               ROUND(AVG(f.price), 2) AS avg_price,
               MAX(CASE WHEN f.rank_num = 1 THEN g.title END) AS top_title,
               MAX(CASE WHEN f.rank_num = 1 THEN f.price END) AS top_price
        FROM fact_region_sales f
        JOIN dim_game g ON g.game_id = f.game_id
        JOIN dim_region r ON r.region_id = f.region_id
        GROUP BY r.region_id, r.region_code, r.region_name, r.currency
        ORDER BY r.region_id
        """
    )
    price_bands = query("SELECT price_band AS band, game_count AS value, share FROM v_price_bands")
    charts = load_charts()
    return render_template(
        "index.html",
        stats=stats,
        top_games=top_games,
        top_genres=top_genres,
        region_cards=region_cards,
        price_bands=price_bands,
        charts=charts[:4],
    )


@app.get("/games")
def games():
    keyword = request.args.get("q", "").strip()
    genre = request.args.get("genre", "").strip()
    currency = request.args.get("currency", "").strip().upper()
    sort_key = request.args.get("sort", "rank").strip()
    page = max(1, request.args.get("page", 1, type=int))

    where: list[str] = ["1 = 1"]
    params: list[Any] = []
    if keyword:
        where.append("g.title LIKE %s")
        params.append(f"%{keyword}%")
    if genre:
        where.append(
            """
            EXISTS (
                SELECT 1 FROM bridge_game_genre bgf
                JOIN dim_genre gef ON gef.genre_id = bgf.genre_id
                WHERE bgf.game_id = g.game_id AND gef.genre_name = %s
            )
            """
        )
        params.append(genre)
    if currency:
        where.append("g.currency = %s")
        params.append(currency)

    count_sql = f"SELECT COUNT(*) AS n FROM dim_game g WHERE {' AND '.join(where)}"
    total = int(scalar(count_sql, params) or 0)
    pages = max(1, math.ceil(total / PAGE_SIZE))
    page = min(page, pages)
    offset = (page - 1) * PAGE_SIZE

    sort_map = {
        "rank": "best_rank IS NULL, best_rank ASC, g.discount DESC",
        "price_asc": "g.price ASC, g.title ASC",
        "price_desc": "g.price DESC, g.title ASC",
        "discount": "g.discount DESC, best_rank ASC",
        "popular": "g.review_count DESC, best_rank ASC",
        "title": "g.title ASC",
    }
    order_by = sort_map.get(sort_key, sort_map["rank"])

    rows = query(
        f"""
        SELECT g.game_id, g.title, g.price, g.currency, g.discount, g.review_count, g.release_date,
               d.developer_name,
               (SELECT MIN(f.rank_num) FROM fact_region_sales f WHERE f.game_id = g.game_id) AS best_rank,
               GROUP_CONCAT(DISTINCT ge.genre_name ORDER BY ge.genre_name SEPARATOR ' / ') AS genres
        FROM dim_game g
        LEFT JOIN dim_developer d ON d.developer_id = g.developer_id
        LEFT JOIN bridge_game_genre bg ON bg.game_id = g.game_id
        LEFT JOIN dim_genre ge ON ge.genre_id = bg.genre_id
        WHERE {' AND '.join(where)}
        GROUP BY g.game_id, g.title, g.price, g.currency, g.discount, g.review_count, g.release_date, d.developer_name
        ORDER BY {order_by}
        LIMIT %s OFFSET %s
        """,
        params + [PAGE_SIZE, offset],
    )
    genre_options = query(
        """
        SELECT genre_name, game_count
        FROM v_genre_share
        WHERE game_count > 0
        ORDER BY game_count DESC, genre_name
        """
    )
    currency_options = query(
        """
        SELECT currency, COUNT(*) AS game_count
        FROM dim_game
        GROUP BY currency
        ORDER BY FIELD(currency, 'CNY', 'HKD', 'USD'), currency
        """
    )
    return render_template(
        "games.html",
        games=rows,
        genre_options=genre_options,
        currency_options=currency_options,
        keyword=keyword,
        selected_genre=genre,
        selected_currency=currency,
        sort_key=sort_key,
        page=page,
        pages=pages,
        total=total,
    )


@app.get("/game/<int:game_id>")
def game_detail(game_id: int):
    game = query_one(
        """
        SELECT g.*, d.developer_name, p.publisher_name
        FROM dim_game g
        LEFT JOIN dim_developer d ON d.developer_id = g.developer_id
        LEFT JOIN dim_publisher p ON p.publisher_id = g.publisher_id
        WHERE g.game_id = %s
        """,
        (game_id,),
    )
    if not game:
        abort(404)
    genres = query(
        """
        SELECT ge.genre_name
        FROM bridge_game_genre bg
        JOIN dim_genre ge ON ge.genre_id = bg.genre_id
        WHERE bg.game_id = %s
        ORDER BY ge.genre_name
        """,
        (game_id,),
    )
    tags = query(
        """
        SELECT ta.tag_name
        FROM bridge_game_tag bt
        JOIN dim_tag ta ON ta.tag_id = bt.tag_id
        WHERE bt.game_id = %s
        ORDER BY ta.tag_name
        """,
        (game_id,),
    )
    sales = query(
        """
        SELECT r.region_code, r.region_name, r.currency, f.rank_num, f.price, f.discount,
               f.rank_change, f.heat_value, d.date AS stat_date
        FROM fact_region_sales f
        JOIN dim_region r ON r.region_id = f.region_id
        JOIN dim_date d ON d.date_id = f.date_id
        WHERE f.game_id = %s
        ORDER BY f.rank_num
        """,
        (game_id,),
    )
    review_summary = query_one(
        """
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN fr.voted_up = 1 THEN 1 ELSE 0 END) AS positive,
               ROUND(AVG(fr.playtime), 1) AS avg_playtime,
               MIN(d.date) AS first_date,
               MAX(d.date) AS last_date
        FROM fact_review fr
        LEFT JOIN dim_date d ON d.date_id = fr.date_id
        WHERE fr.game_id = %s
        """,
        (game_id,),
    )
    total = int((review_summary or {}).get("total") or 0)
    positive = int((review_summary or {}).get("positive") or 0)
    review_summary = review_summary or {}
    review_summary["positive_rate"] = round(positive / total, 4) if total else 0

    reviews = query(
        """
        SELECT fr.review_id, fr.voted_up, fr.votes_up, fr.playtime, fr.language, fr.review_text,
               d.date AS review_date
        FROM fact_review fr
        LEFT JOIN dim_date d ON d.date_id = fr.date_id
        WHERE fr.game_id = %s
        ORDER BY fr.votes_up DESC, d.date DESC
        LIMIT 12
        """,
        (game_id,),
    )
    similar = []
    if genres:
        genre_names = [row["genre_name"] for row in genres]
        placeholders = ", ".join(["%s"] * len(genre_names))
        similar = query(
            f"""
            SELECT DISTINCT g.game_id, g.title, g.price, g.currency, g.discount, g.review_count,
                   (SELECT MIN(f.rank_num) FROM fact_region_sales f WHERE f.game_id = g.game_id) AS best_rank
            FROM dim_game g
            JOIN bridge_game_genre bg ON bg.game_id = g.game_id
            JOIN dim_genre ge ON ge.genre_id = bg.genre_id
            WHERE g.game_id <> %s AND ge.genre_name IN ({placeholders})
            ORDER BY best_rank IS NULL, best_rank ASC
            LIMIT 4
            """,
            [game_id] + genre_names,
        )
    return render_template(
        "game_detail.html",
        game=game,
        genres=genres,
        tags=tags,
        sales=sales,
        review_summary=review_summary,
        reviews=reviews,
        similar=similar,
    )


@app.get("/rankings")
def rankings():
    region_options = query(
        """
        SELECT r.region_code, r.region_name, r.currency, COUNT(f.sales_id) AS sale_count
        FROM dim_region r
        LEFT JOIN fact_region_sales f ON f.region_id = r.region_id
        GROUP BY r.region_id, r.region_code, r.region_name, r.currency
        ORDER BY r.region_id
        """
    )
    valid_codes = {row["region_code"] for row in region_options}
    region_code = request.args.get("region", "CN").upper()
    if region_code not in valid_codes:
        region_code = "CN"

    rows = query(
        """
        SELECT f.rank_num, g.title, g.game_id, f.price, f.discount, f.rank_change, f.heat_value,
               r.currency, r.region_name, d.date AS stat_date
        FROM fact_region_sales f
        JOIN dim_game g ON g.game_id = f.game_id
        JOIN dim_region r ON r.region_id = f.region_id
        JOIN dim_date d ON d.date_id = f.date_id
        WHERE r.region_code = %s
        ORDER BY f.rank_num
        LIMIT 50
        """,
        (region_code,),
    )
    selected_region = next((row for row in region_options if row["region_code"] == region_code), None)
    region_summary = query_one(
        """
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN f.price = 0 THEN 1 ELSE 0 END) AS free_count,
               SUM(CASE WHEN f.discount > 0 THEN 1 ELSE 0 END) AS discounted_count,
               ROUND(AVG(f.price), 2) AS avg_price,
               ROUND(AVG(f.discount), 1) AS avg_discount
        FROM fact_region_sales f
        JOIN dim_region r ON r.region_id = f.region_id
        WHERE r.region_code = %s
        """,
        (region_code,),
    ) or {}
    region_genres = query(
        """
        SELECT ge.genre_name, COUNT(DISTINCT g.game_id) AS game_count
        FROM fact_region_sales f
        JOIN dim_game g ON g.game_id = f.game_id
        JOIN dim_region r ON r.region_id = f.region_id
        JOIN bridge_game_genre bg ON bg.game_id = g.game_id
        JOIN dim_genre ge ON ge.genre_id = bg.genre_id
        WHERE r.region_code = %s
        GROUP BY ge.genre_id, ge.genre_name
        ORDER BY game_count DESC, ge.genre_name
        LIMIT 4
        """,
        (region_code,),
    )
    region_publishers = query(
        """
        SELECT p.publisher_name, COUNT(*) AS game_count
        FROM fact_region_sales f
        JOIN dim_game g ON g.game_id = f.game_id
        JOIN dim_region r ON r.region_id = f.region_id
        JOIN dim_publisher p ON p.publisher_id = g.publisher_id
        WHERE r.region_code = %s
        GROUP BY p.publisher_id, p.publisher_name
        ORDER BY game_count DESC, p.publisher_name
        LIMIT 3
        """,
        (region_code,),
    )
    note = REGION_NOTES.get(region_code, ("区域榜单", "按 fact_region_sales 的 rank_num 排序。"))
    return render_template(
        "rankings.html",
        rows=rows,
        region_options=region_options,
        selected_region=selected_region,
        region_code=region_code,
        region_summary=region_summary,
        region_genres=region_genres,
        region_publishers=region_publishers,
        region_note=note,
    )


@app.get("/analysis")
def analysis():
    charts = load_charts()
    quality = load_quality()
    payload = build_analysis_payload()
    return render_template(
        "analysis.html",
        charts=charts,
        quality=quality,
        analysis_data=payload,
        price_bands=payload["price_bands"],
        discount_bands=payload["discount_bands"],
    )


@app.get("/api/analysis-data")
def api_analysis_data():
    return jsonify(build_analysis_payload())


@app.get("/recommend")
def recommend():
    genre = request.args.get("genre", "").strip()
    tag = request.args.get("tag", "").strip()
    max_price = request.args.get("max_price", 300, type=float)
    max_price = min(max(max_price or 0, 0), 500)

    where = ["g.price <= %s", "g.currency = 'CNY'"]
    params: list[Any] = [max_price]
    if genre:
        where.append(
            """
            EXISTS (
                SELECT 1 FROM bridge_game_genre bgf
                JOIN dim_genre gef ON gef.genre_id = bgf.genre_id
                WHERE bgf.game_id = g.game_id AND gef.genre_name = %s
            )
            """
        )
        params.append(genre)
    if tag:
        where.append(
            """
            EXISTS (
                SELECT 1 FROM bridge_game_tag btf
                JOIN dim_tag taf ON taf.tag_id = btf.tag_id
                WHERE btf.game_id = g.game_id AND taf.tag_name = %s
            )
            """
        )
        params.append(tag)

    rows = query(
        f"""
        SELECT g.game_id, g.title, g.price, g.currency, g.discount,
               COALESCE(v.crawled_count, g.review_count) AS review_count,
               GROUP_CONCAT(DISTINCT ge.genre_name ORDER BY ge.genre_name SEPARATOR ' / ') AS genres,
               GROUP_CONCAT(DISTINCT ta.tag_name ORDER BY ta.tag_name SEPARATOR ' / ') AS tags,
               (SELECT MIN(f.rank_num) FROM fact_region_sales f WHERE f.game_id = g.game_id) AS best_rank
        FROM dim_game g
        LEFT JOIN (
            SELECT game_id, COUNT(*) AS crawled_count
            FROM fact_review WHERE data_origin='crawled' GROUP BY game_id
        ) v ON v.game_id = g.game_id
        LEFT JOIN bridge_game_genre bg ON bg.game_id = g.game_id
        LEFT JOIN dim_genre ge ON ge.genre_id = bg.genre_id
        LEFT JOIN bridge_game_tag bt ON bt.game_id = g.game_id
        LEFT JOIN dim_tag ta ON ta.tag_id = bt.tag_id
        WHERE {' AND '.join(where)}
        GROUP BY g.game_id, g.title, g.price, g.currency, g.discount, COALESCE(v.crawled_count, g.review_count)
        ORDER BY CASE WHEN best_rank IS NULL THEN 1 ELSE 0 END, best_rank ASC, g.discount DESC
        LIMIT 12
        """,
        params,
    )
    for row in rows:
        price = float(row.get("price") or 0)
        discount = int(row.get("discount") or 0)
        rank = row.get("best_rank") or 60
        score = max(0.0, min(100.0, 92 - rank * 1.2 + discount * 0.15 + (4 if price == 0 else 0)))
        row["recommend_score"] = round(score, 1)
        reasons: list[str] = []
        if rank <= 5:
            reasons.append("榜单前 5")
        elif rank <= 20:
            reasons.append("榜单前 20")
        if discount >= 50:
            reasons.append(f"折扣 {discount}%")
        elif discount > 0:
            reasons.append(f"有 {discount}% 折扣")
        if price == 0:
            reasons.append("免费入库")
        if genre:
            reasons.append(f"匹配 {genre}")
        if tag:
            reasons.append(f"标签 {tag}")
        row["reason"] = " · ".join(reasons) if reasons else "价格在预算内"

    genre_options = query(
        """
        SELECT genre_name, game_count
        FROM v_genre_share
        WHERE game_count > 0
        ORDER BY game_count DESC, genre_name
        """
    )
    tag_options = query(
        """
        SELECT tag_name, game_count
        FROM v_tag_demand
        WHERE game_count > 0
        ORDER BY game_count DESC, tag_name
        LIMIT 24
        """
    )
    return render_template(
        "recommend.html",
        rows=rows,
        genre_options=genre_options,
        tag_options=tag_options,
        selected_genre=genre,
        selected_tag=tag,
        max_price=max_price,
        review_total=int(scalar("SELECT COUNT(*) AS n FROM fact_review WHERE data_origin='crawled'") or 0),
        review_games=int(scalar("SELECT COUNT(DISTINCT game_id) AS n FROM fact_review WHERE data_origin='crawled'") or 0),
    )


@app.get("/api/health")
def api_health():
    return jsonify(
        {
            "status": "ok",
            "games": int(scalar("SELECT COUNT(*) AS n FROM dim_game") or 0),
            "sales": int(scalar("SELECT COUNT(*) AS n FROM fact_region_sales") or 0),
            "reviews": int(scalar("SELECT COUNT(*) AS n FROM fact_review") or 0),
            "regions": int(scalar("SELECT COUNT(*) AS n FROM dim_region") or 0),
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }
    )


@app.get("/chart/<path:filename>")
def chart_file(filename: str):
    return send_from_directory(CHART_DIR, filename)


@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(
        host=os.getenv("APP_HOST", "127.0.0.1"),
        port=int(os.getenv("APP_PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
    )
