"""
DRAMP 3.0 铜层 Adapter

DRAMP（Database of Resistance, Antibacterial, AMP；中国药科大学）：
    收录通用 AMP、专利 AMP、临床试验 AMP 等，v3.0 共约 3,500+ 条记录。

数据来源：https://dramp.cpu-bioinfor.org/downloads/
获取策略：直接 HTTP 下载 TXT 文件（制表符分隔）。
    下载 3 个核心 TXT 文件：
        general_amps.txt   — 通用 AMP 主表（序列 + 活性 + 结构）
        patent_amps.txt    — 专利 AMP（专利号 + 序列）
        stability_amps.txt — 稳定性数据（半衰期）

目录结构：
    raw/dramp/{version}/
        general_amps.txt
        patent_amps.txt
        stability_amps.txt
        meta.json
"""
from __future__ import annotations

from pathlib import Path

from core.base_bronze import BaseBronze

_BASE_URL = "https://dramp.cpu-bioinfor.org/downloads/download.php?filename=download_data/DRAMP3.0_new"

_FILES = [
    ("general_amps.txt",    "通用 AMP 主表"),
    ("patent_amps.txt",     "专利 AMP"),
    ("stability_amps.txt",  "稳定性数据"),
]


class DRAMPBronze(BaseBronze):

    def run(self, version_tag: str, force: bool = False) -> list[Path]:
        folder = self.raw_dir / "dramp" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        saved: list[Path] = []
        for filename, desc in _FILES:
            dest = folder / filename
            if dest.exists() and not force:
                self.log.info(f"  已存在跳过：{filename}")
                saved.append(dest)
                continue

            url = f"{_BASE_URL}/{filename}"
            self.log.info(f"  下载 {desc}：{filename}")
            try:
                self._download_stream(url, dest)
                saved.append(dest)
                self.log.info(f"  ✓ {filename}（{dest.stat().st_size:,} 字节）")
            except Exception as e:
                self.log.error(f"  ✗ {filename} 下载失败：{e}")

        meta["version_tag"] = version_tag
        meta["files"] = [f for f, _ in _FILES]
        meta["downloaded_at"] = self._now_iso()
        self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [DRAMP] 完成：{len(saved)}/{len(_FILES)} 个文件，路径 {folder}")
        return saved
