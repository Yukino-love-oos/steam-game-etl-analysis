"""file_monitor 的单元测试：扫描、哈希、三分类与幂等键。"""

from datetime import datetime
from pathlib import Path

from src.db.file_monitor import FileEntry, diff_entries, scan_files, sha256_of


def _write(path: Path, text: str, mtime: float | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if mtime is not None:
        import os

        os.utime(path, (mtime, mtime))
    return path


def test_scan_files_uses_relative_posix_path(tmp_path):
    _write(tmp_path / "2026-11-24" / "CN" / "game_master.jsonl", '{"a":1}\n{"a":2}\n')
    _write(tmp_path / "2026-11-24" / "crawl_summary.json", '{"batch_id":"b1"}')

    entries = scan_files(tmp_path)
    names = [e.file_name for e in entries]

    assert "2026-11-24/CN/game_master.jsonl" in names
    assert all("\\" not in name for name in names)
    lines = {e.file_name: e.process_lines for e in entries}
    assert lines["2026-11-24/CN/game_master.jsonl"] == 2
    assert lines["2026-11-24/crawl_summary.json"] == 1
    assert len(entries[0].file_hash) == 64


def test_scan_files_hash_changes_with_content(tmp_path):
    path = _write(tmp_path / "a.json", "1")
    first = sha256_of(path)
    path.write_text("2", encoding="utf-8")
    assert sha256_of(path) != first


def test_diff_entries_three_way(tmp_path):
    _write(tmp_path / "a.json", "same")
    _write(tmp_path / "b.json", "changed")
    _write(tmp_path / "c.json", "new")
    entries = {e.file_name: e for e in scan_files(tmp_path)}

    processed = {
        "a.json": {"file_name": "a.json", "file_hash": entries["a.json"].file_hash, "status": "processed"},
        "b.json": {"file_name": "b.json", "file_hash": "0" * 64, "status": "processed"},
    }
    result = diff_entries(entries.values(), processed)

    assert [e.file_name for e in result.new_files] == ["c.json"]
    assert [e.file_name for e in result.changed_files] == ["b.json"]
    assert [e.file_name for e in result.skipped_files] == ["a.json"]
    assert result.total == 3


def test_file_entry_keeps_mtime_and_size(tmp_path):
    stamp = datetime(2026, 11, 24, 9, 0, 0).timestamp()
    path = _write(tmp_path / "x.jsonl", "{}\n", mtime=stamp)
    entry = scan_files(tmp_path)[0]

    assert isinstance(entry, FileEntry)
    assert entry.file_size == path.stat().st_size
    assert entry.file_mtime == datetime.fromtimestamp(stamp)
