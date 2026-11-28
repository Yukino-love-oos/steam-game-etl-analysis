"""把清洗结果导出为 Kettle 可读取的 Excel。"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CLEAN_DIR = PROJECT_ROOT / "data" / "clean"
EXPORT_DIR = PROJECT_ROOT / "data" / "exports"

GAME_COLUMNS = [
    "app_id",
    "title",
    "type",
    "release_date",
    "price",
    "discount",
    "review_score",
    "review_count",
    "metascore",
    "platforms",
    "short_description",
    "developer_name",
    "publisher_name",
    "source_url",
    "crawl_time",
    "batch_id",
]

REGION_COLUMNS = [
    "app_id",
    "title",
    "region_code",
    "rank_num",
    "price",
    "price_value",
    "discount",
    "rank_change",
    "heat_value",
    "snapshot_date",
    "source_url",
    "batch_id",
]


def main() -> None:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    games = pd.read_csv(CLEAN_DIR / "games.csv", encoding="utf-8-sig")
    regions = pd.read_csv(CLEAN_DIR / "region_sales.csv", encoding="utf-8-sig")

    for column in GAME_COLUMNS:
        if column not in games.columns:
            games[column] = ""
    games[GAME_COLUMNS].to_excel(
        EXPORT_DIR / "game_master.xlsx",
        index=False,
        sheet_name="games",
        engine="openpyxl",
    )
    print(f"已生成 {EXPORT_DIR / 'game_master.xlsx'}（{len(games)} 行）")

    for region_code in ["CN", "HK", "GLOBAL"]:
        subset = regions[regions["region_code"] == region_code].copy()
        for column in REGION_COLUMNS:
            if column not in subset.columns:
                subset[column] = ""
        subset[REGION_COLUMNS].to_excel(
            EXPORT_DIR / f"region_sales_{region_code}.xlsx",
            index=False,
            sheet_name=region_code,
            engine="openpyxl",
        )
        print(f"已生成 region_sales_{region_code}.xlsx（{len(subset)} 行）")


if __name__ == "__main__":
    main()
