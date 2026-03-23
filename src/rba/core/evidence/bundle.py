# ResponsibilityBoundaryAgent/src/rba/core/evidence/bundle.py
"""
Evidence Bundle — 全証跡を zip にまとめる。

DoD（完成条件）:
  どんな結果（成功・失敗・エラー）でも bundle.zip が生成される。
  中身には最低限以下が含まれる:
  - manifest.json
  - run.json（step 結果・失敗理由）
  - screenshot_001.png（最低 1 枚）
  - dom_final.html
  - network_summary.json
  - hashes.json（改ざん検知）
"""

from __future__ import annotations

import json
import hashlib
import logging
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from rba.core.evidence.file_hashes import build_hashes, save_hashes
from rba.core.evidence.manifest import ManifestData, ManifestBuilder

logger = logging.getLogger(__name__)


class BundleBuilder:
    """
    証跡ファイル群を 1 つの bundle.zip にまとめる。

    Usage:
        builder = BundleBuilder(work_dir=Path("/tmp/run_xxx"))
        builder.add_file(Path("screenshot_001.png"))
        builder.add_file(Path("dom_final.html"))
        bundle_path = builder.seal(manifest_data)
    """

    def __init__(self, work_dir: Path) -> None:
        self.work_dir = work_dir
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self._files: List[Path] = []
        self._sealed: bool = False

    def add_file(self, path: Path) -> None:
        """bundle に含めるファイルを追加する。"""
        if path.exists():
            self._files.append(path)
        else:
            logger.warning("BundleBuilder: file not found, skipping: %s", path)

    def add_files_from_dir(self, directory: Path) -> None:
        """ディレクトリ内の全ファイルを追加する。"""
        if not directory.is_dir():
            return
        for f in sorted(directory.iterdir()):
            if f.is_file():
                self._files.append(f)

    def seal(
        self,
        manifest_data: ManifestData,
        output_path: Optional[Path] = None,
    ) -> Path:
        """
        manifest + hashes を生成し、全ファイルを zip にまとめる。

        成否に関わらず必ず zip を生成する。
        """
        if self._sealed:
            raise RuntimeError("BundleBuilder has already been sealed")

        # 1) manifest.json を保存
        manifest_path = self.work_dir / "manifest.json"
        ManifestBuilder.save(manifest_data, manifest_path)
        self._files.append(manifest_path)

        # 2) run.json（step 結果の抜粋）
        run_path = self.work_dir / "run.json"
        run_data: Dict[str, Any] = {
            "run_id": manifest_data.run_id,
            "outcome": manifest_data.outcome,
            "error_message": manifest_data.error_message,
            "steps": manifest_data.steps,
            "started_at": manifest_data.started_at,
            "ended_at": manifest_data.ended_at,
        }
        run_path.write_text(
            json.dumps(run_data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        self._files.append(run_path)

        # 3) hashes.json（manifest / run 自体のハッシュも含める）
        hashes = build_hashes(self._files)
        hashes_path = self.work_dir / "hashes.json"
        save_hashes(hashes, hashes_path)
        self._files.append(hashes_path)

        # 4) zip 生成
        if output_path is None:
            output_path = self.work_dir / "bundle.zip"

        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in self._files:
                arcname = f.name  # フラット構成
                zf.write(f, arcname)

        logger.info("Bundle sealed: %s (%d files)", output_path, len(self._files))
        self._sealed = True
        return output_path


def verify_bundle(bundle_path: Path) -> Dict[str, Any]:
    """
    bundle.zip の完全性を検証する。

    Returns:
        {"valid": bool, "files": [...], "missing": [...], "hash_mismatches": [...]}
    """
    required = {
        "manifest.json",
        "run.json",
        "screenshot_001.png",
        "dom_final.html",
        "network_summary.json",
        "hashes.json",
    }

    hash_mismatches: List[Dict[str, str]] = []
    with zipfile.ZipFile(bundle_path, "r") as zf:
        names = set(zf.namelist())
        missing = required - names

        # hashes.json が無い場合はここで終了（互換キーは維持）
        if "hashes.json" not in names:
            return {
                "valid": False,
                "files": sorted(names),
                "missing": sorted(missing),
                "hash_mismatches": [],
            }

        try:
            hashes = json.loads(zf.read("hashes.json").decode("utf-8"))
        except Exception:
            return {
                "valid": False,
                "files": sorted(names),
                "missing": sorted(missing | {"hashes.json"}),
                "hash_mismatches": [],
            }

        # hashes.json に列挙されたファイルを zip 内で照合（extract せずに検証）
        for rel_name, expected in hashes.items():
            if rel_name not in names:
                hash_mismatches.append({
                    "path": str(rel_name),
                    "expected": str(expected),
                    "actual": "MISSING",
                })
                continue
            data = zf.read(rel_name)
            actual = hashlib.sha256(data).hexdigest()
            if actual != expected:
                hash_mismatches.append({
                    "path": str(rel_name),
                    "expected": str(expected),
                    "actual": str(actual),
                })

    valid = (len(missing) == 0) and (len(hash_mismatches) == 0)
    return {
        "valid": valid,
        "files": sorted(names),
        "missing": sorted(missing),
        "hash_mismatches": hash_mismatches,
    }
