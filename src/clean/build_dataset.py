"""读取原始 JSON，做 Pandas 清洗，输出 clean CSV/JSONL 和维度桥接表。"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_ROOT = PROJECT_ROOT / "data" / "raw" / "json"
CLEAN_DIR = PROJECT_ROOT / "data" / "clean"

LIST_COLUMNS = ["genres", "tags", "categories", "developers", "publishers", "regions"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="清洗 Steam 原始数据")
    parser.add_argument("--snapshot", default=None, help="快照日期 YYYY-MM-DD，默认最新目录")
    parser.add_argument("--output-dir", default=str(CLEAN_DIR), help="清洗输出目录")
    return parser.parse_args()


def latest_snapshot() -> Path:
    candidates = sorted(path for path in RAW_ROOT.iterdir() if path.is_dir() and path.name[:2] == "20")
    if not candidates:
        raise FileNotFoundError(f"没有找到原始数据目录: {RAW_ROOT}")
    return candidates[-1]


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [item.strip() for item in value.replace("|", ",").split(",") if item.strip()]
    return []


def load_games(snapshot_dir: Path) -> pd.DataFrame:
    rows = read_jsonl(snapshot_dir / "game_master.jsonl")
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    for column in LIST_COLUMNS:
        if column not in df.columns:
            df[column] = [[] for _ in range(len(df))]
        df[column] = df[column].apply(normalize_list)
    return df


def load_regions(snapshot_dir: Path) -> pd.DataFrame:
    rows = read_jsonl(snapshot_dir / "region_sales.jsonl")
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def load_reviews(snapshot_dir: Path, batch_id: str | None) -> tuple[pd.DataFrame, dict[int, dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    summaries: dict[int, dict[str, Any]] = {}

    for region_dir in sorted(path for path in snapshot_dir.iterdir() if path.is_dir()):
        review_dir = region_dir / "reviews"
        if not review_dir.exists():
            continue
        for review_file in sorted(review_dir.glob("*.json")):
            app_id = int(review_file.stem)
            payload = json.loads(review_file.read_text(encoding="utf-8"))
            summary = payload.get("query_summary") or {}
            if summary:
                summaries[app_id] = summary
            for index, review in enumerate(payload.get("reviews") or []):
                review_text = review.get("review") or ""
                timestamp = review.get("timestamp_created")
                review_date = None
                if timestamp:
                    try:
                        review_date = datetime.fromtimestamp(int(timestamp), tz=timezone.utc).date()
                    except (ValueError, OSError):
                        review_date = None
                author = review.get("author") or {}
                rows.append(
                    {
                        "review_id": str(review.get("recommendationid") or f"{app_id}-{index}"),
                        "app_id": app_id,
                        "region_code": region_dir.name,
                        "language": review.get("language") or "",
                        "voted_up": 1 if review.get("voted_up") else 0,
                        "votes_up": int(review.get("votes_up") or 0),
                        "playtime": int(author.get("playtime_at_review") or author.get("playtime_forever") or 0),
                        "review_text": review_text,
                        "review_length": len(review_text),
                        "review_date": review_date,
                        "source_url": f"https://store.steampowered.com/app/{app_id}/",
                        "batch_id": batch_id,
                    }
                )
    return pd.DataFrame(rows), summaries


def clean_games(df: pd.DataFrame, summaries: dict[int, dict[str, Any]]) -> tuple[pd.DataFrame, dict[str, Any]]:
    report: dict[str, Any] = {}
    if df.empty:
        return df, report

    report["raw_game_rows"] = len(df)
    df = df.copy()
    df["app_id"] = pd.to_numeric(df["app_id"], errors="coerce").astype("Int64")
    df = df.dropna(subset=["app_id", "title"])
    df["app_id"] = df["app_id"].astype("int64")
    df["title"] = df["title"].astype(str).str.strip()
    before = len(df)
    df = df.drop_duplicates(subset=["app_id"], keep="first")
    report["duplicate_games"] = before - len(df)

    df["release_date"] = pd.to_datetime(df["release_date"], errors="coerce").dt.date
    for column in ["price", "discount", "review_score", "review_count", "metascore"]:
        if column not in df.columns:
            df[column] = 0
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df["price"] = df["price"].fillna(0).clip(lower=0)
    df["discount"] = df["discount"].fillna(0).clip(lower=0, upper=100)
    df["review_score"] = df["review_score"].fillna(0).clip(lower=0, upper=100)
    df["review_count"] = df["review_count"].fillna(0).clip(lower=0).astype("int64")
    df["metascore"] = df["metascore"].clip(lower=0, upper=100)

    for column in ["platforms", "short_description", "source_url", "type", "batch_id"]:
        if column not in df.columns:
            df[column] = ""
        df[column] = df[column].fillna("").astype(str)

    df["developer_name"] = df["developers"].apply(lambda values: values[0] if values else "")
    df["publisher_name"] = df["publishers"].apply(lambda values: values[0] if values else "")

    # 标签为空时，用 appdetails 的 categories 兜底，保证标签分析有数据
    df["tags"] = df.apply(lambda row: row["tags"] if row["tags"] else row["categories"], axis=1)
    report["missing_tags"] = int((df["tags"].apply(len) == 0).sum())

    summary_score = {app_id: value.get("review_score") for app_id, value in summaries.items()}
    summary_count = {app_id: value.get("total_reviews") for app_id, value in summaries.items()}
    df["summary_score"] = df["app_id"].map(summary_score)
    df["summary_count"] = df["app_id"].map(summary_count)
    df["summary_score"] = pd.to_numeric(df["summary_score"], errors="coerce")
    df["summary_score"] = df["summary_score"].where(df["summary_score"] > 10, df["summary_score"] * 10)
    df["review_score"] = df["summary_score"].combine_first(df["review_score"]).fillna(0).clip(0, 100)
    df["review_count"] = df["summary_count"].combine_first(df["review_count"]).fillna(0).astype("int64")

    paid = df[df["price"] > 0]["price"]
    if len(paid) >= 4:
        q1, q3 = paid.quantile([0.25, 0.75])
        iqr = q3 - q1
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        df["price_outlier"] = (df["price"] > 0) & ((df["price"] < lower) | (df["price"] > upper))
        report["price_outlier_count"] = int(df["price_outlier"].sum())
        report["price_iqr_bounds"] = [round(float(lower), 2), round(float(upper), 2)]
    else:
        df["price_outlier"] = False
        report["price_outlier_count"] = 0

    df = df.sort_values(["review_count", "app_id"], ascending=[False, True]).reset_index(drop=True)
    report["clean_game_rows"] = len(df)
    report["genres"] = int(df["genres"].explode().dropna().nunique())
    report["tags"] = int(df["tags"].explode().dropna().nunique())
    return df, report


def clean_regions(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    report: dict[str, Any] = {}
    if df.empty:
        return df, report
    report["raw_region_rows"] = len(df)
    df = df.copy()
    df["app_id"] = pd.to_numeric(df["app_id"], errors="coerce").astype("Int64")
    df["rank_num"] = pd.to_numeric(df["rank_num"], errors="coerce")
    df["price"] = pd.to_numeric(df["price"], errors="coerce").fillna(0).clip(lower=0)
    df["price_value"] = pd.to_numeric(df["price_value"], errors="coerce").fillna(0).clip(lower=0)
    df["discount"] = pd.to_numeric(df["discount"], errors="coerce").fillna(0).clip(0, 100)
    df["rank_change"] = pd.to_numeric(df["rank_change"], errors="coerce").fillna(0).astype("int64")
    df["heat_value"] = pd.to_numeric(df["heat_value"], errors="coerce").fillna(0).astype("int64")
    df["snapshot_date"] = pd.to_datetime(df["snapshot_date"], errors="coerce").dt.date
    df = df.dropna(subset=["app_id", "region_code", "snapshot_date"])
    before = len(df)
    df = df.sort_values("rank_num").drop_duplicates(
        subset=["app_id", "region_code", "snapshot_date"], keep="first"
    )
    report["duplicate_region_rows"] = before - len(df)
    report["clean_region_rows"] = len(df)
    return df.reset_index(drop=True), report


def clean_reviews(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    report: dict[str, Any] = {}
    if df.empty:
        return df, report
    report["raw_review_rows"] = len(df)
    df = df.copy()
    df["app_id"] = pd.to_numeric(df["app_id"], errors="coerce").astype("Int64")
    df = df.dropna(subset=["app_id", "review_id"])
    df["app_id"] = df["app_id"].astype("int64")
    df["voted_up"] = pd.to_numeric(df["voted_up"], errors="coerce").fillna(0).astype("int64")
    df["votes_up"] = pd.to_numeric(df["votes_up"], errors="coerce").fillna(0).astype("int64")
    df["playtime"] = pd.to_numeric(df["playtime"], errors="coerce").fillna(0).astype("int64")
    df["review_length"] = pd.to_numeric(df["review_length"], errors="coerce").fillna(0).astype("int64")
    df["review_date"] = pd.to_datetime(df["review_date"], errors="coerce").dt.date
    before = len(df)
    df = df.drop_duplicates(subset=["review_id"], keep="first")
    report["duplicate_reviews"] = before - len(df)
    report["clean_review_rows"] = len(df)
    report["review_date_min"] = str(df["review_date"].min()) if df["review_date"].notna().any() else None
    report["review_date_max"] = str(df["review_date"].max()) if df["review_date"].notna().any() else None
    return df.reset_index(drop=True), report


def build_bridges(games: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    if games.empty:
        return pd.DataFrame(columns=["app_id", "genre_name"]), pd.DataFrame(
            columns=["app_id", "tag_name", "weight"]
        )
    genre_rows = games[["app_id", "genres"]].explode("genres").dropna()
    genre_rows = genre_rows.rename(columns={"genres": "genre_name"})
    genre_rows = genre_rows[genre_rows["genre_name"].astype(str).str.strip() != ""]
    genre_rows = genre_rows.drop_duplicates(subset=["app_id", "genre_name"])

    tag_rows = games[["app_id", "tags"]].explode("tags").dropna()
    tag_rows = tag_rows.rename(columns={"tags": "tag_name"})
    tag_rows = tag_rows[tag_rows["tag_name"].astype(str).str.strip() != ""]
    tag_rows = tag_rows.drop_duplicates(subset=["app_id", "tag_name"])
    tag_rows["weight"] = 1
    return genre_rows.reset_index(drop=True), tag_rows.reset_index(drop=True)


def main() -> None:
    args = parse_args()
    snapshot_dir = RAW_ROOT / args.snapshot if args.snapshot else latest_snapshot()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    crawl_summary = {}
    summary_path = snapshot_dir / "crawl_summary.json"
    if summary_path.exists():
        crawl_summary = json.loads(summary_path.read_text(encoding="utf-8"))
    batch_id = crawl_summary.get("batch_id")

    games_raw = load_games(snapshot_dir)
    regions_raw = load_regions(snapshot_dir)
    reviews_raw, review_summaries = load_reviews(snapshot_dir, batch_id)

    games, games_report = clean_games(games_raw, review_summaries)
    regions, regions_report = clean_regions(regions_raw)
    reviews, reviews_report = clean_reviews(reviews_raw)
    genres_bridge, tags_bridge = build_bridges(games)

    if not games.empty:
        games_for_csv = games.copy()
        for column in ["genres", "tags", "categories", "developers", "publishers", "regions"]:
            games_for_csv[column] = games_for_csv[column].apply(lambda values: "|".join(values))
        games_for_csv.to_csv(output_dir / "games.csv", index=False, encoding="utf-8-sig")
        games.to_json(
            output_dir / "games.jsonl",
            orient="records",
            lines=True,
            force_ascii=False,
            date_format="iso",
        )

    regions.to_csv(output_dir / "region_sales.csv", index=False, encoding="utf-8-sig") if not regions.empty else None
    reviews.to_csv(output_dir / "reviews.csv", index=False, encoding="utf-8-sig") if not reviews.empty else None
    genres_bridge.to_csv(output_dir / "bridge_game_genre.csv", index=False, encoding="utf-8-sig")
    tags_bridge.to_csv(output_dir / "bridge_game_tag.csv", index=False, encoding="utf-8-sig")

    report = {
        "snapshot": snapshot_dir.name,
        "batch_id": batch_id,
        "games": games_report,
        "regions": regions_report,
        "reviews": reviews_report,
        "bridge_genre_rows": len(genres_bridge),
        "bridge_tag_rows": len(tags_bridge),
    }
    (output_dir / "data_quality_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"清洗完成: {snapshot_dir.name}")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"输出目录: {output_dir}")


if __name__ == "__main__":
    main()
