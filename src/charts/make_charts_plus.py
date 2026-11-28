"""补充图表：Pandas 内置绘图 + Seaborn 统计可视化（对应 Java Web 实验 7 / 8）。

运行：python src/charts/make_charts_plus.py
输出：data/charts/10~14*.png，并合并进 chart_index.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
CHART_SRC = Path(__file__).resolve().parent
if str(CHART_SRC) not in sys.path:
    sys.path.insert(0, str(CHART_SRC))

from make_charts import CHART_DIR, COLORS, bar_labels, fetch, save, setup_style
from src.db.connection import get_connection

DISCOUNT_ORDER = ["无折扣", "1-29%", "30-49%", "50%+"]


def to_discount_band(discount: float) -> str:
    if discount <= 0:
        return "无折扣"
    if discount < 30:
        return "1-29%"
    if discount < 50:
        return "30-49%"
    return "50%+"


def chart_region_genre_stack(conn) -> str:
    """Pandas 内置绘图：stacked bar（各地区品类结构）。"""
    df = fetch(
        conn,
        """
        SELECT r.region_name AS region, ge.genre_name AS genre, COUNT(DISTINCT bg.game_id) AS games
        FROM fact_region_sales f
        JOIN dim_region r ON r.region_id = f.region_id
        JOIN bridge_game_genre bg ON bg.game_id = f.game_id
        JOIN dim_genre ge ON ge.genre_id = bg.genre_id
        GROUP BY r.region_name, ge.genre_name
        """,
    )
    totals = df.groupby("genre")["games"].sum().sort_values(ascending=False)
    top = list(totals.head(8).index)
    frame = (
        df[df["genre"].isin(top)]
        .pivot(index="region", columns="genre", values="games")
        .reindex(columns=top)
        .fillna(0)
        .astype(int)
    )
    frame = frame.loc[frame.sum(axis=1).sort_values(ascending=False).index]

    fig, ax = plt.subplots(figsize=(9.6, 5.8))
    frame.plot(kind="bar", stacked=True, ax=ax, width=0.58, color=COLORS[: len(top)], edgecolor="white", linewidth=0.6, rot=0)
    ax.set_xticklabels(list(frame.index), rotation=0, fontsize=10)
    ax.tick_params(axis="x", pad=6)
    for container in ax.containers:
        labels = [int(v) if v >= 3 else "" for v in container.datavalues]
        ax.bar_label(container, labels=labels, label_type="center", fontsize=8, color="white")
    for idx, region in enumerate(frame.index):
        ax.text(idx, frame.loc[region].sum() + 1.2, int(frame.loc[region].sum()), ha="center", fontsize=9, color="#404040")
    ax.set_title("各地区热销榜品类结构（TOP 8 品类）")
    ax.set_xlabel("")
    ax.set_ylabel("关联游戏数（同一游戏可计入多个品类）")
    ax.set_ylim(0, frame.sum(axis=1).max() * 1.15)
    ax.legend(title="", ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.16), frameon=False)
    fig.subplots_adjust(bottom=0.26)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    return save(fig, "10_region_genre_stack.png")


def chart_region_share_pie(conn) -> str:
    """Pandas 内置绘图：value_counts().plot.pie（榜单记录地区占比）。"""
    df = fetch(
        conn,
        """
        SELECT r.region_name AS region_name, COUNT(*) AS n
        FROM fact_region_sales f
        JOIN dim_region r ON r.region_id = f.region_id
        GROUP BY r.region_name
        ORDER BY n DESC
        """,
    )
    series = pd.Series(df["n"].to_numpy(), index=df["region_name"])
    fig, ax = plt.subplots(figsize=(6.6, 5.2))
    wedges, texts, autotexts = ax.pie(
        series,
        labels=[f"{k}\n{v} 条" for k, v in series.items()],
        autopct="%1.1f%%",
        startangle=110,
        colors=COLORS[: len(series)],
        explode=[0.03] * len(series),
        textprops={"fontsize": 10, "color": "#262626"},
        wedgeprops={"edgecolor": "white", "linewidth": 1.2},
        pctdistance=0.66,
    )
    for autotext in autotexts:
        autotext.set_color("white")
        autotext.set_fontsize(9)
    ax.set_title(f"区域榜单记录构成（共 {int(series.sum())} 条）")
    ax.set_ylabel("")
    return save(fig, "11_region_share_pie.png")


def chart_genre_discount_heatmap(conn) -> str:
    """Seaborn：heatmap（品类 × 折扣带 的游戏数）。"""
    df = fetch(
        conn,
        """
        SELECT g.discount AS discount, ge.genre_name AS genre
        FROM dim_game g
        JOIN bridge_game_genre bg ON bg.game_id = g.game_id
        JOIN dim_genre ge ON ge.genre_id = bg.genre_id
        """,
    )
    df["band"] = df["discount"].map(to_discount_band)
    top = list(df["genre"].value_counts().head(8).index)
    frame = (
        pd.crosstab(df["genre"], df["band"])
        .reindex(index=top, columns=DISCOUNT_ORDER)
        .fillna(0)
        .astype(int)
    )

    fig, ax = plt.subplots(figsize=(8.6, 5.4))
    sns.heatmap(
        frame,
        annot=True,
        fmt="d",
        cmap="Blues",
        linewidths=0.6,
        linecolor="white",
        cbar_kws={"label": "游戏数"},
        ax=ax,
    )
    ax.set_title("品类与折扣力度交叉分布（TOP 8 品类）")
    ax.set_xlabel("折扣带")
    ax.set_ylabel("")
    plt.setp(ax.get_xticklabels(), rotation=0)
    plt.setp(ax.get_yticklabels(), rotation=0)
    return save(fig, "12_genre_discount_heatmap.png")


def chart_cny_price_box(conn) -> str:
    """Seaborn：boxplot（中国区各品类价格离散程度）。"""
    df = fetch(
        conn,
        """
        SELECT g.price AS price, ge.genre_name AS genre
        FROM dim_game g
        JOIN bridge_game_genre bg ON bg.game_id = g.game_id
        JOIN dim_genre ge ON ge.genre_id = bg.genre_id
        WHERE g.currency = 'CNY' AND g.price > 0 AND ge.genre_name <> '免费开玩'
        """,
    )
    order = list(df["genre"].value_counts().head(6).index)
    fig, ax = plt.subplots(figsize=(9, 5.2))
    sns.boxplot(
        data=df[df["genre"].isin(order)],
        y="genre",
        x="price",
        order=order,
        hue="genre",
        palette=COLORS[: len(order)],
        legend=False,
        width=0.55,
        linewidth=1.1,
        fliersize=3,
        ax=ax,
    )
    ax.set_title("中国区付费游戏 TOP 6 品类价格分布")
    ax.set_xlabel("价格（CNY，元）")
    ax.set_ylabel("")
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    return save(fig, "13_cny_price_box.png")


def chart_discount_review_regplot(conn) -> str:
    """Seaborn：lmplot（折扣力度与评论量的分地区回归）。"""
    df = fetch(
        conn,
        """
        SELECT r.region_name AS region, g.discount AS discount, g.review_count AS review_count
        FROM fact_region_sales f
        JOIN dim_region r ON r.region_id = f.region_id
        JOIN dim_game g ON g.game_id = f.game_id
        WHERE g.review_count IS NOT NULL
        """,
    )
    df["log_reviews"] = np.log10(df["review_count"].clip(lower=0) + 1)
    df = df.rename(columns={"region": "地区"})

    grid = sns.lmplot(
        data=df,
        x="discount",
        y="log_reviews",
        hue="地区",
        height=5.2,
        aspect=1.7,
        palette=COLORS[: df["地区"].nunique()],
        scatter_kws={"alpha": 0.55, "s": 24, "linewidths": 0},
        line_kws={"linewidth": 1.8},
        ci=None,
        facet_kws={"legend_out": False},
    )
    grid.set_axis_labels("折扣力度（%）", "评论量（log10 对数刻度）")
    grid.figure.suptitle("折扣力度与评论量的关系（按地区分组回归）", y=0.98, fontsize=15, fontweight="bold")
    grid.figure.subplots_adjust(top=0.88)
    for region, sub in df.groupby("地区"):
        r = sub["discount"].corr(sub["log_reviews"])
        print(f"  {region}: n={len(sub)}, r={r:.3f}")
    print(f"  全部: n={len(df)}, r={df['discount'].corr(df['log_reviews']):.3f}")
    return save(grid.figure, "14_discount_review_regplot.png")


def main() -> None:
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    setup_style()
    sns.set_theme(style="whitegrid", font="Microsoft YaHei", rc={"axes.unicode_minus": False, "grid.color": "#E7EDF6"})
    conn = get_connection("steam_dw")
    try:
        files = [
            {"file": chart_region_genre_stack(conn), "title": "各地区品类结构"},
            {"file": chart_region_share_pie(conn), "title": "区域榜单记录构成"},
            {"file": chart_genre_discount_heatmap(conn), "title": "品类与折扣交叉分布"},
            {"file": chart_cny_price_box(conn), "title": "中国区品类价格分布"},
            {"file": chart_discount_review_regplot(conn), "title": "折扣与评论量回归"},
        ]
    finally:
        conn.close()

    index_path = CHART_DIR / "chart_index.json"
    existing = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else []
    merged = [item for item in existing if item["file"] not in {f["file"] for f in files}] + files
    index_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"图表索引: {index_path}（共 {len(merged)} 张）")


if __name__ == "__main__":
    main()


