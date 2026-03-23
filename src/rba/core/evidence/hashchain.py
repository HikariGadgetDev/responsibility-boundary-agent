# ResponsibilityBoundaryAgent/src/rba/core/evidence/hashchain.py
"""
改ざん検知 — 各証跡ファイルの SHA-256 を記録する。

Sprint 1: ファイルごと SHA-256 一覧（hashes.json）
Sprint 2+: ハッシュ連鎖（前ファイルの hash を次ファイルに混ぜる）
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, List


def compute_sha256(path: Path) -> str:
    """ファイルの SHA-256 を返す。"""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(8192)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def build_hashes(file_paths: List[Path]) -> Dict[str, str]:
    """
    ファイルパスのリストから {relative_name: sha256} の dict を生成する。
    """
    result: Dict[str, str] = {}
    for p in file_paths:
        if p.exists():
            result[p.name] = compute_sha256(p)
    return result


def save_hashes(
    hashes: Dict[str, str],
    output_path: Path,
) -> None:
    """hashes.json として保存する。"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(hashes, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def verify_hashes(
    hashes_path: Path,
    evidence_dir: Path,
) -> List[str]:
    """
    hashes.json を読み込み、各ファイルのハッシュを検証する。
    不一致のファイル名リストを返す（空なら全一致）。
    """
    data = json.loads(hashes_path.read_text(encoding="utf-8"))
    mismatches: List[str] = []

    for name, expected_hash in data.items():
        fpath = evidence_dir / name
        if not fpath.exists():
            mismatches.append(f"{name}: MISSING")
            continue
        actual = compute_sha256(fpath)
        if actual != expected_hash:
            mismatches.append(f"{name}: MISMATCH (expected={expected_hash[:16]}..., got={actual[:16]}...)")

    return mismatches
