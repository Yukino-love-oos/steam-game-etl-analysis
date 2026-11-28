"""项目配置读取。"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "config"
DB_CONFIG_PATH = CONFIG_DIR / "db.json"

_DEFAULTS: dict[str, Any] = {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "root",
    "password": "",
    "charset": "utf8mb4",
}


def load_db_config() -> dict[str, Any]:
    """读取 config/db.json，并允许环境变量覆盖。

    优先级：环境变量 > config/db.json > 内置默认值（127.0.0.1:3306）。
    克隆仓库后无需创建 db.json，只要设置 STEAM_DB_* 环境变量即可运行。
    """
    cfg = dict(_DEFAULTS)
    if DB_CONFIG_PATH.exists():
        with DB_CONFIG_PATH.open("r", encoding="utf-8") as f:
            cfg.update(json.load(f))

    env_map = {
        "host": "STEAM_DB_HOST",
        "port": "STEAM_DB_PORT",
        "user": "STEAM_DB_USER",
        "password": "STEAM_DB_PASSWORD",
        "charset": "STEAM_DB_CHARSET",
    }
    for key, env_name in env_map.items():
        value = os.getenv(env_name)
        if value is not None and value != "":
            cfg[key] = value

    cfg["port"] = int(cfg["port"])
    return cfg
