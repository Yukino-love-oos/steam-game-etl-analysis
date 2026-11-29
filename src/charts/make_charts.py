"""基于 steam_dw 分析视图生成 Matplotlib 图表。

运行：python src/charts/make_charts.py
输出：data/charts/*.png + chart_index.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.db.connection import get_connection

CHART_DIR = PROJECT_ROOT / "data" / "charts"
COLORS = ["#2E75B6", "#70AD47", "#ED7D31", "#A5A5A5", "#5B9BD5", "#FFC000", "#264478", "#9E480E"]
GRID_COLOR = "#D9E2F3"


def setup_style() -> None:
    plt.rcParams.update(
        {
            "font.sans-serif": ["Microsoft YaHei", "SimHei", "DengXian", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": "#BFBFBF",
            "axes.grid": True,
            "grid.color": GRID_COLOR,
            "grid.linewidth": 0.8,
            "grid.alpha": 0.9,
            "axes.axisbelow": True,
            "axes.titlesize": 15,
            "axes.titleweight": "bold",
            "axes.labelsize": 11,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "legend.fontsize": 9,
        }
    )


def fetch(conn, sql: str) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql)
        rows = cur.fetchall()
    return pd.DataFrame(rows)


def short_title(value: str, limit: int = 18) -> str:
    return value if len(value) <= limit else value[: limit - 1] + "…"


def save(fig, filename: str) -> str:
    path = CHART_DIR / filename
    fig.savefig(path, dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"已生成 {path}")
    return filename


def bar_labels(ax, bars, fmt: str = "%d", padding: int = 3) -> None:
    ax.bar_label(bars, fmt=fmt, padding=padding, fontsize=8, color="#404040")


def chart_genre(conn) -> str:
    df = fetch(conn, "SELECT genre_name, game_count, share FROM v_genre_share WHERE game_count > 0 ORDER BY game_count DESC, genre_name LIMIT 10")
    df = df.sort_values("game_count")
    fig, ax = plt.subplots(figsize=(9, 5.2))
    colors = [COLORS[0] if i < len(df) - 3 else COLORS[1] for i in range(len(df))]
    bars = ax.barh(df["genre_name"], df["game_count"], color=colors, height=0.62)
    bar_labels(ax, bars)
    ax.set_title("热销游戏品类分布（TOP 10）")
    ax.set_xlabel("游戏数量")
    ax.set_ylabel("")
    ax.set_xlim(0, df["game_count"].max() * 1.18)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    return save(fig, "01_genre_distribution.png")


def chart_tag(conn) -> str:
    df = fetch(conn, "SELECT tag_name, game_count FROM v_tag_demand WHERE game_count > 0 ORDER BY game_count DESC, tag_name LIMIT 20")
    df = df.sort_values("game_count")
    fig, ax = plt.subplots(figsize=(9, 6.8))
    bars = ax.barh(df["tag_name"], df["game_count"], color=COLORS[4], height=0.65)
    bar_labels(ax, bars)
    ax.set_title("玩家标签热度 TOP 20")
    ax.set_xlabel("关联游戏数量")
    ax.set_xlim(0, df["game_count"].max() * 1.12)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    return save(fig, "02_tag_top20.png")


def chart_price(conn) -> str:
    df = fetch(conn, "SELECT price_band, game_count, share FROM v_price_bands")
    df["game_count"] = pd.to_numeric(df["game_count"], errors="coerce").fillna(0).astype(int)
    df["share"] = pd.to_numeric(df["share"], errors="coerce").fillna(0).astype(float)
    order = ["免费", "0-20", "20-50", "50-100", "100+"]
    df["price_band"] = pd.Categorical(df["price_band"], categories=order, ordered=True)
    df = df.sort_values("price_band")
    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.bar(df["price_band"].astype(str), df["game_count"], color=[COLORS[2], COLORS[0], COLORS[4], COLORS[5], COLORS[6]], width=0.6)
    bar_labels(ax, bars)
    ax.set_title("热销游戏价格区间分布")
    ax.set_xlabel("价格区间（元）")
    ax.set_ylabel("游戏数量")
    ax.set_ylim(0, df["game_count"].max() * 1.2)
    ax2 = ax.twinx()
    ax2.plot(df["price_band"].astype(str), df["share"] * 100, marker="o", color="#C00000", linewidth=1.6, label="占比")
    ax2.set_ylabel("占比（%）", color="#C00000")
    ax2.tick_params(axis="y", colors="#C00000")
    ax2.set_ylim(0, max(df["share"] * 100) * 1.3)
    ax2.grid(False)
    for spine in ["top"]:
        ax.spines[spine].set_visible(False)
        ax2.spines[spine].set_visible(False)
    return save(fig, "03_price_bands.png")


def chart_discount(conn) -> str:
    df = fetch(conn, "SELECT discount_band, game_count, avg_discount FROM v_discount_analysis")
    order = ["无折扣", "1-19%", "20-49%", "50-74%", "75%+"]
    df["discount_band"] = pd.Categorical(df["discount_band"], categories=order, ordered=True)
    df = df.sort_values("discount_band")
    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.bar(df["discount_band"].astype(str), df["game_count"], color=COLORS[1], width=0.6)
    bar_labels(ax, bars)
    ax.set_title("热销游戏折扣力度分布")
    ax.set_xlabel("折扣区间")
    ax.set_ylabel("游戏数量")
    ax.set_ylim(0, df["game_count"].max() * 1.2)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    return save(fig, "04_discount_bands.png")


def chart_top10(conn) -> str:
    df = fetch(conn, "SELECT rank_num, title, price, discount FROM v_region_top WHERE region_name = '中国区' ORDER BY rank_num LIMIT 10")
    df = df.sort_values("rank_num", ascending=False)
    fig, ax = plt.subplots(figsize=(9.5, 5.8))
    colors = [COLORS[0] if d == 0 else COLORS[2] for d in df["discount"]]
    bars = ax.barh(df["title"].map(short_title), df["rank_num"], color=colors, height=0.6)
    for bar, (_, row) in zip(bars, df.iterrows()):
        price_text = "免费" if row["price"] == 0 else f"¥{row['price']:.0f}"
        discount_text = f"  -{int(row['discount'])}%" if row["discount"] > 0 else ""
        ax.text(bar.get_width() + 0.3, bar.get_y() + bar.get_height() / 2, f"{price_text}{discount_text}", va="center", fontsize=8)
    ax.set_title("中国区 Steam 热销榜 TOP 10")
    ax.set_xlabel("榜单排名")
    ax.set_xlim(0, 12)
    ax.invert_xaxis()
    ax.set_xticks(range(1, 11))
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    return save(fig, "05_region_top10.png")


def chart_review_sentiment(conn) -> str:
    df = fetch(
        conn,
        """
        SELECT g.title,
               SUM(CASE WHEN fr.voted_up = 1 THEN 1 ELSE 0 END) AS positive,
               SUM(CASE WHEN fr.voted_up = 0 THEN 1 ELSE 0 END) AS negative
        FROM fact_review fr
        JOIN dim_game g ON g.game_id = fr.game_id
        GROUP BY g.game_id, g.title
        ORDER BY positive + negative DESC
        LIMIT 12
        """,
    )
    df["positive"] = pd.to_numeric(df["positive"], errors="coerce").fillna(0).astype(int)
    df["negative"] = pd.to_numeric(df["negative"], errors="coerce").fillna(0).astype(int)
    df["total"] = df["positive"] + df["negative"]
    df["positive_rate"] = (df["positive"] / df["total"]).astype(float)
    df = df.iloc[::-1].reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(9, 4.8))
    y = range(len(df))
    ax.barh(list(y), df["positive"], color=COLORS[1], height=0.62, label="好评")
    ax.barh(list(y), df["negative"], left=df["positive"], color=COLORS[2], height=0.62, label="差评")
    ax.set_yticks(list(y))
    ax.set_yticklabels([short_title(t, 40) for t in df["title"]], fontsize=8.6)
    for i, rate in enumerate(df["positive_rate"]):
        ax.text(df["total"].iloc[i] * 1.012, i, f"{rate:.1%}", va="center", fontsize=8.5, color="#404040")
    ax.set_title("评论情感分布（评论量 TOP 12 游戏）")
    ax.set_xlabel("评论数量")
    ax.set_xlim(0, df["total"].max() * 1.16)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, frameon=False)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    return save(fig, "06_review_sentiment.png")


def chart_review_timeline(conn) -> str:
    df = fetch(
        conn,
        """
        SELECT d.year AS y, d.month AS m,
               COUNT(*) AS review_count,
               ROUND(SUM(CASE WHEN fr.voted_up = 1 THEN 1 ELSE 0 END) / COUNT(*), 4) AS positive_rate
        FROM fact_review fr
        JOIN dim_date d ON d.date_id = fr.date_id
        GROUP BY d.year, d.month
        ORDER BY d.year, d.month
        """,
    )
    df["review_month"] = df.apply(lambda r: f"{int(r['y'])}-{int(r['m']):02d}", axis=1)
    df["review_count"] = pd.to_numeric(df["review_count"], errors="coerce").fillna(0).astype(int)
    df["positive_rate"] = pd.to_numeric(df["positive_rate"], errors="coerce").fillna(0).astype(float)
    fig, ax = plt.subplots(figsize=(9.2, 4.6))
    ax.bar(df["review_month"], df["review_count"], color=COLORS[4], width=0.55, label="评论数")
    ax.set_ylabel("评论数量")
    ax.set_title("评论月度分布")
    ax2 = ax.twinx()
    ax2.plot(df["review_month"], df["positive_rate"] * 100, color="#C00000", marker="o", markersize=4, linewidth=1.6, label="好评率")
    ax2.set_ylabel("好评率（%）", color="#C00000")
    ax2.tick_params(axis="y", colors="#C00000")
    ax2.set_ylim(80, 95)
    ax2.grid(False)
    ax.set_ylim(0, df["review_count"].max() * 1.18)
    for i, count in enumerate(df["review_count"]):
        ax.text(i, count * 1.015, f"{count/10000:.1f}万", ha="center", fontsize=8, color="#404040")
    for spine in ["top"]:
        ax.spines[spine].set_visible(False)
        ax2.spines[spine].set_visible(False)
    return save(fig, "07_review_timeline.png")


def chart_developer(conn) -> str:
    df = fetch(
        conn,
        """
        SELECT dev.developer_name, COUNT(DISTINCT g.game_id) AS game_count
        FROM dim_game g
        LEFT JOIN dim_developer dev ON dev.developer_id = g.developer_id
        WHERE dev.developer_name <> '未知'
        GROUP BY dev.developer_name
        ORDER BY game_count DESC, dev.developer_name
        LIMIT 10
        """,
    )
    df["game_count"] = pd.to_numeric(df["game_count"], errors="coerce").fillna(0).astype(int)
    df = df.sort_values("game_count")
    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.barh(df["developer_name"], df["game_count"], color=COLORS[6], height=0.6)
    bar_labels(ax, bars)
    ax.set_title("开发商热销游戏数量 TOP 10")
    ax.set_xlabel("进入热销榜的游戏数量")
    ax.set_xlim(0, df["game_count"].max() * 1.15)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    return save(fig, "08_developer_output.png")


def chart_price_rank(conn) -> str:
    df = fetch(
        conn,
        """
        SELECT g.title, g.price, g.discount, f.rank_num
        FROM dim_game g
        JOIN fact_region_sales f ON f.game_id = g.game_id
        JOIN dim_region r ON r.region_id = f.region_id
        WHERE r.region_code = 'CN'
        """,
    )
    df["price"] = pd.to_numeric(df["price"], errors="coerce").fillna(0).astype(float)
    df["discount"] = pd.to_numeric(df["discount"], errors="coerce").fillna(0).astype(int)
    df["rank_num"] = pd.to_numeric(df["rank_num"], errors="coerce").fillna(0).astype(int)
    fig, ax = plt.subplots(figsize=(9, 5))
    scatter = ax.scatter(
        df["rank_num"],
        df["price"],
        c=df["discount"],
        cmap="YlOrRd",
        s=70,
        edgecolor="#555555",
        linewidth=0.4,
        alpha=0.9,
    )
    ax.set_title("中国区热销榜排名与价格关系")
    ax.set_xlabel("榜单排名")
    ax.set_ylabel("当前价格（元）")
    ax.invert_xaxis()
    cbar = fig.colorbar(scatter, ax=ax)
    cbar.set_label("折扣力度（%）")
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    return save(fig, "09_price_rank.png")


def main() -> None:
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    setup_style()
    conn = get_connection("steam_dw")
    try:
        files = [
            {"file": chart_genre(conn), "title": "热销游戏品类分布"},
            {"file": chart_tag(conn), "title": "玩家标签热度"},
            {"file": chart_price(conn), "title": "价格区间分布"},
            {"file": chart_discount(conn), "title": "折扣力度分布"},
            {"file": chart_top10(conn), "title": "中国区热销榜 TOP 10"},
            {"file": chart_review_sentiment(conn), "title": "评论情感分布"},
            {"file": chart_review_timeline(conn), "title": "评论月度分布"},
            {"file": chart_developer(conn), "title": "开发商游戏数量"},
            {"file": chart_price_rank(conn), "title": "排名与价格关系"},
        ]
    finally:
        conn.close()

    index_path = CHART_DIR / "chart_index.json"
    index_path.write_text(json.dumps(files, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"图表索引: {index_path}")


if __name__ == "__main__":
    main()
