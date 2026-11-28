"""文件级增量识别：扫描原始 JSON 目录，与 steam_metadata.file_monitor 比对。

用于在入仓前找出哪些原始 JSON 文件需要被处理：

1. 递归扫描 data/raw/json 下的快照目录，采集文件名、路径、大小、修改时间、SHA-256；
2. 用 file_name（相对路径，形如 ``2026-11-24/CN/game_master.jsonl``）作为唯一键，
   与 steam_metadata.file_monitor 中的历史记录比对；
3. 输出“新文件 / 已变更 / 已处理”三类结果，并可把本轮结果回写监控表。

之所以用相对路径而不是裸文件名，是因为三个地区都有 ``game_master.jsonl``，
只用文件名会命中 uk_file_monitor_name 唯一键冲突。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.db.connection import get_connection

DEFAULT_ROOT = PROJECT_ROOT / "data" / "raw" / "json"
SKIP_DIRS = {"__pycache__", ".ipynb_checkpoints"}


@dataclass
class FileEntry:
    """一个待比对的数据文件。"""

    file_name: str          # 相对路径，作为唯一键
    file_path: str          # 绝对路径
    file_size: int
    file_mtime: datetime
    file_hash: str
    process_lines: int      # jsonl 的行数；其它文件记 1

    def to_row(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DiffResult:
    """比对结果。"""

    new_files: list[FileEntry]
    changed_files: list[FileEntry]
    skipped_files: list[FileEntry]

    @property
    def total(self) -> int:
        return len(self.new_files) + len(self.changed_files) + len(self.skipped_files)


def sha256_of(path: Path) -> str:
    """计算文件 SHA-256。"""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def count_lines(path: Path) -> int:
    """统计 jsonl 的非空行数；非 jsonl 文件返回 1。"""
    if path.suffix.lower() not in {".jsonl", ".ndjson"}:
        return 1
    with path.open("r", encoding="utf-8", errors="ignore") as f:
        return sum(1 for line in f if line.strip())


def scan_files(root: Path) -> list[FileEntry]:
    """递归扫描目录，返回所有数据文件的元信息。

    :param root: 扫描根目录
    :return: FileEntry 列表，按相对路径排序
    """
    root = Path(root)
    if not root.exists():
        raise FileNotFoundError(f"扫描目录不存在: {root}")

    entries: list[FileEntry] = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        stat = path.stat()
        entries.append(
            FileEntry(
                file_name=path.relative_to(root).as_posix(),
                file_path=str(path),
                file_size=stat.st_size,
                file_mtime=datetime.fromtimestamp(stat.st_mtime),
                file_hash=sha256_of(path),
                process_lines=count_lines(path),
            )
        )
    return entries


def load_processed(conn) -> dict[str, dict[str, Any]]:
    """读取 file_monitor 中已有的记录，按 file_name 建索引。"""
    with conn.cursor() as cur:
        cur.execute("SELECT file_name, file_hash, status FROM file_monitor")
        rows = cur.fetchall()
    return {row["file_name"]: row for row in rows}


def diff_entries(entries: Iterable[FileEntry], processed: dict[str, dict[str, Any]]) -> DiffResult:
    """把扫描结果与历史记录比对成三类。

    :param entries: 本轮扫描结果
    :param processed: file_monitor 历史记录，键为 file_name
    :return: DiffResult
    """
    new_files: list[FileEntry] = []
    changed_files: list[FileEntry] = []
    skipped_files: list[FileEntry] = []

    for entry in entries:
        history = processed.get(entry.file_name)
        if history is None:
            new_files.append(entry)
        elif history.get("file_hash") != entry.file_hash:
            changed_files.append(entry)
        else:
            skipped_files.append(entry)
    return DiffResult(new_files, changed_files, skipped_files)


def record_entries(conn, entries: Iterable[FileEntry], status: str, batch_id: str, message: str = "") -> int:
    """把本轮文件写入 file_monitor（按 file_name 幂等 upsert）。

    :return: 写入行数
    """
    rows = [
        (
            entry.file_name,
            entry.file_path,
            entry.file_size,
            entry.file_mtime,
            entry.file_hash,
            entry.process_lines,
            datetime.now(),
            status,
            batch_id,
            message,
        )
        for entry in entries
    ]
    if not rows:
        return 0
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO file_monitor
                (file_name, file_path, file_size, file_mtime, file_hash,
                 process_lines, process_time, status, batch_id, message)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                file_path = VALUES(file_path), file_size = VALUES(file_size),
                file_mtime = VALUES(file_mtime), file_hash = VALUES(file_hash),
                process_lines = VALUES(process_lines), process_time = VALUES(process_time),
                status = VALUES(status), batch_id = VALUES(batch_id), message = VALUES(message)
            """,
            rows,
        )
    return len(rows)


def summarize(result: DiffResult) -> dict[str, Any]:
    """把比对结果整理成可打印、可入日志的字典。"""
    return {
        "scanned": result.total,
        "new": len(result.new_files),
        "changed": len(result.changed_files),
        "skipped": len(result.skipped_files),
        "new_files": [e.file_name for e in result.new_files],
        "changed_files": [e.file_name for e in result.changed_files],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="扫描原始 JSON 目录并比对 file_monitor")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="扫描根目录，默认 data/raw/json")
    parser.add_argument("--batch-id", default=None, help="批次号，默认 filemonitor_<时间戳>")
    parser.add_argument("--apply", action="store_true", help="把本轮结果写回 file_monitor；默认只读比对")
    parser.add_argument("--mark", choices=["processed", "pending"], default="processed", help="写入的状态")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    root = Path(args.root)
    batch_id = args.batch_id or f"filemonitor_{datetime.now():%Y%m%d_%H%M%S}"

    entries = scan_files(root)
    conn = get_connection("steam_metadata", autocommit=True)
    try:
        processed = load_processed(conn)
        result = diff_entries(entries, processed)
        payload = summarize(result)
        print(json.dumps(payload, ensure_ascii=False, indent=2))

        if args.apply:
            written = record_entries(conn, result.new_files + result.changed_files, args.mark, batch_id)
            print(f"已写入 file_monitor: {written} 行，状态 {args.mark}，批次 {batch_id}")
        else:
            print("只读比对完成；加 --apply 才会写入 file_monitor。")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
